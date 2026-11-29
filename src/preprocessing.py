from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

TARGET = "Maintenance_Required"

DROP_COLS = [
    "Vehicle_ID",
    "Engine_Temperature",
    "Battery_Status",
    "Last_Maintenance_Date",
    "Predictive_Score",
    "Maintenance_Type",
    "Maintenance_Cost",
    "Downtime_Maintenance",
    "Anomalies_Detected",
    "Failure_History",
    "Brake_Condition",
]

NUM_COLS = [
    "Year_of_Manufacture",
    "Usage_Hours",
    "Load_Capacity",
    "Actual_Load",
    "Tire_Pressure",
    "Fuel_Consumption",
    "Vibration_Levels",
    "Oil_Quality",
    "Delivery_Times",
    "Impact_on_Efficiency",
]

CAT_COLS = [
    "Make_and_Model",
    "Vehicle_Type",
    "Route_Info",
    "Weather_Conditions",
    "Road_Conditions",
]


def make_pipeline(model, num_cols=NUM_COLS, cat_cols=CAT_COLS):
    preprocessor = ColumnTransformer([
        ("num", StandardScaler(), num_cols),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat_cols),
    ])
    return Pipeline([("preprocessor", preprocessor), ("model", model)])
