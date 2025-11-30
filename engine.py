# engine.py
"""
FlowFusion - Advanced Allocation Engine (OR-Tools)
Cyberpunk-ready, explained, fairness- & resource-aware optimizer.

APIs:
 - compute_member_score(member, task, model_influence=0.3) -> (score, explain_dict)
 - compute_raw_scores(members, task) -> dict of explains
 - assign_tasks_advanced(members, tasks, max_hours_per_member=None, fairness_cap=2, model=None)
    -> returns (assignment_dict, explain_map, solver_status)
"""

from typing import List, Dict, Any, Tuple
import math
import numpy as np
from ortools.linear_solver import pywraplp

# ---- Helper scoring functions -------------------------------------------------

def _skill_match_score(member_skills: Dict[str, float], required_skills: Dict[str, float]) -> float:
    """
    Compute skill match:
      - For each required skill, compute normalized match in range [-5, +10]
      - Sum across skills and normalize by number of required skills to keep scale stable.
    """
    if not required_skills:
        return 5.0  # neutral small positive
    totals = 0.0
    for sk, req in required_skills.items():
        mem = member_skills.get(sk, 0.0)
        delta = mem - req
        # If member meets/exceeds req, reward up to +10; otherwise penalize but allow partial match
        score = max(-5.0, delta + 5.0)
        totals += score
    return totals / max(1, len(required_skills))

def _workload_penalty_factor(workload_hours: float, availability_hours: float) -> float:
    """
    Returns multiplier in (0.1 .. 1.5) where lower multiplier indicates high current workload.
    If member is overloaded (workload >= availability) penalty is severe (0.1).
    """
    if availability_hours <= 0:
        return 0.1
    remaining = max(0.0, availability_hours - workload_hours)
    frac = remaining / max(1.0, availability_hours)
    # map frac 0..1 to factor range 0.1..1.3
    return 0.1 + 1.2 * frac

def _availability_score(availability_hours: float) -> float:
    # normalized availability (0..10)
    return min(10.0, max(0.0, availability_hours / 3.0))

def _priority_bonus(priority: str) -> float:
    if not priority:
        return 0.0
    p = priority.lower()
    if p == "high":
        return 3.0
    if p == "medium":
        return 1.0
    return 0.0

def _resource_feasible(member_resources: Dict[str, float], task_resources: Dict[str, float]) -> bool:
    for r, need in (task_resources or {}).items():
        if member_resources.get(r, 0) < need:
            return False
    return True

# ---- Public scoring & explain functions --------------------------------------

def compute_member_score(member: Dict[str, Any], task: Dict[str, Any], model_influence: float = 0.3, model=None) -> Tuple[float, Dict[str, Any]]:
    """
    Compute composite score for assigning `task` to `member`.

    Components:
      - skill_match (scaled)
      - workload factor (multiplier)
      - availability
      - priority bonus
      - resource feasibility (hard filter -> very negative score if not feasible)
      - model_influence: optional regression model influence to adjust est_hours fit (0..1)
    Returns (score, explain)
    """
    ms = member.get("skills", {})
    req = task.get("required_skills", {})

    skill_score = _skill_match_score(ms, req)            # ~ -5 .. +10 scaled
    workload_hours = float(member.get("workload_hours", 0.0))
    availability_hours = float(member.get("availability_hours", 8.0))
    workload_factor = _workload_penalty_factor(workload_hours, availability_hours)
    availability_score = _availability_score(availability_hours)
    priority_bonus = _priority_bonus(task.get("priority", ""))

    resources_ok = _resource_feasible(member.get("resources", {}), task.get("resources_needed", {}))

    # Base estimated hours for the task (prefer model prediction if provided)
    est_hours = float(task.get("est_hours_manual", 8.0))
    if model is not None:
        # we expect model.predict to accept [[req_sum, complexity, avg_skill]]
        try:
            req_sum = float(sum(req.values())) if req else 8.0
            complexity = float(task.get("est_complexity", task.get("est_hours_manual", 8.0))) / 2.0
            avg_skill = 0.0
            if ms:
                avg_skill = float(sum(ms.values())) / max(1, len(ms))
            pred = float(model.predict([[req_sum, complexity, avg_skill]])[0])
            # blend manual estimate with model prediction
            est_hours = (1.0 - model_influence) * est_hours + model_influence * pred
        except Exception:
            # keep manual estimate if model fails
            pass

    # availability viability ratio: how much of estimated hours fits into remaining availability
    remaining_hours = max(0.0, availability_hours - workload_hours)
    if est_hours <= 0:
        fit_ratio = 0.0
    else:
        fit_ratio = min(1.0, remaining_hours / est_hours)

    # Compose final score
    # formula: final = (skill_score * workload_factor) + availability_score + priority_bonus + fit_ratio*3
    final_score = (skill_score * workload_factor) + availability_score + priority_bonus + (fit_ratio * 3.0)

    # If resource infeasible, apply a heavy negative penalty so solver avoids it
    if not resources_ok:
        final_score -= 50.0

    explain = {
        "member": member.get("name"),
        "skill_score": round(float(skill_score), 3),
        "workload_hours": round(workload_hours, 2),
        "availability_hours": round(availability_hours, 2),
        "workload_factor": round(float(workload_factor), 3),
        "availability_score": round(float(availability_score), 3),
        "priority_bonus": round(float(priority_bonus), 3),
        "est_hours_used": round(float(est_hours), 2),
        "fit_ratio": round(float(fit_ratio), 3),
        "resources_ok": bool(resources_ok),
        "final_score": round(float(final_score), 3)
    }
    return float(final_score), explain

