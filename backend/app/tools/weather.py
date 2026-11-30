import logging
import httpx
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

from .registry import registry, ParameterSchema, ToolExecutionResult
from .weather_geo import resolve_place_geocoding, ResolvedLocation, TAMIL_NADU_GAZETTEER
from .. import db

logger = logging.getLogger("vivasayi.tools.weather")


def _wmo_weather_code_desc(code: int) -> Dict[str, str]:
    """Map WMO weather code to Tamil and English descriptions and icons."""
    if code == 0:
        return {"desc_en": "Clear sky", "desc_ta": "தெளிவான வானம்", "icon": "☀️"}
    elif code in [1, 2]:
        return {"desc_en": "Partly cloudy", "desc_ta": "பகுதி மேகமூட்டம்", "icon": "⛅"}
    elif code == 3:
        return {"desc_en": "Overcast", "desc_ta": "முழு மேகமூட்டம்", "icon": "☁️"}
    elif code in [45, 48]:
        return {"desc_en": "Foggy", "desc_ta": "பனிமூட்டம்", "icon": "🌫️"}
    elif code in [51, 53, 55]:
        return {"desc_en": "Light drizzle", "desc_ta": "தூறல் மழை", "icon": "🌦️"}
    elif code in [61, 63]:
        return {"desc_en": "Moderate rain", "desc_ta": "மிதமான மழை", "icon": "🌧️"}
    elif code == 65:
        return {"desc_en": "Heavy rain", "desc_ta": "கனமழை", "icon": "⛈️"}
    elif code in [80, 81, 82]:
        return {"desc_en": "Rain showers", "desc_ta": "கனமழை பொழிவு", "icon": "🌧️"}
    elif code in [95, 96, 99]:
        return {"desc_en": "Thunderstorm", "desc_ta": "இடி மின்னலுடன் கூடிய மழை", "icon": "⛈️"}
    return {"desc_en": "Normal weather", "desc_ta": "வழக்கமான வானிலை", "icon": "🌤️"}


