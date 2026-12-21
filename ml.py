"""Performance prediction. Trains on data/students.csv if present, else on synthetic demo data."""
import os
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

FEATURES = ["study_hours", "attendance", "assignments", "consistency", "previous_score"]


def load_data():
    if os.path.exists("data/students.csv"):
        df = pd.read_csv("data/students.csv")
        for col in FEATURES + ["final_score"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df = df.dropna(subset=["final_score"])
        df[FEATURES] = df[FEATURES].fillna(df[FEATURES].median())
        return df, "students.csv"
    r = np.random.default_rng(42)
    n = 1000
    df = pd.DataFrame({
        "study_hours": r.uniform(0, 8, n), "attendance": r.uniform(40, 100, n),
        "assignments": r.uniform(20, 100, n), "consistency": r.uniform(0, 100, n),
        "previous_score": r.uniform(35, 95, n)})
    df["final_score"] = (2.5 * df.study_hours + .18 * df.attendance + .12 * df.assignments
                         + .06 * df.consistency + .38 * df.previous_score
                         + r.normal(0, 4, n)).clip(0, 100)
    return df, "synthetic demo data"


data, SOURCE = load_data()
X_train, X_test, y_train, y_test = train_test_split(data[FEATURES], data.final_score, test_size=.2, random_state=42)
model = RandomForestRegressor(n_estimators=150, min_samples_leaf=3, random_state=42).fit(X_train, y_train)
pred = model.predict(X_test)
METRICS = {"mae": round(mean_absolute_error(y_test, pred), 2), "r2": round(r2_score(y_test, pred), 2), "source": SOURCE}


def predict(stats):
    return round(float(model.predict(pd.DataFrame([stats])[FEATURES])[0]), 1)


def recommend(s):
    tips = []
    if s["study_hours"] < 3: tips.append("Study time is low. Add one focused 45-minute block each day.")
    if s["attendance"] < 75: tips.append("Attendance is below 75%. Attend upcoming classes to recover.")
    if s["assignments"] < 80: tips.append("Finish pending assignments, starting with the nearest deadline.")
    if s["consistency"] < 60: tips.append("Study on more days. Short daily sessions beat occasional long ones.")
    if s["previous_score"] < 60: tips.append("Revise last term's weak topics with past question papers.")
    return tips or ["You are on track. Keep the same routine."]


def compare():
    from sklearn.linear_model import LinearRegression
    from sklearn.tree import DecisionTreeRegressor
    out = []
    for name, m in [("Linear Regression", LinearRegression()),
                    ("Decision Tree", DecisionTreeRegressor(max_depth=6, random_state=42)),
                    ("Random Forest (used)", model)]:
        p = m.fit(X_train, y_train).predict(X_test)
        out.append(dict(name=name, mae=round(mean_absolute_error(y_test, p), 2), r2=round(r2_score(y_test, p), 3)))
    return out
