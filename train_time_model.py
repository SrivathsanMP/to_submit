# train_time_model.py
"""
FlowFusion — Time Estimation Trainer (Cyberpunk Edition)

Purpose
-------
- Train a regression model that predicts task completion hours.
- Model input features:
    * req_sum: sum of required skill levels for the task
    * complexity: task complexity (1..10)
    * avg_member_skill: average skill level of candidate(s) (optional)
    * historical_multipliers (optional) - placeholder for future data
- Saves model to: data/time_model.joblib

Design choices (hackathon-optimized)
-----------------------------------
- RandomForestRegressor for stable, non-linear predictions without heavy tuning.
- Synthetic demo-data generator included so the app can be run even without historical logs.
- Clean functions for training, evaluating, and saving the model.
- Dramatic but clear logging for the judges' demo output.
"""

import os
import math
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, r2_score

MODEL_PATH = os.path.join("data", "time_model.joblib")
SEED = 42

def _generate_synthetic_data(n_samples: int = 1200, random_state: int = SEED) -> pd.DataFrame:
    """
    Create synthetic training data that mimics realistic tasks.
    Columns: req_sum, complexity, avg_skill, est_hours
    """
    rng = np.random.RandomState(random_state)
    records = []
    for _ in range(n_samples):
        # required skills sum (5..40)
        req_sum = rng.randint(5, 41)
        # complexity 1..10
        complexity = rng.randint(1, 11)
        # avg team skill 3..10
        avg_skill = rng.uniform(3.0, 10.0)
        # baseline hours from req_sum and complexity; better teams are faster
        base = req_sum * (complexity / 3.0)
        speed_factor = (8.0 / max(1.0, avg_skill))  # higher avg_skill -> lower time
        noise = rng.normal(0, base * 0.08)  # 8% noise
        est_hours = max(1.0, base * speed_factor + noise)
        # occasional resource delays (spike)
        if rng.rand() < 0.07:
            est_hours *= rng.uniform(1.1, 1.6)
        records.append({
            "req_sum": float(req_sum),
            "complexity": float(complexity),
            "avg_skill": float(avg_skill),
            "est_hours": float(est_hours)
        })
    return pd.DataFrame(records)

def train_model_from_dataframe(df: pd.DataFrame, save_path: str = MODEL_PATH, random_state: int = SEED):
    """
    Train RandomForest model and persist it. Returns trained model and metrics.
    """
    X = df[["req_sum", "complexity", "avg_skill"]].values
    y = df["est_hours"].values

    X_train, X_val, y_train, y_val = train_test_split(X, y, test_size=0.18, random_state=random_state)

    # Model: Balanced complexity for a hackathon demo
    model = RandomForestRegressor(n_estimators=120, max_depth=12, random_state=random_state, n_jobs=-1)
    model.fit(X_train, y_train)

    # Eval
    y_pred = model.predict(X_val)
    mae = mean_absolute_error(y_val, y_pred)
    r2 = r2_score(y_val, y_pred)

    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    joblib.dump(model, save_path)

    print("=== FlowFusion Time Model Trained ===")
    print(f"Saved model to: {save_path}")
    print(f"Validation MAE: {mae:.3f} hours")
    print(f"Validation R^2: {r2:.3f}")
    return model, {"mae": mae, "r2": r2}

def train_and_preview(n_samples: int = 1200):
    """
    High-level convenience function: generate synthetic data, train model,
    and show a tiny preview dataframe and metrics.
    """
    print("🔮 Generating synthetic training data...")
    df = _generate_synthetic_data(n_samples=n_samples)
    print("🧪 Sample records (first 6):")
    print(df.head(6).to_string(index=False))
    model, metrics = train_model_from_dataframe(df)
    print("✅ Training complete.")
    return model, metrics

def load_model(path: str = MODEL_PATH):
    """Load a saved model if present, otherwise return None."""
    if os.path.exists(path):
        try:
            return joblib.load(path)
        except Exception as e:
            print("Failed to load model:", e)
            return None
    return None

# Small CLI behavior for convenience during demos
if __name__ == "__main__":
    # Demo-run: train and show evaluation
    model = load_model()
    if model is None:
        print("No existing model found — training a demo model now.")
        model, metrics = train_and_preview(n_samples=900)
    else:
        print("Model already exists at", MODEL_PATH)
        # small sanity check
        test_df = _generate_synthetic_data(40, random_state=SEED+7)
        X_test = test_df[["req_sum", "complexity", "avg_skill"]].values
        preds = model.predict(X_test)
        print("Sample predictions (first 8):")
        for i in range(min(8, len(preds))):
            print(f" req_sum={test_df['req_sum'].iloc[i]:.1f} comp={test_df['complexity'].iloc[i]:.1f} "
                  f"avg_skill={test_df['avg_skill'].iloc[i]:.1f} => pred={preds[i]:.1f}h")
