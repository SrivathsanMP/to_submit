# xai.py
"""
FlowFusion — Explainability helpers (Cyberpunk edition)

Purpose:
 - Convert the engine `explain` dict into crisp human-readable explanations
 - Provide short one-liners for dashboard cards and longer rationales for details panels
 - Provide minor visual hints (emoji, tags) that look great in Streamlit dark mode

Design notes:
 - Written for clarity and theatrical, confident "AI commentator" voice (great for demo)
 - Keep logic separate from UI: functions return strings and small metadata dicts
"""

from typing import Dict, Any, Tuple

# ---------- small aesthetic helpers ----------
def _score_to_confidence(score: float) -> Tuple[str, float]:
    """
    Map a numeric final_score to (emoji, confidence 0..1)
    - returns an emoji string and a normalized confidence value
    """
    # clamp
    s = float(score)
    # normalization heuristic (tunable)
    if s <= -10:
        return "❌", 0.0
    if s < 0:
        return "⚠️", 0.2
    if s < 5:
        return "🟡", 0.4
    if s < 10:
        return "🟢", 0.7
    return "🔵", 0.95

def _format_hours(h: float) -> str:
    """Nice hours formatting"""
    return f"{h:.1f}h"

# ---------- main explain builders ----------
def short_explain(explain: Dict[str, Any]) -> str:
    """
    Build a short one-line explanation for use in assignment cards.
    Example:
      "🔵 Madhavan — best match (skill 8.3), fits 75% of estimate (est 12h), availability 22h"
    """
    member = explain.get("member", "unknown")
    final_score = explain.get("final_score", 0.0)
    emoji, conf = _score_to_confidence(final_score)
    skill_score = explain.get("skill_score", 0.0)
    fit_ratio = explain.get("fit_ratio", 0.0)
    est = explain.get("est_hours_used", explain.get("est_hours_manual", 0.0))
    avail = explain.get("availability_hours", 0.0)

    # craft a punchy short line
    line = (f"{emoji} **{member}** — skill {skill_score:.1f} • fit {int(fit_ratio*100)}% "
            f"• est { _format_hours(est) } • avail { _format_hours(avail) }")
    return line

def long_explain(explain: Dict[str, Any]) -> str:
    """
    Build a longer, multi-line markdown explanation suitable for the details panel.
    Uses the cyberpunk narrator voice — confident, precise, and slightly dramatic.
    """
    member = explain.get("member", "unknown")
    final_score = explain.get("final_score", 0.0)
    emoji, conf = _score_to_confidence(final_score)
    skill_score = explain.get("skill_score", 0.0)
    wf = explain.get("workload_factor", 1.0)
    avail = explain.get("availability_hours", 0.0)
    workload = explain.get("workload_hours", 0.0)
    priority = explain.get("priority", "medium")
    est = explain.get("est_hours_used", explain.get("est_hours_manual", 0.0))
    fit_ratio = explain.get("fit_ratio", 0.0)
    resources_ok = explain.get("resources_ok", True)

    lines = []
    lines.append(f"{emoji} **Assignment Rationale — {member}**")
    lines.append("")
    lines.append(f"- **Final score:** {final_score:.2f} (confidence {int(conf*100)}%)")
    lines.append(f"- **Skill match:** {skill_score:.2f} — member meets the required skill profile.")
    lines.append(f"- **Workload factor:** {wf:.2f} — remaining availability `{_format_hours(max(0.0, avail - workload))}`")
    lines.append(f"- **Availability:** { _format_hours(avail) } total, **committed:** { _format_hours(workload) }")
    lines.append(f"- **Estimated hours (used):** { _format_hours(est) } — fit ratio `{int(fit_ratio*100)}%`")
    lines.append(f"- **Priority bonus:** `{priority}`")
    lines.append(f"- **Resource check:** {'✅ resources available' if resources_ok else '❌ insufficient resources — reassign or procure'}")
    lines.append("")
    lines.append("> **Why this selection?**")
    lines.append("The engine balances **skill fit**, **remaining availability**, and **task urgency**. "
                 "This candidate provides the best combined score while respecting resource and time constraints.")
    lines.append("")
    lines.append("_Tip: click 'View alternatives' to see other viable candidates and their trade-offs._")
    return "\n".join(lines)

