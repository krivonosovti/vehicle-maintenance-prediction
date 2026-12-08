import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

TARGET = "Maintenance_Required"

EXCLUDED_COLS = {
    "Maintenance_Type",
    "Maintenance_Cost",
    "Predictive_Score",
    TARGET,
    # Pre-visit prediction: this counter is assumed to be read during service diagnostics.
    "Anomalies_Detected",
    # Cost/risk score and fields with unclear timing remain outside this experiment.
    "Delivery_Times",
    "Downtime_Maintenance",
    "Impact_on_Efficiency",
    "Severity_Score",
    "Maintenance_Level",
    "Maintenance_Level_Code",
}

ID_COLS = {"Vehicle_ID"}

NUM_COLS = [
    "Year_of_Manufacture",
    "Usage_Hours",
    "Load_Capacity",
    "Actual_Load",
    "Tire_Pressure",
    "Fuel_Consumption",
    "Vibration_Levels",
    "Oil_Quality",
    # Prior failures are available before the service visit.
    "Failure_History",
    "Battery_Status",
    "days_since_maintenance",
    "vehicle_age",
    "overload_ratio",

]

CAT_COLS = [
    "Make_and_Model",
    "Vehicle_Type",
    "Route_Info",
    "Weather_Conditions",
    "Road_Conditions",
    "Brake_Condition",
]


def make_features(df, decision_date="2024-12-31"):
    result = df.copy()
    decision_date = pd.Timestamp(decision_date)

    if {"Year_of_Manufacture", "Actual_Load", "Load_Capacity"}.issubset(result.columns):
        result["vehicle_age"] = decision_date.year - result["Year_of_Manufacture"]
        capacity = result["Load_Capacity"].where(result["Load_Capacity"].ne(0))
        result["overload_ratio"] = result["Actual_Load"] / capacity

    if "Last_Maintenance_Date" in result.columns:
        last_maintenance = pd.to_datetime(
            result["Last_Maintenance_Date"], errors="coerce"
        )
        result["days_since_maintenance"] = (
            decision_date - last_maintenance
        ).dt.days

    return result


def split_features_target(df, decision_date="2024-12-31"):
    data = make_features(df, decision_date=decision_date)
    y = data[TARGET].copy() if TARGET in data.columns else None
    X = data.drop(columns=list(EXCLUDED_COLS | ID_COLS), errors="ignore")
    return X, y


def make_pipeline(model, num_cols=NUM_COLS, cat_cols=CAT_COLS):
    """Build preprocessing and estimator pipeline for the available columns."""
    preprocessor = ColumnTransformer(
        [
            ("num", StandardScaler(), num_cols),
            ("cat", OneHotEncoder(handle_unknown="ignore"), cat_cols),
        ],
        remainder="drop",
    )
    return Pipeline([("preprocessor", preprocessor), ("model", model)])
