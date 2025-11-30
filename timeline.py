# timeline.py
"""
FlowFusion — Cyberpunk Timeline / Gantt Chart Generator (FINAL FIX)
"""

from typing import Dict, Any, List
import pandas as pd
import plotly.express as px
from datetime import datetime, timedelta

CYBER_COLORS = [
    "#7B4BFF", "#00D0FF", "#FF3EA5",
    "#FFD500", "#00FFA2", "#FF5F00", "#4BE8FF"
]

def _member_color_map(members: List[str]) -> Dict[str, str]:
    cmap = {}
    for i, m in enumerate(members):
        cmap[m] = CYBER_COLORS[i % len(CYBER_COLORS)]
    return cmap


def build_timeline(assignments: Dict[str, str],
                   explains: Dict[str, Dict[str, Any]],
                   tasks: List[Dict[str, Any]]):

    if not assignments:
        df_empty = pd.DataFrame({"Task":[], "Start":[], "Finish":[], "Member":[]})
        fig = px.timeline(df_empty, x_start="Start", x_end="Finish", y="Task")
        fig.update_layout(template="plotly_dark")
        return fig

    rows = []
    base_start = datetime.now()

    members = list({m for m in assignments.values()})
    colormap = _member_color_map(members)

    # UNIQUE TASK ORDER ensures hover is always correct
    ordered_task_ids = [t["id"] for t in tasks if t["id"] in assignments]

    for index, t in enumerate(tasks):
        tid = t["id"]
        if tid not in assignments:
            continue

        member = assignments[tid]
        ex = explains.get(tid, {})

        task_name = t.get("task", tid)

        est_hours = float(ex.get("est_hours_used", t.get("est_hours_manual", 8)))

        # FINAL FIX: UNIQUE NON-OVERLAPPING START TIMES
        unique_offset = ordered_task_ids.index(tid)
        start_time = base_start + timedelta(hours=unique_offset * 0.5)
        finish_time = start_time + timedelta(hours=est_hours)

        hover_txt = (
            f"<b>{task_name}</b><br>"
            f"Assigned to: <b>{member}</b><br>"
            f"Estimated: {est_hours:.1f}h<br>"
            f"Skill match: {ex.get('skill_score', 0):.2f}<br>"
            f"Fit ratio: {int(ex.get('fit_ratio', 0)*100)}%<br>"
            f"Priority: {t.get('priority','medium')}"
        )

        rows.append({
            "Task ID": tid,
            "Start": start_time,
            "Finish": finish_time,
            "Member": member,
            "Hover": hover_txt
        })

    df = pd.DataFrame(rows)

    fig = px.timeline(
        df,
        x_start="Start",
        x_end="Finish",
        y="Task ID",
        color="Member",
        color_discrete_map=colormap,
        hover_data={"Hover": True}
    )

    fig.update_traces(
        hovertemplate="%{customdata[0]}",
        customdata=df[["Hover"]]
    )

    fig.update_layout(
        template="plotly_dark",
        title="<b>FlowFusion — Neon Task Timeline</b>",
        xaxis_title="Time",
        yaxis_title="Task ID",
        font=dict(color="#E6E6FF", size=14),
        plot_bgcolor="rgba(8,6,20,0.7)",
        paper_bgcolor="rgba(5,3,15,1)",
        height=500,
    )

    fig.update_yaxes(autorange="reversed")

    print("TIMELINE VERSION: FINAL FIX LOADED")

    return fig
