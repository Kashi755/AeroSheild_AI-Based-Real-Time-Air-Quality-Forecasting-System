import os

import pandas as pd
import requests
import streamlit as st


OPENAQ_BASE = "https://api.openaq.org/v3"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"


# --------------------------------------------------
# API CONFIGURATION
# --------------------------------------------------

def get_api_key():
    """Read the OpenAQ key from Streamlit secrets or environment."""

    key = os.getenv("OPENAQ_API_KEY", "")

    try:
        key = st.secrets.get("OPENAQ_API_KEY", key)
    except Exception:
        pass

    return key


def api_get(url, api_key, params=None):
    """Send an authenticated request to OpenAQ."""

    response = requests.get(
        url,
        headers={"X-API-Key": api_key},
        params=params,
        timeout=20,
    )

    response.raise_for_status()
    return response.json()


# --------------------------------------------------
# CITY SEARCH
# --------------------------------------------------

@st.cache_data(ttl=600, show_spinner=False)
def find_cities(city_name):
    """Find matching cities using Open-Meteo geocoding."""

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


# --------------------------------------------------
# MONITORING STATION SEARCH
# --------------------------------------------------

@st.cache_data(ttl=300, show_spinner=False)
def find_stations(latitude, longitude, api_key):
    """Find OpenAQ stations within 25 km of a city."""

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


# --------------------------------------------------
# LATEST SENSOR MEASUREMENTS
# --------------------------------------------------

@st.cache_data(ttl=120, show_spinner=False)
def get_latest_measurements(location_id, api_key):
    """Fetch the latest available measurements for a station."""

    data = api_get(
        f"{OPENAQ_BASE}/locations/{location_id}/latest",
        api_key,
        params={
            "limit": 100,
            "page": 1,
        },
    )

    return data.get("results", [])


# --------------------------------------------------
# LIVE MONITORING INTERFACE
# --------------------------------------------------