# ---------- utilities to summarise full assignment map ----------
def summarize_assignments(assignments: Dict[str, str], explains: Dict[str, Dict[str, Any]]) -> str:
    """
    Create a short markdown summary for the whole assignment snapshot.
    Example:
      - T1 → Madhavan (🔵)
      - T2 → Keerthi (🟡)
    """
    rows = []
    for task_id, member in assignments.items():
        ex = explains.get(task_id, {})
        final_score = ex.get("final_score", 0.0)
        emoji, conf = _score_to_confidence(final_score)
        rows.append(f"- **{task_id}** → **{member}** — {emoji} score {final_score:.2f}")
    header = "### Assignment Snapshot\n\n"
    return header + "\n".join(rows)

def alternatives_for_task(task_id: str, all_explains: Dict[str, Dict[str, Any]]) -> str:
    """
    Given `all_explains` shaped as {member_name: explain_dict} for a specific task,
    return a markdown table-like string of alternatives sorted by final_score.
    """
    items = []
    for member, ex in all_explains.items():
        score = ex.get("final_score", 0.0)
        emoji, _ = _score_to_confidence(score)
        est = ex.get("est_hours_used", ex.get("est_hours_manual", 0.0))
        avail = ex.get("availability_hours", 0.0)
        items.append((score, member, emoji, est, avail, ex.get("resources_ok", True)))
    # sort descending by score
    items.sort(key=lambda x: x[0], reverse=True)
    lines = []
    lines.append("| Candidate | Score | Est hrs | Avail hrs | Resources |")
    lines.append("|---:|---:|---:|---:|:---:|")
    for score, member, emoji, est, avail, res in items:
        res_str = "✅" if res else "❌"
        lines.append(f"| {emoji} **{member}** | {score:.2f} | {est:.1f} | {avail:.1f} | {res_str} |")
    return "\n".join(lines)

# ---------- small formatter for Streamlit (dark cyberpunk tweaks) ----------
def streamlit_card_style() -> str:
    """
    Small CSS string to inject into Streamlit to create neon/glass card look.
    Use with st.markdown(streamlit_card_style(), unsafe_allow_html=True)
    """
    css = """
    <style>
    .flowfusion-card {
        background: linear-gradient(135deg, rgba(10,10,30,0.6), rgba(20,10,40,0.45));
        border: 1px solid rgba(120, 80, 255, 0.18);
        box-shadow: 0 8px 30px rgba(60, 20, 100, 0.25);
        padding: 12px;
        border-radius: 12px;
        color: #e6e6ff;
        font-family: "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }
    .flowfusion-small {
        color: #c9c4ff;
        font-size: 13px;
    }
    .flowfusion-emoji {
        font-size: 20px;
        margin-right: 6px;
    }
    </style>
    """
    return css

# ---------- helper: safe explain normaliser ----------
def normalize_explain(raw: Dict[str, Any]) -> Dict[str, Any]:
    """
    Ensure an explain dict has required fields and proper types for UI consumption.
    """
    out = {}
    out["member"] = raw.get("member", "unknown")
    out["skill_score"] = float(raw.get("skill_score", 0.0))
    out["workload_hours"] = float(raw.get("workload_hours", 0.0))
    out["availability_hours"] = float(raw.get("availability_hours", 0.0))
    out["workload_factor"] = float(raw.get("workload_factor", 1.0))
    out["availability_score"] = float(raw.get("availability_score", 0.0))
    out["priority_bonus"] = float(raw.get("priority_bonus", 0.0))
    out["est_hours_used"] = float(raw.get("est_hours_used", raw.get("est_hours_manual", 8.0)))
    out["fit_ratio"] = float(raw.get("fit_ratio", 0.0))
    out["resources_ok"] = bool(raw.get("resources_ok", True))
    out["final_score"] = float(raw.get("final_score", 0.0))
    return out
