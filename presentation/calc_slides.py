"""Расчеты для слайдов защиты проекта.

    python presentation/calc_slides.py <корень репозитория> <revised_logistics_dataset_V2.csv> <результат.json>

Числа по моделям команды совпадают с отчетами до шестого знака на версиях пакетов команды: scikit-learn 1.8.0,
numpy 2.4.3, pandas 3.0.1. На других версиях метрики отличаются в третьем знаке, версии записаны в результат.
"""
import hashlib
import json
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import shap
import sklearn
from scipy.spatial import cKDTree
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, balanced_accuracy_score,
                             confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import (StratifiedGroupKFold, StratifiedKFold, cross_val_score,
                                     train_test_split)

repo, data_path, out_path = (Path(a) for a in sys.argv[1:4])
sys.path.insert(0, str(repo))
from src.preprocessing import CAT_COLS, NUM_COLS, make_pipeline, split_features_target  # noqa: E402

R = lambda x: round(float(x), 6)  # noqa: E731
res = {"versions": {"sklearn": sklearn.__version__, "shap": shap.__version__,
                    "numpy": np.__version__, "pandas": pd.__version__}}

df = pd.read_csv(data_path)
y_all = df.Maintenance_Required
res["versions"]["sha256"] = hashlib.sha256(data_path.read_bytes()).hexdigest()

# ---------- 1. EDA ----------
rate = lambda s: R(s.mean())  # noqa: E731
eda = {"shape": list(df.shape), "missing": int(df.isna().sum().sum()), "target_mean": rate(y_all),
       "target_counts": {str(k): int(v) for k, v in y_all.value_counts().sort_index().items()},
       "engine_temperature_nunique": int(df.Engine_Temperature.nunique()),
       "battery_status_share45": R((np.abs(df.Battery_Status - 45) < 1e-9).mean()),
       "battery_status_top": {str(k): int(v) for k, v in df.Battery_Status.round(0).value_counts().head(3).items()}}
fh = np.round(df.Failure_History).astype(int)
for name, col in [("rate_by_brake", df.Brake_Condition), ("rate_by_failure", fh)]:
    table = y_all.groupby(col).agg(["size", "mean"])
    eda[name] = {str(k): {"n": int(r["size"]), "rate": R(r["mean"])} for k, r in table.iterrows()}
eda["rate_range"] = {}
for c in ["Make_and_Model", "Vehicle_Type", "Route_Info", "Weather_Conditions", "Road_Conditions"]:
    r = y_all.groupby(df[c]).mean()
    eda["rate_range"][c] = [R(r.min()), R(r.max())]
res["eda"] = eda

# ---------- 2. Сплит и модели команды ----------
X, y = split_features_target(df)
columns = NUM_COLS + CAT_COLS
X = X[columns]
X_tv, X_test, y_tv, y_test = train_test_split(X, y, test_size=.2, stratify=y, random_state=42)
X_train, X_valid, y_train, y_valid = train_test_split(X_tv, y_tv, test_size=.25, stratify=y_tv, random_state=42)


def pipeline(estimator, num_cols=NUM_COLS, cat_cols=CAT_COLS):
    pipe = make_pipeline(clone(estimator), num_cols, cat_cols)
    pipe.named_steps["preprocessor"].sparse_threshold = 0
    return pipe