def show_live_monitor():

    st.header("🌍 Live Air Quality Monitoring")

    st.write(
        "Search for a city, select an available monitoring station, "
        "and inspect its latest available pollutant measurements."
    )

    api_key = get_api_key()

    if not api_key:
        st.error(
            "OpenAQ API key not found. Add OPENAQ_API_KEY to "
            ".streamlit/secrets.toml or set it as an environment "
            "variable, then restart the application."
        )
        return

    # ----------------------------------------------
    # STEP 1: ENTER A CITY
    # ----------------------------------------------

    city_name = st.text_input(
        "Enter a city",
        value="Sultanpur, Uttar Pradesh, India",
        placeholder="e.g. Lucknow, Uttar Pradesh, India",
        key="aero_city_input",
    )

    if st.button(
        "Search for city",
        type="primary",
        key="aero_search_city",
    ):

        if len(city_name.strip()) < 2:
            st.warning("Enter a city name with at least two characters.")
            return

        try:
            with st.spinner("Searching for the city..."):
                cities = find_cities(city_name.strip())

            st.session_state["aero_cities"] = cities
            st.session_state["aero_city_query"] = city_name.strip()

            # Clear previous station and measurement results.
            for key in [
                "aero_stations",
                "aero_station_city",
                "aero_latest",
                "aero_latest_station",
                "aero_latest_sensor_info",
                "aero_selected_station_id",
            ]:
                st.session_state.pop(key, None)

            if not cities:
                st.warning(
                    "No matching city was found. Try another spelling."
                )
                return

        except requests.RequestException as exc:
            st.error(f"City lookup failed: {exc}")
            return

    cities = st.session_state.get("aero_cities", [])

    if not cities:
        st.info("Enter a city and click Search for city to begin.")
        return

    # ----------------------------------------------
    # STEP 2: SELECT THE CORRECT CITY
    # ----------------------------------------------

    city_labels = [
        (
            f"{city['name']}, "
            f"{city.get('admin1') or ''}, "
            f"{city.get('country') or ''} "
            f"({city['latitude']:.4f}, "
            f"{city['longitude']:.4f})"
        )
        for city in cities
    ]

    selected_city_index = st.selectbox(
        "Select the matching city",
        options=range(len(cities)),
        format_func=lambda index: city_labels[index],
        key="aero_selected_city_index",
    )

    selected_city = cities[selected_city_index]

    st.write(
        f"**Selected city:** {selected_city['name']}, "
        f"{selected_city.get('country', 'Unknown country')}"
    )

    # ----------------------------------------------
    # STEP 3: FIND NEARBY STATIONS
    # ----------------------------------------------

    if st.button(
        "Find nearby monitoring stations",
        key="aero_find_stations",
    ):

        try:
            with st.spinner("Searching for nearby stations..."):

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

            # Remove readings from the previous station search.
            for key in [
                "aero_latest",
                "aero_latest_station",
                "aero_latest_sensor_info",
                "aero_selected_station_id",
            ]:
                st.session_state.pop(key, None)

            if not stations:
                st.warning(
                    "No OpenAQ stations were returned for this search. "
                    "Try another nearby city."
                )
                return

        except requests.HTTPError as exc:
            st.error(
                f"OpenAQ returned an HTTP error: {exc}. "
                "Check your API key and API access."
            )
            return

        except requests.RequestException as exc:
            st.error(f"Could not reach OpenAQ: {exc}")
            return

    stations = st.session_state.get("aero_stations", [])

    if not stations:
        return

    st.success(
        f"Found {len(stations)} station(s) in the OpenAQ response."
    )

    # ----------------------------------------------
    # STEP 4: SELECT A MONITORING STATION
    # ----------------------------------------------

    station_labels = [
        (
            f"{station.get('name') or 'Unnamed station'} — "
            f"{station.get('locality') or 'Locality unavailable'} "
            f"(ID: {station['id']}; "
            f"{len(station.get('sensors') or [])} sensor(s))"
        )
        for station in stations
    ]

    selected_station_index = st.selectbox(
        "Choose a monitoring station",
        options=range(len(stations)),
        format_func=lambda index: station_labels[index],
        key="aero_selected_station_index",
    )

    station = stations[selected_station_index]
    station_id = station["id"]

    previous_station_id = st.session_state.get(
        "aero_selected_station_id"
    )

    if previous_station_id != station_id:
        st.session_state["aero_selected_station_id"] = station_id

    # Get sensor metadata for matching measurement IDs.
    sensor_info = {}

    for sensor in station.get("sensors") or []:

        parameter = sensor.get("parameter") or {}
        sensor_id = sensor.get("id")

        sensor_info[sensor_id] = {
            "parameter": (
                parameter.get("displayName")
                or parameter.get("name")
                or sensor.get("name")
                or f"Sensor {sensor_id}"
            ),
            "units": parameter.get("units") or "",
        }

    st.subheader("Station information")

    col1, col2 = st.columns(2)

    with col1:
        st.write(
            f"**Station:** {station.get('name') or 'Unnamed station'}"
        )
        st.write(f"**Station ID:** {station_id}")

    with col2:
        coordinates = station.get("coordinates") or {}

        st.write(
            f"**Latitude:** {coordinates.get('latitude', 'Unavailable')}"
        )
        st.write(
            f"**Longitude:** {coordinates.get('longitude', 'Unavailable')}"
        )

    # ----------------------------------------------
    # STEP 5: FETCH MEASUREMENTS
    # ----------------------------------------------

    if st.button(
        "Fetch latest measurements",
        type="primary",
        key="aero_fetch_measurements",
    ):

        try:
            with st.spinner("Fetching available measurements..."):

                latest = get_latest_measurements(
                    station_id,
                    api_key,
                )

            st.session_state["aero_latest"] = latest
            st.session_state["aero_latest_station"] = station_id
            st.session_state["aero_latest_sensor_info"] = sensor_info

        except requests.HTTPError as exc:
            st.error(f"OpenAQ returned an HTTP error: {exc}")

        except requests.RequestException as exc:
            st.error(f"Measurement request failed: {exc}")

    # ----------------------------------------------
    # STEP 6: DISPLAY READINGS
    # ----------------------------------------------

    latest = st.session_state.get("aero_latest", [])

    latest_station_id = st.session_state.get(
        "aero_latest_station"
    )

    if latest_station_id == station_id:

        info_by_sensor = st.session_state.get(
            "aero_latest_sensor_info", {}
        )

        rows = []

        for item in latest:

            sensor_id = item.get("sensorsId")
            info = info_by_sensor.get(sensor_id, {})

            dt = item.get("datetime") or {}

            measured_at = (
                dt.get("local")
                or dt.get("utc")
                or "Unknown"
            )

            rows.append(
                {
                    "Pollutant": info.get(
                        "parameter",
                        f"Sensor {sensor_id}",
                    ),
                    "Value": item.get("value"),
                    "Unit": info.get("units", ""),
                    "Measurement time": measured_at,
                }
            )

        if rows:

            st.subheader("Latest available sensor readings")

            df = pd.DataFrame(rows)

            st.dataframe(
                df,
                use_container_width=True,
                hide_index=True,
            )

            st.caption(
                "These are pollutant sensor measurements, not "
                "automatically an official AQI. Check timestamps "
                "before interpreting readings as current."
            )

            known_times = [
                row["Measurement time"]
                for row in rows
                if row["Measurement time"] != "Unknown"
            ]

            if known_times:
                st.info(
                    "Measurement timestamps are shown in the table. "
                    "Readings may be delayed or older than expected."
                )

        else:
            st.warning(
                "The station was found, but no latest measurements "
                "were returned."
            )

    else:
        st.info(
            "Click Fetch latest measurements to retrieve data "
            "for the selected station."
        )

    # ----------------------------------------------
    # DATA SOURCE
    # ----------------------------------------------

    st.divider()

    st.caption(
        "Data source: OpenAQ API v3. "
        "City geocoding: Open-Meteo. "
        "Station coverage and update frequency vary by location."
    )