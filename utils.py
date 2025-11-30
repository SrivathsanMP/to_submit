# utils.py
"""
FlowFusion — Utility Toolkit (Cyberpunk Edition)
------------------------------------------------
This file holds all miscellaneous helpers that support the main engine and UI:
 - Time estimation wrappers
 - Model loading
 - Normalization utilities
 - Formatting helpers
 - Safe blending of manual and ML estimates
"""

import os
import joblib
from typing import Dict, Any

MODEL_PATH = "data/time_model.joblib"

# ------------------------------------------------------------
#  MODEL LOADING
# ------------------------------------------------------------

def load_time_model(path: str = MODEL_PATH):
    """
    Load the RandomForest model saved in data/time_model.joblib.
    If the model does not exist or fails to load, returns None.
    """
    if os.path.exists(path):
        try:
            return joblib.load(path)
        except Exception as e:
            print("⚠️ [FlowFusion] Failed to load model:", e)
            return None
    return None

# ------------------------------------------------------------
#  TIME ESTIMATION BLENDING
# ------------------------------------------------------------

def estimate_time_for_task(model: Any, task: Dict[str, Any], members: Dict[str, Any] = None) -> float:
    """
    Estimate task duration using:
      - Manual estimate (task['est_hours_manual'])
      - ML estimate (model.predict)
      - Soft blending based on model availability

    Feature vector expected by the model:
       [req_sum, complexity, avg_member_skill]
    """
    # Manual fallback
    manual = float(task.get("est_hours_manual", 8.0))

    # If no model → fallback purely to manual estimate
    if model is None:
        return manual

    try:
        req = task.get("required_skills", {})
        req_sum = float(sum(req.values())) if req else 10.0

        complexity = float(task.get("est_complexity", manual))

        # If member skills were passed, average them; otherwise default
        if members:
            try:
                all_skills = []
                for m in members:
                    sk = m.get("skills", {})
                    if sk:
                        all_skills.append(sum(sk.values()) / max(1, len(sk)))
                if not all_skills:
                    avg_skill = 6.0
                else:
                    avg_skill = sum(all_skills) / len(all_skills)
            except Exception:
                avg_skill = 6.0
        else:
            avg_skill = 6.0

        features = [[req_sum, complexity, avg_skill]]
        predicted = float(model.predict(features)[0])

        # Blend model + manual: 30% model influence (tunable)
        blended = 0.7 * manual + 0.3 * predicted
        return max(1.0, blended)

    except Exception as e:
        print("⚠️ [FlowFusion] Model estimation failed, fallback to manual. Error:", e)
        return manual

# ------------------------------------------------------------
#  FORMAT HELPERS
# ------------------------------------------------------------

def fmt_hours(h: float) -> str:
    """Format hours for UI."""
    try:
        return f"{float(h):.1f}h"
    except:
        return f"{h}h"

def fmt_percent(p: float) -> str:
    try:
        return f"{float(p)*100:.0f}%"
    except:
        return f"{p}%"

# ------------------------------------------------------------
#  NORMALIZATION UTILITIES
# ------------------------------------------------------------

def safe_float(v, default=0.0) -> float:
    """Convert to float safely."""
    try:
        return float(v)
    except Exception:
        return default

def clamp(v: float, lo: float, hi: float) -> float:
    """Clamp a value between lo and hi."""
    return max(lo, min(hi, v))

# ------------------------------------------------------------
#  SMALL DEBUG / LOGGING UTILITIES
# ------------------------------------------------------------

def log(msg: str):
    """Simple styled logger."""
    print(f"[FlowFusion] {msg}")

# ------------------------------------------------------------
#  ASSIGNMENT SNAPSHOT UTILITY
# ------------------------------------------------------------

def build_member_load_map(assignments: Dict[str, str], explains: Dict[str, Dict[str, Any]]) -> Dict[str, float]:
    """
    Compute cumulative assigned hours per member from explains.
    Useful for fairness graphs, workload heatmaps, Gantt charts, etc.
    """
    load_map = {}
    for tid, member in assignments.items():
        ex = explains.get(tid, {})
        est = safe_float(ex.get("est_hours_used", 0.0))
        load_map[member] = load_map.get(member, 0.0) + est
    return load_map
