"""Weather lookup using Open-Meteo's free APIs."""

from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def _get_json(url: str) -> dict:
    """Retrieve JSON from an API."""
    request = Request(
        url,
        headers={"User-Agent": "JARVIS-Assistant/1.0"}
    )

    try:
        with urlopen(request, timeout=12) as response:
            return json.loads(response.read().decode("utf-8"))

    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(
            f"Weather service connection failed: {exc}"
        ) from exc

    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "The weather service returned invalid data."
        ) from exc


def _weather_description(code: int) -> str:
    """Convert a WMO weather code into readable text."""

    descriptions = {
        0: "clear skies",
        1: "mainly clear skies",
        2: "partly cloudy skies",
        3: "overcast skies",
        45: "fog",
        48: "freezing fog",
        51: "light drizzle",
        53: "moderate drizzle",
        55: "dense drizzle",
        56: "light freezing drizzle",
        57: "dense freezing drizzle",
        61: "light rain",
        63: "moderate rain",
        65: "heavy rain",
        66: "light freezing rain",
        67: "heavy freezing rain",
        71: "light snow",
        73: "moderate snow",
        75: "heavy snow",
        77: "snow grains",
        80: "light rain showers",
        81: "moderate rain showers",
        82: "violent rain showers",
        85: "light snow showers",
        86: "heavy snow showers",
        95: "a thunderstorm",
        96: "a thunderstorm with light hail",
        99: "a thunderstorm with heavy hail"
    }

    return descriptions.get(code, "unknown conditions")


def get_weather(location: str, day: str = "today") -> str:
    """
    Retrieve a weather forecast.

    Parameters:
        location: The location to search for.
        day: Either 'today' or 'tomorrow'.

    Returns:
        A human-readable weather report.
    """

    location = " ".join(location.strip().split())

    if not location:
        return "Which location should I check, sir?"

    day = day.lower().strip()

    if day not in {"today", "tomorrow"}:
        day = "today"

    # Find the location.
    geo_url = (
        "https://geocoding-api.open-meteo.com/v1/search?"
        + urlencode({
            "name": location,
            "count": 1,
            "language": "en",
            "format": "json"
        })
    )

    geo = _get_json(geo_url)

    results = geo.get("results") or []

    if not results:
        return f"I couldn't find a location called {location}, sir."

    place = results[0]

    latitude = place["latitude"]
    longitude = place["longitude"]

    place_name = place.get("name", location)
    region = place.get("admin1")
    country = place.get("country")

    display_location = ", ".join(
        part for part in (place_name, region, country) if part
    )

    # Retrieve the forecast.
    forecast_url = (
        "https://api.open-meteo.com/v1/forecast?"
        + urlencode({
            "latitude": latitude,
            "longitude": longitude,
            "daily": (
                "weather_code,"
                "temperature_2m_max,"
                "temperature_2m_min,"
                "precipitation_probability_max"
            ),
            "forecast_days": 2 if day == "tomorrow" else 1,
            "temperature_unit": "celsius",
            "timezone": "auto"
        })
    )

    forecast = _get_json(forecast_url)

    daily = forecast.get("daily") or {}

    dates = daily.get("time") or []

    index = 1 if day == "tomorrow" else 0

    if len(dates) <= index:
        return (
            f"I couldn't retrieve the {day} forecast "
            f"for {display_location}, sir."
        )

    code = int(daily["weather_code"][index])

    high = daily["temperature_2m_max"][index]
    low = daily["temperature_2m_min"][index]

    rain_chance = daily.get(
        "precipitation_probability_max",
        [None] * len(dates)
    )[index]

    response = (
        f"{display_location}, {day}: "
        f"{_weather_description(code)}. "
        f"High of {round(high)} degrees Celsius "
        f"and a low of {round(low)} degrees."
    )

    if rain_chance is not None:
        response += (
            f" The maximum chance of precipitation "
            f"is {round(rain_chance)} percent."
        )

    return response
