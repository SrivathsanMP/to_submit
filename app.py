# app.py
"""
FlowFusion — Cyberpunk Streamlit UI (Main)
"""

import streamlit as st
import json, os
from typing import Dict, Any

# Local modules
from data_layer import init_data, save_data
from engine import compute_raw_scores, assign_tasks_advanced
from xai import (
    short_explain, long_explain, summarize_assignments,
    alternatives_for_task, streamlit_card_style
)
from train_time_model import train_and_preview, load_model as load_time_model
from utils import load_time_model as utils_load_time_model
from timeline import build_timeline

import plotly.graph_objects as go
import pandas as pd

# ---- Page config -------------------------------------------------------------
st.set_page_config(
    page_title="FlowFusion — AI Allocator",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ---- Cyberpunk CSS -----------------------------------------------------------
CYBER_CSS = """
<style>
[data-testid="stAppViewContainer"] {
  background: radial-gradient(ellipse at top left, #0b0713 0%, #06040a 40%, #05020a 100%);
  color: #e6e6ff;
}
.header { font-size:30px; font-weight:700; color: #ffffff; }
.neon { color: #b9a2ff; }
.stButton>button {
  background: linear-gradient(90deg,#7b4bff,#00d0ff);
  color: #020214; font-weight:700; border-radius:10px;
}
.card {
  background: rgba(15,10,30,0.6);
  padding: 14px; border-radius: 12px;
}
.small-muted { color: #bdb7ff; font-size:13px; }
</style>
"""
st.markdown(CYBER_CSS, unsafe_allow_html=True)
st.markdown(streamlit_card_style(), unsafe_allow_html=True)

# ---- Load data (NO CACHE) ----------------------------------------------------
def load_data_once():
    return init_data()

data = load_data_once()
members = data.get("members", [])
tasks = data.get("tasks", [])

# ---- Load ML model -----------------------------------------------------------
time_model = utils_load_time_model() or load_time_model()

# ---- Sidebar -----------------------------------------------------------------
with st.sidebar:
    st.markdown("<div class='header neon'>FlowFusion</div>", unsafe_allow_html=True)
    st.divider()

    if st.button("Train time-estimation model"):
        with st.spinner("Training time model..."):
            model, metrics = train_and_preview(n_samples=900)
            st.success(f"Trained — MAE {metrics['mae']:.2f}h")
            st.rerun()

    if st.button("Save current data"):
        save_data({"members": members, "tasks": tasks})
        st.success("Saved data.json")
        st.rerun()

# ---- Summary -----------------------------------------------------------------
col1, col2, col3 = st.columns([2,4,2])

with col1:
    st.markdown("<div class='card'><h3>Team</h3></div>", unsafe_allow_html=True)
    for m in members:
        st.markdown(
            f"<div class='card small-muted'>• {m['name']} — avail {m['availability_hours']}h — workload {m['workload_hours']}h</div>",
            unsafe_allow_html=True
        )

with col2:
    st.markdown("<div class='card'><h3 class='neon'>Mission Control</h3></div>", unsafe_allow_html=True)

with col3:
    st.markdown("<div class='card'><h3>Stats</h3></div>", unsafe_allow_html=True)
    st.metric("Members", len(members))
    st.metric("Tasks", len(tasks))

st.divider()

# ---- Workload & Skills Charts ------------------------------------------------
st.markdown("<div class='card'><h3 class='neon'>Workload & Skills</h3></div>", unsafe_allow_html=True)
wcol1, wcol2 = st.columns([2,3])

with wcol1:
    names = [m["name"] for m in members]
    workloads = [m["workload_hours"] for m in members]
    avail = [m["availability_hours"] for m in members]

    fig = go.Figure()
    fig.add_trace(go.Bar(name="Workload", x=names, y=workloads))
    fig.add_trace(go.Bar(name="Availability", x=names, y=avail))
    fig.update_layout(barmode="group", template="plotly_dark")
    st.plotly_chart(fig, use_container_width=True)

with wcol2:
    skill_set = set()
    for m in members:
        skill_set.update(m["skills"].keys())
    skill_list = sorted(list(skill_set))

    if skill_list:
        heat = [[m["skills"].get(s, 0) for s in skill_list] for m in members]
        df = pd.DataFrame(heat, index=names, columns=skill_list)
        fig2 = go.Figure(data=go.Heatmap(z=df.values, x=df.columns, y=df.index))
        fig2.update_layout(template="plotly_dark")
        st.plotly_chart(fig2, use_container_width=True)

st.divider()

# ---- Assignment Engine -------------------------------------------------------
st.markdown("<div class='card'><h3 class='neon'>Assignment Engine</h3></div>", unsafe_allow_html=True)

left, right = st.columns([2,3])

with left:
    fairness_cap = st.slider("Fairness cap", 1, 5, 2)
    limit_hours = st.number_input("Optional max hours", 0.0)
    cap = None if limit_hours == 0 else limit_hours

    if st.button("Run Advanced Optimizer"):
        with st.spinner("Optimizing..."):
            assignment, explains, status = assign_tasks_advanced(
                members, tasks, max_hours_per_member=cap,
                fairness_cap=fairness_cap, model=time_model
            )
            st.success(f"Status: {status}")
            st.markdown(summarize_assignments(assignment, explains), unsafe_allow_html=True)

            with open("data/last_assignment.json", "w") as f:
                json.dump({"assignment": assignment, "explains": explains}, f, indent=2)

with right:
    for t in tasks:
        st.markdown(
            f"<div class='card'><b>{t['id']} — {t['task']}</b>"
            f"<div class='small-muted'>est {t['est_hours_manual']}h • p:{t['priority']}</div></div>",
            unsafe_allow_html=True
        )

st.divider()

# ---- Timeline ----------------------------------------------------------------
st.markdown("<div class='card'><h3 class='neon'>Timeline</h3></div>", unsafe_allow_html=True)

if os.path.exists("data/last_assignment.json"):
    with open("data/last_assignment.json") as f:
        snap = json.load(f)
    fig_t = build_timeline(snap["assignment"], snap["explains"], tasks)
    st.plotly_chart(fig_t, use_container_width=True)
else:
    st.info("Run optimizer first.")

# ---- Explainability ----------------------------------------------------------
st.markdown("<div class='card'><h3 class='neon'>Explainability</h3></div>", unsafe_allow_html=True)

sel = st.selectbox("Select task", [t["id"] for t in tasks] if tasks else [])

if sel:
    t = next(x for x in tasks if x["id"] == sel)
    explains = compute_raw_scores(members, t, model=time_model)
    st.markdown(alternatives_for_task(sel, explains), unsafe_allow_html=True)

    if os.path.exists("data/last_assignment.json"):
        with open("data/last_assignment.json") as f:
            snap = json.load(f)
        assigned = snap["assignment"].get(sel)
        if assigned:
            st.markdown(f"**Assigned to: {assigned}**")
            st.markdown(long_explain(explains[assigned]), unsafe_allow_html=True)

# ---- Data Editor -------------------------------------------------------------
st.markdown("<div class='card'><h3 class='neon'>Data Editor</h3></div>", unsafe_allow_html=True)

with st.expander("Edit JSON"):
    cur = json.dumps({"members": members, "tasks": tasks}, indent=2)
    edited = st.text_area("data.json", cur)
    if st.button("Save JSON"):
        try:
            newd = json.loads(edited)
            save_data(newd)
            st.success("Saved!")
            st.rerun()
        except:
            st.error("Invalid JSON")

# ---- Add Member --------------------------------------------------------------
st.markdown("### Add Member")
with st.form("add_member"):
    nm = st.text_input("Name")
    skills = st.text_input("skills (k:v)")
    wh = st.number_input("Workload", 0.0)
    ah = st.number_input("Availability", 0.0, value=24.0)
    res = st.text_input("resources (k:v)")

    if st.form_submit_button("Add"):
        sk, rs = {}, {}

        for kv in skills.split(","):
            if ":" in kv:
                k,v = kv.split(":")
                sk[k.strip()] = float(v.strip())

        for kv in res.split(","):
            if ":" in kv:
                k,v = kv.split(":")
                rs[k.strip()] = float(v.strip())

        members.append({
            "name": nm,
            "skills": sk,
            "workload_hours": wh,
            "availability_hours": ah,
            "resources": rs
        })

        save_data({"members": members, "tasks": tasks})
        st.success("Added!")
        st.rerun()

# ---- Add Task ---------------------------------------------------------------
st.markdown("### Add Task")
with st.form("add_task"):
    tid = st.text_input("Task ID", f"T{len(tasks)+1}")
    nm = st.text_input("Task title")
    req = st.text_input("required_skills (k:v)")
    hrs = st.number_input("Hours", 1.0)
    comp = st.slider("Complexity", 1, 10, 5)
    pr = st.selectbox("Priority", ["high","medium","low"])
    rs = st.text_input("resources_needed (k:v)")

    if st.form_submit_button("Add Task"):
        r1, r2 = {}, {}

        for kv in req.split(","):
            if ":" in kv:
                k,v = kv.split(":")
                r1[k.strip()] = float(v.strip())

        for kv in rs.split(","):
            if ":" in kv:
                k,v = kv.split(":")
                r2[k.strip()] = float(v.strip())

        tasks.append({
            "id": tid,
            "task": nm,
            "required_skills": r1,
            "est_hours_manual": hrs,
            "est_complexity": comp,
            "priority": pr,
            "resources_needed": r2
        })

        save_data({"members": members, "tasks": tasks})
        st.success("Added!")
        st.rerun()

st.caption("FlowFusion — AI Task Allocation")