def compute_raw_scores(members: List[Dict[str, Any]], task: Dict[str, Any], model=None) -> Dict[str, Dict[str, Any]]:
    """
    Compute individual explain dict for each member for a single task.
    """
    out = {}
    for m in members:
        score, explain = compute_member_score(m, task, model_influence=0.35, model=model)
        out[m["name"]] = explain
    return out

# ---- Advanced assignment: OR-Tools integer optimization -----------------------

def assign_tasks_advanced(members: List[Dict[str, Any]],
                          tasks: List[Dict[str, Any]],
                          max_hours_per_member: float = None,
                          fairness_cap: int = 2,
                          model=None) -> Tuple[Dict[str, str], Dict[str, Dict[str, Any]], str]:
    """
    Assign each task to exactly one member using integer optimization.
    Constraints:
      - per-member total assigned hours <= availability_hours - workload_hours (or max_hours_per_member if smaller)
      - per-member assigned task count <= fairness_cap
      - resource constraints: a member can only take a task if they have required resources
    Objective: maximize sum of final_scores computed for (member,task)

    Returns:
      - assignment: {task_id_or_task_name: member_name}
      - explains: {task_id: explain_for_assigned_member}
      - status: solver status string
    """
    num_tasks = len(tasks)
    num_members = len(members)
    solver = pywraplp.Solver.CreateSolver('SCIP')
    if solver is None:
        # OR-Tools not available
        return {}, {}, "SCIP_NOT_AVAILABLE"

    # Prepare score matrix and est_hours matrix
    score_matrix = [[0.0 for _ in range(num_members)] for _ in range(num_tasks)]
    est_hours_matrix = [[0.0 for _ in range(num_members)] for _ in range(num_tasks)]
    resource_feasible = [[True for _ in range(num_members)] for _ in range(num_tasks)]
    explain_matrix = [[None for _ in range(num_members)] for _ in range(num_tasks)]

    for i, t in enumerate(tasks):
        for j, m in enumerate(members):
            score, explain = compute_member_score(m, t, model_influence=0.35, model=model)
            score_matrix[i][j] = float(score)
            explain_matrix[i][j] = explain
            est_hours_matrix[i][j] = float(explain.get("est_hours_used", t.get("est_hours_manual", 8.0)))
            resource_feasible[i][j] = explain.get("resources_ok", True)

    # Decision variables x[i][j] = 1 if task i assigned to member j
    x = {}
    for i in range(num_tasks):
        for j in range(num_members):
            # If resource infeasible, we still create var but will constrain it to zero
            x[(i, j)] = solver.IntVar(0, 1, f"x_{i}_{j}")

    # Each task assigned to exactly one member
    for i in range(num_tasks):
        solver.Add(solver.Sum([x[(i, j)] for j in range(num_members)]) == 1)

    # Per-member tasks cap (fairness)
    for j in range(num_members):
        solver.Add(solver.Sum([x[(i, j)] for i in range(num_tasks)]) <= fairness_cap)

    # Per-member hours constraint
    for j, m in enumerate(members):
        available = float(m.get("availability_hours", 8.0)) - float(m.get("workload_hours", 0.0))
        if max_hours_per_member is not None:
            available = min(available, float(max_hours_per_member))
        # Build constraint: sum(est_hours_matrix[i][j] * x[i,j]) <= available
        solver.Add(solver.Sum([est_hours_matrix[i][j] * x[(i, j)] for i in range(num_tasks)]) <= available)

    # Resource infeasible assignments forced to 0
    for i in range(num_tasks):
        for j in range(num_members):
            if not resource_feasible[i][j]:
                solver.Add(x[(i, j)] == 0)

    # Objective: maximize sum(score_matrix[i][j] * x[i,j])
    objective = solver.Objective()
    for i in range(num_tasks):
        for j in range(num_members):
            # small integerization guard
            coeff = int(round(score_matrix[i][j] * 1000))
            objective.SetCoefficient(x[(i, j)], coeff)
    objective.SetMaximization()

    # Solve
    status = solver.Solve()

    status_map = {
        pywraplp.Solver.OPTIMAL: "OPTIMAL",
        pywraplp.Solver.FEASIBLE: "FEASIBLE",
        pywraplp.Solver.INFEASIBLE: "INFEASIBLE",
        pywraplp.Solver.UNBOUNDED: "UNBOUNDED",
        pywraplp.Solver.ABNORMAL: "ABNORMAL",
        pywraplp.Solver.NOT_SOLVED: "NOT_SOLVED"
    }
    status_str = status_map.get(status, str(status))

    assignment = {}
    explains: Dict[str, Dict[str, Any]] = {}

    if status in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        for i, t in enumerate(tasks):
            for j, m in enumerate(members):
                if x[(i, j)].solution_value() > 0.5:
                    key = t.get("id", t.get("task", f"T{i}"))
                    assignment[key] = m["name"]
                    # attach explanation and some scoring numbers
                    e = explain_matrix[i][j].copy()
                    e.update({
                        "assigned_member": m["name"],
                        "task_id": key,
                        "task_name": t.get("task")
                    })
                    explains[key] = e
    else:
        # fallback greedy: assign to best feasible member by raw score
        for i, t in enumerate(tasks):
            best_j = None
            best_score = -1e9
            for j, m in enumerate(members):
                if resource_feasible[i][j]:
                    if score_matrix[i][j] > best_score:
                        best_score = score_matrix[i][j]
                        best_j = j
            if best_j is not None:
                key = t.get("id", t.get("task", f"T{i}"))
                assignment[key] = members[best_j]["name"]
                e = explain_matrix[i][best_j].copy()
                e.update({
                    "assigned_member": members[best_j]["name"],
                    "task_id": key,
                    "task_name": t.get("task")
                })
                explains[key] = e

    return assignment, explains, status_str

# ---- small CLI test when run directly ---------------------------------------

if __name__ == "__main__":
    # tiny sanity demo
    demo_members = [
        {"name":"A","skills":{"ml":9,"python":8},"workload_hours":2,"availability_hours":20,"resources":{"vm_credits":2}},
        {"name":"B","skills":{"backend":8,"database":7},"workload_hours":10,"availability_hours":18,"resources":{"vm_credits":1}}
    ]
    demo_tasks = [
        {"id":"T1","task":"ML model","required_skills":{"ml":8},"est_hours_manual":20,"est_complexity":7,"resources_needed":{"vm_credits":1},"priority":"high"},
        {"id":"T2","task":"DB setup","required_skills":{"database":7},"est_hours_manual":10,"est_complexity":4,"resources_needed":{},"priority":"medium"}
    ]
    assign, expl, st = assign_tasks_advanced(demo_members, demo_tasks, fairness_cap=2, model=None)
    print("Status:", st)
    print("Assignment:", assign)
    print("Explain sample:", expl)
