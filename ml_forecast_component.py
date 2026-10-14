from pathlib import Path
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd
import streamlit as st


BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "india_aqi_forecast_model.joblib"
METRICS_PATH = BASE_DIR / "models" / "india_aqi_forecast_metrics.json"

FEATURES = [
    "City",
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


@st.cache_resource
def load_forecast_model():
    return joblib.load(MODEL_PATH)


def show_ml_forecast():
    st.header("Next-hour India AQI forecast")
    st.caption("Choose a supported city and enter its recent AQI readings.")

    if not MODEL_PATH.exists() or not METRICS_PATH.exists():
        st.error("India AQI model not found. Run `python train_model.py` first.")
        return

    try:
        model = load_forecast_model()
        metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        st.error(f"Could not load the India AQI model: {exc}")
        return

    cities = metrics.get("cities", [])
    if not cities:
        st.error("The trained model does not contain a supported city list.")
        return

    st.warning(
        "This is a manual-input estimate trained on historical data from "
        "2015–2020. It is not live or an official CPCB AQI forecast."
    )

    india_now = datetime.now(ZoneInfo("Asia/Kolkata"))
    with st.form("india_aqi_forecast_form"):
        city = st.selectbox("City", cities)
        reading_date = st.date_input("Reading date", value=india_now.date())
        reading_time = st.time_input(
            "Reading time (India Standard Time)",
            value=india_now.time().replace(minute=0, second=0, microsecond=0),
        )
        current_aqi = st.number_input(
            "Current AQI",
            min_value=0.0,
            max_value=500.0,
            value=100.0,
            step=1.0,
        )
        lag_1 = st.number_input(
            "AQI one hour earlier",
            min_value=0.0,
            max_value=500.0,
            value=100.0,
            step=1.0,
        )
        lag_24 = st.number_input(
            "AQI 24 hours earlier",
            min_value=0.0,
            max_value=500.0,
            value=100.0,
            step=1.0,
        )
        submitted = st.form_submit_button(
            "Forecast next-hour AQI",
            type="primary",
        )

    if submitted:
        reading_at = datetime.combine(
            reading_date,
            reading_time,
            tzinfo=ZoneInfo("Asia/Kolkata"),
        )
        hour_angle = 2 * np.pi * reading_at.hour / 24
        weekday_angle = 2 * np.pi * reading_at.weekday() / 7
        month_angle = 2 * np.pi * (reading_at.month - 1) / 12
        input_data = pd.DataFrame(
            [[
                city,
                current_aqi,
                lag_1,
                lag_24,
                np.sin(hour_angle),
                np.cos(hour_angle),
                np.sin(weekday_angle),
                np.cos(weekday_angle),
                np.sin(month_angle),
                np.cos(month_angle),
            ]],
            columns=FEATURES,
        )

        try:
            prediction = float(model.predict(input_data)[0])
            prediction = float(np.clip(prediction, 0, 500))
            baseline_mae = metrics["persistence_baseline_mae"]

            st.subheader("Forecast result")
            result_col, baseline_col = st.columns(2)
            result_col.metric("ML estimate", f"{prediction:.0f} AQI")
            baseline_col.metric("Persistence reference", f"{current_aqi:.0f} AQI")

            if metrics["mae"] >= baseline_mae:
                st.warning(
                    "On the historical test period, the ML model did not "
                    "beat simply carrying forward the current AQI. Treat "
                    "the ML estimate as experimental."
                )
        except Exception as exc:
            st.error(f"Forecast failed: {exc}")

    st.divider()
    st.subheader("Model evaluation")
    metric_cols = st.columns(3)
    metric_cols[0].metric("Test MAE", f"{metrics['mae']:.2f} AQI")
    metric_cols[1].metric("Test RMSE", f"{metrics['rmse']:.2f} AQI")
    metric_cols[2].metric(
        "Persistence MAE",
        f"{metrics['persistence_baseline_mae']:.2f} AQI",
    )
    st.caption(
        f"Training data: {metrics['data_start'][:10]} to "
        f"{metrics['data_end'][:10]}; {len(cities)} cities. "
        "The test split is chronological."
    )