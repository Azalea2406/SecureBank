"""Fraud scoring with a RandomForest trained on synthetic data."""
import numpy as np
from sklearn.ensemble import RandomForestClassifier

def _train():
    rng = np.random.default_rng(42)
    n = 4000
    amount = rng.exponential(5000, n)          # rupees
    hour = rng.integers(0, 24, n)
    new_payee = rng.integers(0, 2, n)
    recent = rng.poisson(1.5, n)               # transfers in the last hour
    risk = ((amount > 20000).astype(int) + (hour < 5) + new_payee + (recent > 3))
    label = (risk + rng.random(n) * 0.5) >= 2.2  # synthetic rule plus noise
    X = np.column_stack([amount, hour, new_payee, recent])
    return RandomForestClassifier(n_estimators=50, max_depth=6, random_state=42).fit(X, label)

MODEL = _train()

def score(amount_rupees, hour, new_payee, recent):
    return float(MODEL.predict_proba([[amount_rupees, hour, new_payee, recent]])[0][1])
