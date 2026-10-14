import json
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

import joblib
import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder


BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "city_hour.csv"
DATASET_URL = (
    "https://www.kaggle.com/api/v1/datasets/download/"
    "rohanrao/air-quality-data-in-india/city_hour.csv"
)
MODEL_DIR = BASE_DIR / "models"
MODEL_PATH = MODEL_DIR / "india_aqi_forecast_model.joblib"
METRICS_PATH = MODEL_DIR / "india_aqi_forecast_metrics.json"

TARGET = "AQI"

NUMERIC_FEATURES = [
    "AQI",
    "AQI_lag_1",
    "AQI_lag_24",
    "hour_sin",
    "hour_cos",
    "weekday_sin",
    "weekday_cos",
    "month_sin",
    "month_cos",
]
FEATURES = ["City", *NUMERIC_FEATURES]


def download_dataset():
    request = Request(
        DATASET_URL,
        headers={"User-Agent": "AeroShield air quality forecasting app"},
    )
    with urlopen(request, timeout=120) as response:
        archive_data = response.read()

    with ZipFile(BytesIO(archive_data)) as archive:
        csv_name = next(
            name for name in archive.namelist()
            if Path(name).name == "city_hour.csv"
        )
        with archive.open(csv_name) as source, DATA_PATH.open("wb") as target:
            target.write(source.read())


def main():
    if not DATA_PATH.exists():
        print("Downloading the public India hourly air-quality dataset...")
        download_dataset()

    df = pd.read_csv(DATA_PATH, usecols=["City", "Datetime", TARGET])
    df["Datetime"] = pd.to_datetime(df["Datetime"], errors="coerce")
    df[TARGET] = pd.to_numeric(df[TARGET], errors="coerce")

    required = {"City", "Datetime", TARGET}
    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Dataset is missing expected columns: {sorted(missing)}"
        )

    df = df.dropna(subset=["City", "Datetime"])
    df = df.drop_duplicates(subset=["City", "Datetime"])
    df = df.sort_values(["City", "Datetime"]).reset_index(drop=True)
    df.loc[~df[TARGET].between(0, 500), TARGET] = np.nan

    grouped = df.groupby("City", sort=False)
    df["next_datetime"] = grouped["Datetime"].shift(-1)
    df["Target_next_hour"] = grouped[TARGET].shift(-1)

    for lag in (1, 24):
        lag_value = df.groupby("City", sort=False)[TARGET].shift(lag)
        lag_datetime = df.groupby("City", sort=False)["Datetime"].shift(lag)
        expected_datetime = df["Datetime"] - pd.Timedelta(hours=lag)
        df[f"AQI_lag_{lag}"] = lag_value.where(
            lag_datetime.eq(expected_datetime)
        )

    timestamps = df["Datetime"]
    hour_angle = 2 * np.pi * timestamps.dt.hour / 24
    weekday_angle = 2 * np.pi * timestamps.dt.dayofweek / 7
    month_angle = 2 * np.pi * (timestamps.dt.month - 1) / 12
    df["hour_sin"] = np.sin(hour_angle)
    df["hour_cos"] = np.cos(hour_angle)
    df["weekday_sin"] = np.sin(weekday_angle)
    df["weekday_cos"] = np.cos(weekday_angle)
    df["month_sin"] = np.sin(month_angle)
    df["month_cos"] = np.cos(month_angle)

    consecutive_hour = (
        df["next_datetime"] - df["Datetime"]
    ).eq(pd.Timedelta(hours=1))
    df = df.loc[
        consecutive_hour & df["Target_next_hour"].notna()
    ].reset_index(drop=True)

    if len(df) < 100:
        raise ValueError("Too few consecutive hourly AQI records remain.")

    X = df[FEATURES]
    y = df["Target_next_hour"]
    split_time = df["Datetime"].quantile(0.8)
    train_mask = df["Datetime"] < split_time
    test_mask = ~train_mask
    X_train, X_test = X.loc[train_mask], X.loc[test_mask]
    y_train, y_test = y.loc[train_mask], y.loc[test_mask]

    numeric_pipeline = make_pipeline(SimpleImputer(strategy="median"))
    city_pipeline = make_pipeline(
        SimpleImputer(strategy="most_frequent"),
        OneHotEncoder(handle_unknown="ignore", sparse_output=False),
    )
    preprocessing = ColumnTransformer(
        [
            ("numeric", numeric_pipeline, NUMERIC_FEATURES),
            ("city", city_pipeline, ["City"]),
        ]
    )
    model = Pipeline(
        [
            ("preprocessing", preprocessing),
            (
                "regressor",
                HistGradientBoostingRegressor(
                    max_iter=120,
                    max_leaf_nodes=31,
                    l2_regularization=1.0,
                    random_state=42,
                ),
            ),
        ]
    )

    model.fit(X_train, y_train)
    predictions = model.predict(X_test)

    mae = mean_absolute_error(y_test, predictions)
    rmse = float(np.sqrt(mean_squared_error(y_test, predictions)))

    baseline_history = df["AQI"].groupby(df["City"], sort=False).ffill()
    baseline_predictions = baseline_history.loc[test_mask]
    city_baselines = y_train.groupby(X_train["City"]).median()
    baseline_predictions = baseline_predictions.fillna(
        df.loc[test_mask, "City"].map(city_baselines)
    ).fillna(y_train.median())
    baseline_mae = mean_absolute_error(y_test, baseline_predictions)

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_PATH)

    cities = sorted(df["City"].unique().tolist())
    metrics = {
        "model": "HistGradientBoostingRegressor",
        "target": "Next-hour AQI",
        "unit": "AQI",
        "training_rows": int(len(X_train)),
        "testing_rows": int(len(X_test)),
        "mae": float(mae),
        "rmse": float(rmse),
        "persistence_baseline_mae": float(baseline_mae),
        "features": FEATURES,
        "cities": cities,
        "data_start": df["Datetime"].min().isoformat(),
        "data_end": df["Datetime"].max().isoformat(),
        "data_source": DATASET_URL,
    }

    METRICS_PATH.write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\nTraining complete.")
    print(f"Model saved to: {MODEL_PATH}")
    print(f"Cities: {len(cities)}")
    print(f"Test MAE: {mae:.2f} AQI")
    print(f"Test RMSE: {rmse:.2f} AQI")
    print(f"Baseline MAE: {baseline_mae:.2f} AQI")
    print(f"Metrics saved to: {METRICS_PATH}")

    if mae < baseline_mae:
        print("The model beat the simple persistence baseline on MAE.")
    else:
        print(
            "The model did not beat the simple persistence baseline "
            "on MAE. Consider improving the features or model."
        )


if __name__ == "__main__":
    main()