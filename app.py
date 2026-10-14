import streamlit as st

from live_monitor_component import show_live_monitor
from ml_forecast_component import show_ml_forecast


st.set_page_config(
    page_title="AeroShield | Air Quality Intelligence",
    page_icon="🌫️",
    layout="wide",
)

st.title("🌫️ AeroShield")
st.caption("Air Quality Monitoring and Machine Learning Forecasting")

page = st.sidebar.radio(
    "Navigation",
    [
        "Home",
        "Live Air Quality Monitoring",
        "ML Air Quality Forecast",
    ],
)

if page == "Home":
    st.header("Welcome to AeroShield")

    st.write(
        """
        AeroShield combines environmental monitoring with
        machine learning to explore air quality.

        **Available features**
        - Live pollutant measurements from OpenAQ stations.
                - Experimental next-hour AQI estimates for supported Indian cities.
                - Chronological model evaluation against a persistence baseline.
        """
    )

    st.info(
        "Live monitoring and historical-data forecasting are separate "
        "features. The ML model does not automatically use OpenAQ data."
    )

elif page == "Live Air Quality Monitoring":
    show_live_monitor()

elif page == "ML Air Quality Forecast":
    show_ml_forecast()