def _generate_farming_implications(
    current_temp: float,
    current_wind: float,
    rain_prob_today: int,
    precip_sum_today: float,
    daily_forecast: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Generate source-grounded agronomic implications based on exact meteorological values:
    1. Spraying advice (foliar fertilizer & pesticide wash-off / drift risks)
    2. Irrigation advice (waterlogging vs heat stress evapotranspiration)
    3. Harvesting and sun-drying window
    4. Fertilization broadcast advice
    """
    # 1. Spraying Advice
    if rain_prob_today >= 40 or precip_sum_today >= 2.0:
        spray_status = "unsafe"
        spray_ta = f"மழைக்கு அதிக வாய்ப்புள்ளது ({rain_prob_today}%). உரம் மற்றும் பூச்சிக்கொல்லி மருந்து தெளிக்க வேண்டாம்; மருந்து நீரில் அடித்து செல்லப்பட்டு விரயமாகும்."
        spray_en = f"High rain probability ({rain_prob_today}%). Do not spray pesticides or fertilizers; chemicals will wash off and be wasted."
    elif current_wind > 18.0:
        spray_status = "warning"
        spray_ta = f"காற்று வேகம் அதிகமாக உள்ளது ({int(current_wind)} km/h). மருந்து தெளித்தால் காற்றில் திசைமாறி விரயமாகும். மாலை வரை ஒத்திவைக்கவும்."
        spray_en = f"Wind speed is high ({int(current_wind)} km/h). High drift risk. Postpone foliar spraying until evening."
    else:
        spray_status = "safe"
        spray_ta = f"வானிலை சீராகவும் காற்று குறைவாகவும் உள்ளது ({int(current_wind)} km/h). பூச்சிக்கொல்லி மற்றும் இலைவழி உரம் தெளிக்க உகந்த நாள்."
        spray_en = f"Favorable calm weather ({int(current_wind)} km/h wind). Ideal conditions for spraying pesticides and foliar feeding."

    # 2. Irrigation Advice
    if precip_sum_today >= 15.0 or rain_prob_today >= 70:
        irrig_status = "suspend"
        irrig_ta = "கனமழை வாய்ப்புள்ளதால் பாசனத்தை உடனடியாக நிறுத்தவும். வயலில் மழைநீர் தேங்காமல் வடிகால் அமைப்புகளை சரிபார்க்கவும்."
        irrig_en = "Heavy rain expected. Suspend irrigation immediately and clear drainage channels to prevent root suffocation."
    elif current_temp >= 36.0:
        irrig_status = "heat_stress"
        irrig_ta = f"வெப்பநிலை {int(current_temp)}°C ஆக உள்ளதால் பயிர் வாட வாய்ப்புண்டு. ஆவியாதலை குறைக்க மாலை 5 மணிக்கு மேல் அல்லது அதிகாலை நீர் பாய்ச்சவும்."
        irrig_en = f"High daytime temperature ({int(current_temp)}°C). Irrigate after 5 PM or early morning to reduce evapotranspiration stress."
    else:
        irrig_status = "normal"
        irrig_ta = "வழக்கமான பயிர் நீர் தேவையின்படி சீரான பாசனம் மேற்கொள்ளலாம்."
        irrig_en = "Normal crop water schedule can be maintained."

    # 3. Harvesting & Post-Harvest Sun-Drying Advice
    next_3_days_rain = [d.get("rain_prob", 0) for d in daily_forecast[:3]]
    max_3_day_rain = max(next_3_days_rain) if next_3_days_rain else rain_prob_today
    if max_3_day_rain < 25:
        harvest_status = "optimal"
        harvest_ta = "அடுத்த 3 நாட்களுக்கு மழை வாய்ப்பு குறைவு. நெல், தானியங்கள் அறுவடை செய்யவும், களத்தில் காயவைக்கவும் சிறந்த நேரம்."
        harvest_en = "Dry conditions forecast for the next 3 days. Excellent window for crop harvesting, threshing, and sun-drying."
    else:
        harvest_status = "caution"
        harvest_ta = "அடுத்த சில நாட்களில் மழைக்கு வாய்ப்புள்ளதால், அறுவடை செய்த தானியங்களை தார்ப்பாய் கொண்டு மூடி பாதுகாப்பாக வைக்கவும்."
        harvest_en = "Rain expected in upcoming days. Cover harvested grains with tarpaulins and protect them from moisture damage."

    # Combined agronomic summary
    combined_advisory_ta = f"{spray_ta} {irrig_ta} {harvest_ta}"
    combined_advisory_en = f"{spray_en} {irrig_en} {harvest_en}"

    return {
        "spray": {"status": spray_status, "advice_ta": spray_ta, "advice_en": spray_en},
        "irrigation": {"status": irrig_status, "advice_ta": irrig_ta, "advice_en": irrig_en},
        "harvest": {"status": harvest_status, "advice_ta": harvest_ta, "advice_en": harvest_en},
        "combined_advisory_ta": combined_advisory_ta,
        "combined_advisory_en": combined_advisory_en,
    }


async def get_weather(
    location: str = "Thanjavur",
    district: Optional[str] = None,
    selected_district: Optional[str] = None,
    forecast_days: int = 7,
) -> Dict[str, Any]:
    """
    Fetch live real-time agricultural weather using public Open-Meteo API.
    Zero-config: Free public API with no API key required.
    Resolves spoken villages and districts via geocoding.
    Disambiguates ambiguous places (e.g. Attur in Salem vs Kanniyakumari).
    Caches timestamped results in SQLite and explicitly distinguishes live from stale cache.
    Explains farming implications (spraying, irrigation, harvesting).
    """
    query_loc = location or district or "Thanjavur"
    logger.info(f"Resolving weather for location: '{query_loc}', selected_district='{selected_district}'")

    # 1. Geocode location and detect ambiguity
    resolved = await resolve_place_geocoding(query_loc, selected_district=selected_district)

    # 2. Check for Ambiguity -> Prompt user to confirm district
    if resolved.is_ambiguous and not selected_district:
        logger.info(f"Location '{query_loc}' is ambiguous across multiple districts. Requesting spoken confirmation.")
        return ToolExecutionResult(
            tool_name="get_weather",
            category="weather",
            success=True,
            status="needs_confirmation",
            spoken_text_ta=resolved.disambiguation_prompt_ta,
            spoken_text_en=resolved.disambiguation_prompt_en,
            pending_action={
                "type": "location_disambiguation",
                "tool_name": "get_weather",
                "query": query_loc,
                "candidates": resolved.candidates,
            },
            ui_card={
                "type": "confirmation_request",
                "title": f"இருப்பிட உறுதிப்படுத்தல் ({resolved.query})",
                "badge": "LOCATION AMBIGUITY",
                "data": {
                    "ambiguous_location": resolved.query,
                    "candidates": resolved.candidates,
                    "prompt_ta": resolved.disambiguation_prompt_ta,
                    "prompt_en": resolved.disambiguation_prompt_en,
                },
            },
        )

    lat = resolved.latitude
    lon = resolved.longitude
    place_name_en = resolved.resolved_name
    place_name_ta = resolved.resolved_name_ta
    district_name = resolved.district or "Tamil Nadu"
    location_key = f"{place_name_en.lower()}_{district_name.lower()}".replace(" ", "_")

    # 3. Check SQLite Cache First
    cached_info = db.get_weather_cache(location_key, max_age_seconds=1800)

    # 4. Attempt Live Open-Meteo API Fetch
    days = max(1, min(forecast_days, 7))
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m,wind_direction_10m"
        f"&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,weather_code,wind_speed_10m_max"
        f"&timezone=Asia%2FKolkata"
        f"&forecast_days={days}"
    )

    live_success = False
    raw_api_data = None

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                raw_api_data = resp.json()
                live_success = True
                # Persist live response to SQLite cache with UTC timestamp
                db.save_weather_cache(
                    location_key=location_key,
                    resolved_name=place_name_en,
                    resolved_name_ta=place_name_ta,
                    district=district_name,
                    state=resolved.state,
                    latitude=lat,
                    longitude=lon,
                    data=raw_api_data,
                )
                logger.info(f"Successfully fetched and cached live Open-Meteo weather for {place_name_en} ({lat}, {lon})")
    except Exception as e:
        logger.warning(f"Live Open-Meteo API request failed ({repr(e)}). Falling back to cached or seasonal data.")

    # 5. Process Live Data or Cached Data
    is_stale = False
    is_live = False
    source_badge = "OPEN-METEO LIVE"
    stale_notice_ta = ""
    stale_notice_en = ""
    weather_data = None
    cached_timestamp = None

    if live_success and raw_api_data:
        is_live = True
        is_stale = False
        source_badge = "OPEN-METEO LIVE"
        weather_data = raw_api_data
        cached_timestamp = datetime.now(timezone.utc).isoformat()
    elif cached_info:
        # Use cached data and truthfully distinguish freshness!
        weather_data = cached_info["data"]
        cached_timestamp = cached_info["cached_at"]
        age_min = cached_info["age_minutes"]
        is_stale = cached_info["is_stale"]

        if is_stale:
            source_badge = f"CACHED (STALE {age_min}m AGO)"
            stale_notice_ta = f"இணைய இணைப்பு தாமதமானதால், {age_min} நிமிடங்களுக்கு முன் சேமிக்கப்பட்ட வானிலை அறிக்கை: "
            stale_notice_en = f"Due to network delay, presenting cached forecast from {age_min} minutes ago: "
            logger.info(f"Serving stale cached weather for {place_name_en} ({age_min} minutes old)")
        else:
            source_badge = f"CACHED ({age_min}m AGO)"
            stale_notice_ta = ""
            stale_notice_en = ""
            logger.info(f"Serving fresh cached weather for {place_name_en} ({age_min} minutes old)")
    else:
        # Resilient agro-climatic fallback when no cache and no network
        source_badge = "OFFLINE ESTIMATE"
        stale_notice_ta = "இணைய இணைப்பு இல்லாததால் தற்போதைய பருவநிலை மதிப்பீடு: "
        stale_notice_en = "Offline seasonal climatic estimate: "
        logger.warning(f"No cache found for {place_name_en}. Using agro-climatic offline estimation.")

    # 6. Parse Weather Metrics & Daily Forecast
    if weather_data:
        current = weather_data.get("current", {})
        daily = weather_data.get("daily", {})

        temp = float(current.get("temperature_2m", 31.0))
        humidity = int(current.get("relative_humidity_2m", 68))
        wind = float(current.get("wind_speed_10m", 11.0))
        wind_dir = int(current.get("wind_direction_10m", 180))
        w_code = int(current.get("weather_code", 0))
        w_desc = _wmo_weather_code_desc(w_code)

        time_list = daily.get("time", ["Today"])
        max_temps = daily.get("temperature_2m_max", [temp])
        min_temps = daily.get("temperature_2m_min", [temp - 6.0])
        rain_probs = daily.get("precipitation_probability_max", [15])
        precip_sums = daily.get("precipitation_sum", [0.0])
        wind_maxes = daily.get("wind_speed_10m_max", [wind])
        daily_codes = daily.get("weather_code", [w_code])

        rain_prob_today = int(rain_probs[0]) if rain_probs and rain_probs[0] is not None else 10
        precip_sum_today = float(precip_sums[0]) if precip_sums and precip_sums[0] is not None else 0.0

        daily_forecast = []
        for i in range(len(time_list)):
            code_i = daily_codes[i] if i < len(daily_codes) else 0
            desc_i = _wmo_weather_code_desc(code_i)
            daily_forecast.append({
                "date": time_list[i],
                "max_temp": round(float(max_temps[i]), 1) if i < len(max_temps) and max_temps[i] is not None else round(temp, 1),
                "min_temp": round(float(min_temps[i]), 1) if i < len(min_temps) and min_temps[i] is not None else round(temp - 6.0, 1),
                "rain_prob": int(rain_probs[i]) if i < len(rain_probs) and rain_probs[i] is not None else 10,
                "precip_sum": round(float(precip_sums[i]), 1) if i < len(precip_sums) and precip_sums[i] is not None else 0.0,
                "wind_max": round(float(wind_maxes[i]), 1) if i < len(wind_maxes) and wind_maxes[i] is not None else round(wind, 1),
                "weather_code": code_i,
                "weather_desc_ta": desc_i["desc_ta"],
                "weather_desc_en": desc_i["desc_en"],
                "icon": desc_i["icon"],
            })

        implications = _generate_farming_implications(
            current_temp=temp,
            current_wind=wind,
            rain_prob_today=rain_prob_today,
            precip_sum_today=precip_sum_today,
            daily_forecast=daily_forecast,
        )

    else:
        # Fallback values
        temp = 32.0
        humidity = 65
        wind = 10.0
        wind_dir = 180
        w_desc = _wmo_weather_code_desc(1)
        rain_prob_today = 20
        precip_sum_today = 0.0
        daily_forecast = [
            {"date": "Today", "max_temp": 33.0, "min_temp": 26.0, "rain_prob": 20, "precip_sum": 0.0, "wind_max": 12.0, "weather_desc_ta": "பகுதி மேகமூட்டம்", "weather_desc_en": "Partly cloudy", "icon": "⛅"}
        ]
        implications = _generate_farming_implications(
            current_temp=temp,
            current_wind=wind,
            rain_prob_today=rain_prob_today,
            precip_sum_today=precip_sum_today,
            daily_forecast=daily_forecast,
        )

    # 7. Formulate Spoken Voice Response
    spray_advice = implications["spray"]["advice_ta"]
    irrig_advice = implications["irrigation"]["advice_ta"]
    harvest_advice = implications["harvest"]["advice_ta"]

    spoken_ta = (
        f"{stale_notice_ta}"
        f"{place_name_ta} ({district_name} மாவட்டம்) பகுதியில் தற்போதைய வெப்பநிலை {int(temp)} டிகிரி செல்சியஸ். "
        f"வானிலை {w_desc['desc_ta']}. இன்று மழை வாய்ப்பு {rain_prob_today} சதவீதம். "
        f"{spray_advice} {irrig_advice}"
    )

    spoken_en = (
        f"{stale_notice_en}"
        f"In {place_name_en} ({district_name} district), current temperature is {int(temp)}°C with {w_desc['desc_en']}. "
        f"Rain probability today is {rain_prob_today}%. "
        f"{implications['spray']['advice_en']} {implications['irrigation']['advice_en']}"
    )

    card_data = {
        "location_name": place_name_en,
        "location_name_ta": place_name_ta,
        "district": district_name,
        "state": resolved.state,
        "latitude": lat,
        "longitude": lon,
        "temperature": temp,
        "humidity": humidity,
        "wind_speed": wind,
        "wind_direction": wind_dir,
        "weather_code": w_desc["desc_en"],
        "weather_desc_en": w_desc["desc_en"],
        "weather_desc_ta": w_desc["desc_ta"],
        "weather_icon": w_desc["icon"],
        "rain_probability": rain_prob_today,
        "precipitation_sum": precip_sum_today,
        "is_stale": is_stale,
        "is_live": is_live,
        "cached_at": cached_timestamp,
        "source_badge": source_badge,
        "advisory_ta": implications["combined_advisory_ta"],
        "advisory_en": implications["combined_advisory_en"],
        "implications": implications,
        "forecast": daily_forecast,
    }

    return {
        "status": "success",
        "card_title": f"வானிலை அறிக்கை ({place_name_ta} Weather)",
        "card_badge": source_badge,
        "card_data": card_data,
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
    }


# Register comprehensive Open-Meteo weather tool in registry
registry.register(
    name="get_weather",
    category="weather",
    description="Get live real-time Open-Meteo weather forecasts and farming implications (spraying, irrigation, harvesting) for Tamil Nadu villages, taluks, and districts.",
    parameters=[
        ParameterSchema(
            name="location",
            type="string",
            description="Village, taluk, town or district in Tamil Nadu (e.g. Kumbakonam, Attur, Pollachi, Thanjavur, Madurai, Salem, Panruti)",
            required=False,
            default="Thanjavur",
        ),
        ParameterSchema(
            name="district",
            type="string",
            description="Alternative district name parameter",
            required=False,
            default=None,
        ),
        ParameterSchema(
            name="selected_district",
            type="string",
            description="Disambiguation choice if location is ambiguous (e.g. 'Salem' or 'Kanniyakumari' for Attur)",
            required=False,
            default=None,
        ),
        ParameterSchema(
            name="forecast_days",
            type="integer",
            description="Forecast period in days (1 to 7)",
            required=False,
            default=7,
        ),
    ],
    handler=get_weather,
    ui_card_type="weather",
    requires_confirmation=False,
)
