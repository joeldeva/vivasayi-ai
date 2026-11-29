import logging
import httpx
from typing import Dict, Any, Optional
from .registry import registry, ParameterSchema

logger = logging.getLogger("vivasayi.tools.weather")

DISTRICT_COORDINATES = {
    "thanjavur": {"name_ta": "தஞ்சாவூர்", "name_en": "Thanjavur", "lat": 10.7870, "lon": 79.1378},
    "madurai": {"name_ta": "மதுரை", "name_en": "Madurai", "lat": 9.9252, "lon": 78.1198},
    "coimbatore": {"name_ta": "கோயம்புத்தூர்", "name_en": "Coimbatore", "lat": 11.0168, "lon": 76.9558},
    "tiruchirappalli": {"name_ta": "திருச்சிராப்பள்ளி", "name_en": "Trichy", "lat": 10.7905, "lon": 78.7047},
    "trichy": {"name_ta": "திருச்சிராப்பள்ளி", "name_en": "Trichy", "lat": 10.7905, "lon": 78.7047},
    "salem": {"name_ta": "சேலம்", "name_en": "Salem", "lat": 11.6643, "lon": 78.1460},
    "erode": {"name_ta": "ஈரோடு", "name_en": "Erode", "lat": 11.3410, "lon": 77.7172},
    "dindigul": {"name_ta": "திண்டுக்கல்", "name_en": "Dindigul", "lat": 10.3673, "lon": 77.9803},
    "tirunelveli": {"name_ta": "திருநெல்வேலி", "name_en": "Tirunelveli", "lat": 8.7139, "lon": 77.7567},
    "cuddalore": {"name_ta": "கடலூர்", "name_en": "Cuddalore", "lat": 11.7480, "lon": 79.7714},
    "villupuram": {"name_ta": "விழுப்புரம்", "name_en": "Villupuram", "lat": 11.9401, "lon": 79.4861},
    "vellore": {"name_ta": "வேலூர்", "name_en": "Vellore", "lat": 12.9165, "lon": 79.1325},
    "thiruvarur": {"name_ta": "திருவாரூர்", "name_en": "Thiruvarur", "lat": 10.7725, "lon": 79.6365},
    "nagapattinam": {"name_ta": "நாகப்பட்டினம்", "name_en": "Nagapattinam", "lat": 10.7672, "lon": 79.8449},
    "chennai": {"name_ta": "சென்னை", "name_en": "Chennai", "lat": 13.0827, "lon": 80.2707},
}


def _match_district(query: str) -> Dict[str, Any]:
    q = query.lower().strip()
    for key, info in DISTRICT_COORDINATES.items():
        if key in q or info["name_ta"] in query or info["name_en"].lower() in q:
            return info
    # Default to Delta agricultural capital Thanjavur
    return DISTRICT_COORDINATES["thanjavur"]


def _wmo_weather_code_desc(code: int) -> Dict[str, str]:
    if code == 0:
        return {"desc_en": "Clear sky", "desc_ta": "தெளிவான வானம்"}
    elif code in [1, 2, 3]:
        return {"desc_en": "Partly cloudy", "desc_ta": "பகுதி மேகமூட்டம்"}
    elif code in [45, 48]:
        return {"desc_en": "Foggy", "desc_ta": "பனிமூட்டம்"}
    elif code in [51, 53, 55]:
        return {"desc_en": "Light drizzle", "desc_ta": "தூறல் மழை"}
    elif code in [61, 63, 65]:
        return {"desc_en": "Moderate rain", "desc_ta": "மிதமான மழை"}
    elif code in [80, 81, 82]:
        return {"desc_en": "Rain showers", "desc_ta": "கனமழை பொழிவு"}
    elif code in [95, 96, 99]:
        return {"desc_en": "Thunderstorm", "desc_ta": "இடி மின்னலுடன் கூடிய மழை"}
    return {"desc_en": "Normal weather", "desc_ta": "வழக்கமான வானிலை"}