def metrics(labels, prob, thr=.5):
    pred = (prob >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(labels, pred).ravel()
    return {"ROC_AUC": R(roc_auc_score(labels, prob)), "AP": R(average_precision_score(labels, prob)),
            "precision": R(precision_score(labels, pred, zero_division=0)),
            "recall": R(recall_score(labels, pred, zero_division=0)),
            "F1": R(f1_score(labels, pred, zero_division=0)), "accuracy": R(accuracy_score(labels, pred)),
            "balanced_accuracy": R(balanced_accuracy_score(labels, pred)),
            "errors": int((pred != labels).sum()), "FN": int(fn), "FP": int(fp)}


SEED = dict(early_stopping=False, random_state=42)
no_brake = dict(num_cols=NUM_COLS, cat_cols=[c for c in CAT_COLS if c != "Brake_Condition"])
no_key = dict(num_cols=[c for c in NUM_COLS if c != "Failure_History"],
              cat_cols=[c for c in CAT_COLS if c != "Brake_Condition"])
RF = dict(n_estimators=300, max_depth=12, min_samples_leaf=10, max_features="sqrt", bootstrap=True,
          class_weight=None, n_jobs=4, random_state=42)
specs = {
    "dummy": (DummyClassifier(strategy="most_frequent"), {}),
    "lr": (LogisticRegression(max_iter=1000), {}),
    "histgb": (HistGradientBoostingClassifier(max_iter=100, max_leaf_nodes=15, learning_rate=.1, **SEED), {}),
    "histgb_tuned": (HistGradientBoostingClassifier(max_iter=150, max_leaf_nodes=31, learning_rate=.05, **SEED), {}),
    "lr_no_brake": (LogisticRegression(max_iter=1000), no_brake),
    "histgb_tuned_no_brake": (HistGradientBoostingClassifier(max_iter=150, max_leaf_nodes=31, learning_rate=.05, **SEED), no_brake),
    "rf_gini_no_brake": (RandomForestClassifier(criterion="gini", **RF), no_brake),
    "rf_entropy_no_brake": (RandomForestClassifier(criterion="entropy", **RF), no_brake),
    "lr_no_key": (LogisticRegression(max_iter=1000), no_key),
    "histgb_tuned_no_key": (HistGradientBoostingClassifier(max_iter=150, max_leaf_nodes=31, learning_rate=.05, **SEED), no_key),
}
fitted, probs = {}, {}
res["models"] = {"split": [len(X_train), len(X_valid), len(X_test)], "n_features": len(columns),
                 "train_target_mean": rate(y_train)}
for name, (est, kw) in specs.items():
    pipe = pipeline(est, **kw)
    pipe.fit(X_train, y_train)
    pv = pipe.predict_proba(X_valid)[:, 1]
    pt = pipe.predict_proba(X_test)[:, 1]
    fitted[name], probs[name] = pipe, (pv, pt)
    res["models"][name] = {"validation": metrics(y_valid, pv), "test": metrics(y_test, pt)}
    print(name, res["models"][name]["validation"]["ROC_AUC"], res["models"][name]["test"]["ROC_AUC"], flush=True)

noise = ((np.round(X.Failure_History).astype(int) == 0) & X.Brake_Condition.isin(["Good", "Fair"])).to_numpy()
aucs = cross_val_score(pipeline(specs["histgb"][0]), X[noise], y[noise],
                       cv=StratifiedKFold(5, shuffle=True, random_state=42), scoring="roc_auc")
res["eda"]["noise_slice"] = {"share": rate(noise), "n": int(noise.sum()), "target_mean": rate(y[noise]),
                             "cv5_roc_auc_histgb": R(aucs.mean()), "folds": [R(a) for a in aucs]}
print("noise slice cv auc", R(aucs.mean()), flush=True)

# ---------- 3. SHAP ----------
SENS = ["Usage_Hours", "Load_Capacity", "Actual_Load", "Tire_Pressure", "Fuel_Consumption",
        "Vibration_Levels", "Oil_Quality", "Battery_Status"]


def base_columns(pre, num_cols, cat_cols):
    enc = pre.named_transformers_["cat"]
    return np.array(num_cols + [feat for feat, cats in zip(cat_cols, enc.categories_) for _ in cats])


rng = np.random.default_rng(42)
sample_idx = np.sort(rng.choice(len(X_test), size=5000, replace=False))
Xs = X_test.iloc[sample_idx]
res["shap"] = {}
for name in ["histgb_tuned", "lr"]:
    pipe = fitted[name]
    pre, model = pipe.named_steps["preprocessor"], pipe.named_steps["model"]
    base = base_columns(pre, NUM_COLS, CAT_COLS)
    Xt = pre.transform(Xs)
    if name == "lr":
        masker = shap.maskers.Independent(pre.transform(X_train.iloc[:1000]))
        sv = shap.explainers.LinearExplainer(model, masker)(Xt).values
    else:
        sv = shap.TreeExplainer(model)(Xt).values
    contrib = pd.Series(np.abs(sv).sum(axis=0), index=base).groupby(level=0).sum()
    contrib = contrib / contrib.sum()
    total = float(np.abs(sv).sum(axis=1).mean())
    out = {"mean_abs_share": {k: R(v) for k, v in contrib.sort_values(ascending=False).items()},
           "mean_abs_total": R(total)}
    frame = pd.DataFrame(sv, columns=base).T.groupby(level=0).sum().T
    fh_s = np.round(Xs.Failure_History).to_numpy().astype(int)
    br_s = Xs.Brake_Condition.to_numpy()
    fh_col, br_col = frame.Failure_History.to_numpy(), frame.Brake_Condition.to_numpy()
    out["failure_history"] = {"0": R(fh_col[fh_s == 0].mean()), "1": R(fh_col[fh_s == 1].mean())}
    out["brake_condition"] = {str(k): R(br_col[br_s == k].mean()) for k in sorted(set(br_s))}
    res["shap"][name] = out

# ---------- 4. Ошибки и порог ----------
pv, pt = probs["histgb_tuned"]
tn, fp, fn, tp = confusion_matrix(y_test, (pt >= .5).astype(int)).ravel()
res["errors"] = {"confusion": {"TN": int(tn), "FP": int(fp), "FN": int(fn), "TP": int(tp)},
                 "thresholds": {}}
for split_name, labels, prob in [("validation", y_valid, pv), ("test", y_test, pt)]:
    res["errors"]["thresholds"][split_name] = {str(t): metrics(labels, prob, t) for t in (.3, .4, .45, .5)}
pred = (pt >= .5).astype(int)
err = (pred != y_test).to_numpy()
sl = {"by_failure": {}, "by_brake": {}, "cross": {}}
for k in sorted(np.round(X_test.Failure_History).astype(int).unique()):
    m = (np.round(X_test.Failure_History).astype(int) == k).to_numpy()
    sl["by_failure"][str(k)] = {"n": int(m.sum()), "error_rate": rate(err[m]), "share_of_errors": rate(err[m].sum() / err.sum())}
for k in sorted(X_test.Brake_Condition.unique()):
    m = (X_test.Brake_Condition == k).to_numpy()
    sl["by_brake"][str(k)] = {"n": int(m.sum()), "error_rate": rate(err[m]), "share_of_errors": rate(err[m].sum() / err.sum())}
for (a, b), idx in X_test.groupby([np.round(X_test.Failure_History).astype(int), "Brake_Condition"]).groups.items():
    e = err[X_test.index.get_indexer(idx)]
    sl["cross"][f"{a}|{b}"] = {"n": int(len(idx)), "error_rate": rate(e), "share_of_errors": rate(e.sum() / err.sum())}
fn_mask = (pred == 0) & (y_test.to_numpy() == 1)
sl["fn_share_of_errors"] = rate(fn_mask.sum() / err.sum())
sl["fn_by_failure"] = {str(k): R(fn_mask[(np.round(X_test.Failure_History).astype(int) == k).to_numpy()].sum() / fn_mask.sum())
                       for k in sorted(np.round(X_test.Failure_History).astype(int).unique())}
res["errors"]["slices"] = sl

# ---------- 5. Дубли машин ----------
df["year_r"] = np.round(df.Year_of_Manufacture).astype(int)
Z = (df[SENS] / df[SENS].std()).to_numpy()
parent = np.arange(len(df))


def find(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


key = ["Make_and_Model", "Vehicle_Type", "Route_Info", "Last_Maintenance_Date", "Weather_Conditions",
       "Road_Conditions", "Brake_Condition", "Maintenance_Required", "year_r"]
for idx in df.groupby(key, sort=False).indices.values():
    if len(idx) > 1:
        for a, b in cKDTree(Z[idx]).query_pairs(.12):
            ra, rb = find(idx[a]), find(idx[b])
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
_, gid = np.unique([find(i) for i in range(len(df))], return_inverse=True)
size = np.bincount(gid)
# расстояния по восьми датчикам: внутри групп, до другой машины с теми же полями, между случайными парами
within, oa, ob, od = [], [], [], []
for idx in df.groupby(key, sort=False).indices.values():
    if len(idx) < 2:
        continue
    a, b = np.array(list(combinations(idx, 2))).T
    d = np.sqrt(((Z[a] - Z[b]) ** 2).sum(axis=1))
    same = gid[a] == gid[b]
    within.append(d[same])
    oa.append(a[~same]), ob.append(b[~same]), od.append(d[~same])
within, oa, ob, od = np.concatenate(within), np.concatenate(oa), np.concatenate(ob), np.concatenate(od)
nearest = np.full(len(df), np.inf)
np.minimum.at(nearest, oa, od)
np.minimum.at(nearest, ob, od)
has_other = np.isfinite(nearest)
i, j = rng.integers(0, len(df), 400000), rng.integers(0, len(df), 400000)
rnd = np.sqrt(((Z[i] - Z[j]) ** 2).sum(axis=1))
dup = {"groups": int(len(size)), "singletons": int((size == 1).sum()),
       "rows_in_repeat_groups": int(size[size >= 2].sum()),
       "share_in_repeat_groups": rate(size[size >= 2].sum() / len(df)), "max_group_size": int(size.max()),
       "size_counts": {str(k): int(v) for k, v in pd.Series(size).value_counts().sort_index().items()},
       "within_group_distance": {"max": R(within.max()), "median": R(np.median(within))},
       "same_key_other_vehicle_distance": {"rows": int(has_other.sum()), "nearest_min": R(nearest[has_other].min()),
                                           "nearest_median": R(np.median(nearest[has_other]))},
       "random_pair_distance": {"median": R(np.median(rnd)), "p01": R(np.percentile(rnd, 1))}}
print("distances: within max", within.max(), "| other vehicle min", nearest[has_other].min(),
      "median", np.median(nearest[has_other]), "| random median", np.median(rnd), "p01", np.percentile(rnd, 1), flush=True)
g_train, g_valid, g_test = gid[X_train.index], gid[X_valid.index], gid[X_test.index]
dup["valid_with_copy_in_train"] = rate(np.isin(g_valid, g_train))
dup["test_with_copy_in_train"] = rate(np.isin(g_test, g_train))
clean = ~np.isin(g_test, np.union1d(g_train, g_valid))
dup["test_without_copies"] = {"n": int(clean.sum()),
                              "histgb_tuned": R(roc_auc_score(y_test[clean], pt[clean])),
                              "lr": R(roc_auc_score(y_test[clean], probs["lr"][1][clean]))}
X_c, y_c, g_c = pd.concat([X_train, X_valid]), pd.concat([y_train, y_valid]), np.concatenate([g_train, g_valid])
dup["cv5"] = {}
splitters = {"random": StratifiedKFold(5, shuffle=True, random_state=42),
             "group": StratifiedGroupKFold(5, shuffle=True, random_state=42)}
for scheme, splitter in splitters.items():
    for name in ["lr", "histgb_tuned", "lr_no_key", "histgb_tuned_no_key"]:
        aucs = []
        for tr, va in splitter.split(X_c, y_c, groups=g_c):
            pipe = pipeline(*specs[name][:1], **specs[name][1])
            pipe.fit(X_c.iloc[tr], y_c.iloc[tr])
            aucs.append(roc_auc_score(y_c.iloc[va], pipe.predict_proba(X_c.iloc[va])[:, 1]))
        dup["cv5"][f"{name}|{scheme}"] = {"mean": R(np.mean(aucs)), "std": R(np.std(aucs)), "folds": [R(a) for a in aucs]}
        print(name, scheme, R(np.mean(aucs)), flush=True)
res["duplicates"] = dup

idx_noise = np.flatnonzero(noise)
aucs_g = cross_val_score(pipeline(specs["histgb"][0]), X.iloc[idx_noise], y.iloc[idx_noise], groups=gid[idx_noise],
                         cv=StratifiedGroupKFold(5, shuffle=True, random_state=42), scoring="roc_auc")
res["eda"]["noise_slice"]["cv5_roc_auc_histgb_by_vehicle"] = R(aucs_g.mean())
print("noise slice cv auc by vehicle", R(aucs_g.mean()), flush=True)

# ---------- 6. Порог и цена ошибки ----------
grid = [round(t, 2) for t in np.arange(.2, .61, .05)]
cost = {"thresholds": [str(t) for t in grid]}
for split_name, labels, prob in [("validation", y_valid, pv), ("test", y_test, pt)]:
    rows = [metrics(labels, prob, t) for t in grid]
    cost[split_name] = {"FN": [r["FN"] for r in rows], "FP": [r["FP"] for r in rows],
                        "errors": [r["errors"] for r in rows]}
    for k in (5, 10, 20):
        c = [k * r["FN"] + r["FP"] for r in rows]
        cost[split_name][f"cost_miss_{k}"] = c
        cost[split_name][f"best_threshold_miss_{k}"] = grid[int(np.argmin(c))]
    print(split_name, "FN", cost[split_name]["FN"], "FP", cost[split_name]["FP"], flush=True)
    print(split_name, "cost 10:", cost[split_name]["cost_miss_10"],
          "best", cost[split_name]["best_threshold_miss_10"], flush=True)
res["cost"] = cost

out_path.write_text(json.dumps(res, ensure_ascii=False, indent=1))
print("saved", out_path)
