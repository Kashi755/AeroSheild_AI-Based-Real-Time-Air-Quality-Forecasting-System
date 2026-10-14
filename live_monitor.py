
import os
from datetime import datetime, timezone

import pandas as pd
import requests
import streamlit as st

st.set_page_config(
    page_title="AeroShield | Live Air Quality",
    page_icon="🌫️",
    layout="wide",
)

OPENAQ_BASE = "https://api.openaq.org/v3"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"


def get_api_key():
    """Read the key from Streamlit secrets or an environment variable."""
    key = os.getenv("OPENAQ_API_KEY", "")

    try:
        key = st.secrets.get("OPENAQ_API_KEY", key)
    except Exception:
        pass

    return key


def api_get(url, api_key, params=None):
    response = requests.get(
        url,
        headers={"X-API-Key": api_key},
        params=params,
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


@st.cache_data(ttl=600, show_spinner=False)
def find_cities(city_name):
    response = requests.get(
        GEOCODING_URL,
        params={
            "name": city_name,
            "count": 5,
            "language": "en",
            "format": "json",
        },
        timeout=15,
    )
    response.raise_for_status()
    return response.json().get("results", [])


@st.cache_data(ttl=300, show_spinner=False)
def find_stations(latitude, longitude, api_key):
    data = api_get(
        f"{OPENAQ_BASE}/locations",
        api_key,
        params={
            "coordinates": f"{latitude},{longitude}",
            "radius": 25000,
            "limit": 100,
            "page": 1,
        },
    )
    return data.get("results", [])


@st.cache_data(ttl=120, show_spinner=False)
def get_latest_measurements(location_id, api_key):
    data = api_get(
        f"{OPENAQ_BASE}/locations/{location_id}/latest",
        api_key,
        params={"limit": 100, "page": 1},
    )
    return data.get("results", [])


st.title("🌫️ AeroShield")
st.subheader("Live Air Quality Monitoring")
st.caption(
    "Search for a city, select a monitoring station, "
    "and inspect its latest available pollutant measurements."
)

api_key = get_api_key()

if not api_key:
    st.error(
        "OpenAQ API key not found. Add OPENAQ_API_KEY to "
        ".streamlit/secrets.toml and restart the app."
    )
    st.stop()

city_name = st.text_input(
    "Enter a city",
    value="Sultanpur, Uttar Pradesh, India",
    placeholder="e.g. Lucknow, Uttar Pradesh, India",
)

if st.button("Search for monitoring stations", type="primary"):
    if len(city_name.strip()) < 2:
        st.warning("Enter a city name with at least two characters.")
        st.stop()

    try:
        with st.spinner("Finding the city..."):
            cities = find_cities(city_name.strip())

        if not cities:
            st.warning("No matching city was found. Try another spelling.")
            st.stop()

        st.session_state["aero_cities"] = cities
        st.session_state["aero_city_query"] = city_name.strip()
        st.session_state.pop("aero_stations", None)
        st.session_state.pop("aero_station_city", None)

    except requests.RequestException as exc:
        st.error(f"City lookup failed: {exc}")
        st.stop()

cities = st.session_state.get("aero_cities", [])

if cities:
    city_labels = [
        (
            f"{c['name']}, {c.get('admin1', '')}, "
            f"{c.get('country', '')} "
            f"({c['latitude']:.4f}, {c['longitude']:.4f})"
        ).replace(", ,", ",")
        for c in cities
    ]

    selected_index = st.selectbox(
        "Confirm the matching city",
        options=range(len(cities)),
        format_func=lambda i: city_labels[i],
    )
    selected_city = cities[selected_index]

    st.write(
        f"Selected: **{selected_city['name']}**, "
        f"{selected_city.get('country', 'Unknown country')}"
    )

    if st.button("Find nearby stations"):
        try:
            with st.spinner("Searching OpenAQ for stations..."):
                stations = find_stations(
                    selected_city["latitude"],
                    selected_city["longitude"],
                    api_key,
                )

            st.session_state["aero_stations"] = stations
            st.session_state["aero_station_city"] = (
                selected_city["name"],
                selected_city["latitude"],
                selected_city["longitude"],
            )

        except requests.HTTPError as exc:
            st.error(
                f"OpenAQ rejected the request: {exc}. "
                "Check your API key and API access."
            )
            st.stop()
        except requests.RequestException as exc:
            st.error(f"Could not reach OpenAQ: {exc}")
            st.stop()

stations = st.session_state.get("aero_stations", [])

if stations:
    st.success(f"OpenAQ returned {len(stations)} nearby station(s).")

    station_labels = [
        (
            f"{s.get('name') or 'Unnamed station'} — "
            f"{s.get('locality') or 'Locality unavailable'} "
            f"(ID: {s['id']}; "
            f"{len(s.get('sensors') or [])} sensor(s))"
        )
        for s in stations
    ]

    selected_station_index = st.selectbox(
        "Choose a monitoring station",
        options=range(len(stations)),
        format_func=lambda i: station_labels[i],
    )
    station = stations[selected_station_index]

    sensors = station.get("sensors") or []
    sensor_info = {}

    for sensor in sensors:
        parameter = sensor.get("parameter") or {}
        sensor_info[sensor.get("id")] = {
            "parameter": parameter.get("displayName")
            or parameter.get("name")
            or sensor.get("name")
            or "Unknown pollutant",
            "units": parameter.get("units") or "",
        }

    st.write(f"**Station:** {station.get('name') or 'Unnamed station'}")
    st.write(f"**Station ID:** {station['id']}")
    st.write(
        f"**Coordinates:** "
        f"{(station.get('coordinates') or {}).get('latitude')}, "
        f"{(station.get('coordinates') or {}).get('longitude')}"
    )

    if st.button("Fetch latest measurements", type="primary"):
        try:
            with st.spinner("Fetching the latest available measurements..."):
                latest = get_latest_measurements(
                    station["id"],
                    api_key,
                )

            st.session_state["aero_latest"] = latest
            st.session_state["aero_latest_station"] = station["id"]
            st.session_state["aero_latest_sensor_info"] = sensor_info

        except requests.HTTPError as exc:
            st.error(
                f"OpenAQ returned an HTTP error: {exc}. "
                "Check API access and try again."
            )
        except requests.RequestException as exc:
            st.error(f"Measurement request failed: {exc}")

latest = st.session_state.get("aero_latest", [])

if latest and st.session_state.get("aero_latest_station") == station["id"]:
    info_by_sensor = st.session_state.get(
        "aero_latest_sensor_info", {}
    )

    rows = []
    for item in latest:
        sensor_id = item.get("sensorsId")
        info = info_by_sensor.get(sensor_id, {})

        dt = item.get("datetime") or {}
        measured_at = dt.get("local") or dt.get("utc") or "Unknown"

        rows.append({
            "Pollutant": info.get("parameter", f"Sensor {sensor_id}"),
            "Value": item.get("value"),
            "Unit": info.get("units", ""),
            "Measurement time": measured_at,
        })

    if rows:
        df = pd.DataFrame(rows)
        st.subheader("Latest available sensor readings")
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.caption(
            "These are sensor measurements, not automatically an official AQI. "
            "Check each measurement timestamp before interpreting it as current."
        )

        timestamp_values = [
            row["Measurement time"]
            for row in rows
            if row["Measurement time"] != "Unknown"
        ]

        if timestamp_values:
            st.info(
                "Measurement timestamps are shown in the table. "
                "Readings may be delayed or older than expected."
            )
    else:
        st.warning(
            "The station was found, but no latest measurements were returned."
        )

elif stations:
    st.info("Choose a station and click 'Fetch latest measurements'.")

elif "aero_stations" in st.session_state:
    st.warning(
        "No nearby stations were returned for this city. "
        "Try another nearby city or location."
    )

st.divider()
st.caption(
    "Data source: OpenAQ API v3. City geocoding: Open-Meteo. "
    "Station coverage and update frequency vary by location."
)