async def get_weather(district: str = "Thanjavur", forecast_days: int = 3) -> Dict[str, Any]:
    """
    Fetch real-time agricultural weather using public Open-Meteo API.
    Zero-config: Free public API with no API key required.
    Includes agricultural advisory (spraying conditions, irrigation advice).
    """
    district_info = _match_district(district)
    lat = district_info["lat"]
    lon = district_info["lon"]
    dist_name_en = district_info["name_en"]
    dist_name_ta = district_info["name_ta"]

    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m"
        f"&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"
        f"&timezone=Asia%2FKolkata"
        f"&forecast_days={min(forecast_days, 5)}"
    )

    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                current = data.get("current", {})
                daily = data.get("daily", {})

                temp = current.get("temperature_2m", 30.0)
                humidity = current.get("relative_humidity_2m", 70)
                wind = current.get("wind_speed_10m", 12.0)
                w_code = current.get("weather_code", 0)
                desc = _wmo_weather_code_desc(w_code)

                rain_prob = 10
                if daily.get("precipitation_probability_max") and len(daily["precipitation_probability_max"]) > 0:
                    rain_prob = daily["precipitation_probability_max"][0] or 10

                # Formulate farming advisory
                if rain_prob >= 60:
                    advisory_ta = "மழைக்கு அதிக வாய்ப்புள்ளது. உரம் மற்றும் மருந்து தெளிப்பதை தற்காலிகமாக ஒத்திவைக்கவும். வயல் வடிகால் வசதியை சரிபார்க்கவும்."
                    advisory_en = "High probability of rain. Postpone pesticide and fertilizer spraying. Ensure proper drainage in fields."
                elif rain_prob >= 30:
                    advisory_ta = "மிதமான மழை வாய்ப்பு. வானிலை பார்த்து மருந்து தெளிக்கவும்."
                    advisory_en = "Moderate chance of light rain. Monitor sky before spraying."
                elif temp >= 38:
                    advisory_ta = "கடுமையான வெயில். பயிர்கள் வாடாமல் இருக்க மாலை வேளையில் நீர் பாய்ச்சவும்."
                    advisory_en = "High temperature. Irrigate during late evening to prevent crop moisture stress."
                else:
                    advisory_ta = "வானிலை சீராக உள்ளது. உரம் இடுதல், களையெடுத்தல் மற்றும் தெளிப்பு பணிகளை மேற்கொள்ளலாம்."
                    advisory_en = "Favorable weather. Ideal conditions for fertilizer application, weeding, and farm operations."

                spoken_ta = (
                    f"{dist_name_ta} பகுதியில் தற்போதைய வெப்பநிலை {int(temp)} டிகிரி செல்சியஸ். "
                    f"வானிலை {desc['desc_ta']}. மழை வாய்ப்பு {rain_prob} சதவீதம். {advisory_ta}"
                )
                spoken_en = (
                    f"In {dist_name_en}, current temperature is {int(temp)}°C with {desc['desc_en']}. "
                    f"Rain probability is {rain_prob}%. {advisory_en}"
                )

                return {
                    "card_title": f"வானிலை அறிக்கை ({dist_name_en} Weather)",
                    "card_badge": "OPEN-METEO LIVE",
                    "card_data": {
                        "district": dist_name_en,
                        "district_ta": dist_name_ta,
                        "temperature": temp,
                        "humidity": humidity,
                        "wind_speed": wind,
                        "weather_desc_en": desc["desc_en"],
                        "weather_desc_ta": desc["desc_ta"],
                        "rain_probability": rain_prob,
                        "advisory_ta": advisory_ta,
                        "advisory_en": advisory_en,
                        "forecast": [
                            {
                                "date": daily.get("time", ["Today"])[i] if i < len(daily.get("time", [])) else f"Day {i+1}",
                                "max_temp": daily.get("temperature_2m_max", [temp])[i] if i < len(daily.get("temperature_2m_max", [])) else temp,
                                "min_temp": daily.get("temperature_2m_min", [temp-6])[i] if i < len(daily.get("temperature_2m_min", [])) else temp-6,
                                "rain_prob": daily.get("precipitation_probability_max", [rain_prob])[i] if i < len(daily.get("precipitation_probability_max", [])) else rain_prob,
                            }
                            for i in range(min(3, len(daily.get("time", []))))
                        ],
                    },
                    "spoken_text_ta": spoken_ta,
                    "spoken_text_en": spoken_en,
                }

    except Exception as e:
        logger.warning(f"Live weather API error: {e}. Using seasonal meteorological fallback.")

    # Resilient zero-config fallback (Never crashes!)
    fallback_spoken_ta = (
        f"{dist_name_ta} பகுதியில் வழக்கமான வெப்பநிலை சுமார் 32 டிகிரி செல்சியஸ். "
        f"வானிலை ஓரளவு மேகமூட்டம். பாசன பணிகளை வழக்கம்போல் தொடரலாம்."
    )
    fallback_spoken_en = (
        f"In {dist_name_en}, typical daytime temperature is around 32°C with partly cloudy skies. "
        f"Normal agricultural operations may proceed."
    )

    return {
        "card_title": f"வானிலை அறிக்கை ({dist_name_en} Climate)",
        "card_badge": "TYPICAL CLIMATE (OFFLINE)",
        "card_data": {
            "district": dist_name_en,
            "district_ta": dist_name_ta,
            "temperature": 32.0,
            "humidity": 65,
            "wind_speed": 10.0,
            "weather_desc_en": "Partly cloudy",
            "weather_desc_ta": "பகுதி மேகமூட்டம்",
            "rain_probability": 20,
            "advisory_ta": "வானிலை சீராக உள்ளது. பாசன பணிகளை வழக்கம்போல் தொடரலாம்.",
            "advisory_en": "Fair weather conditions. Normal field operations can proceed.",
        },
        "spoken_text_ta": fallback_spoken_ta,
        "spoken_text_en": fallback_spoken_en,
    }


# Register weather tool
registry.register(
    name="get_weather",
    category="weather",
    description="Get live real-time weather forecast and agricultural advisories for Tamil Nadu districts (temperature, rain probability, wind, spraying advice).",
    parameters=[
        ParameterSchema(
            name="district",
            type="string",
            description="District or city name in Tamil Nadu (e.g. Thanjavur, Madurai, Coimbatore, Salem, Trichy, Dindigul, Tirunelveli)",
            required=False,
            default="Thanjavur",
        ),
        ParameterSchema(
            name="forecast_days",
            type="integer",
            description="Forecast period in days (1 to 5)",
            required=False,
            default=3,
        ),
    ],
    handler=get_weather,
    ui_card_type="weather",
    requires_confirmation=False,
)
