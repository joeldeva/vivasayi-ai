import logging
import httpx
from typing import Dict, Any, List, Optional, Tuple
from pydantic import BaseModel

logger = logging.getLogger("vivasayi.tools.weather_geo")

# Rich Tamil Nadu place gazetteer: Tamil script & English transliterations with pre-verified GPS coordinates
# Ensures zero-latency instant lookup and resilient offline fallback for Tamil Nadu agricultural hubs
TAMIL_NADU_GAZETTEER = {
    # Districts & Regional Capitals
    "thanjavur": {"name_en": "Thanjavur", "name_ta": "தஞ்சாவூர்", "district": "Thanjavur", "lat": 10.7870, "lon": 79.1378},
    "தஞ்சாவூர்": {"name_en": "Thanjavur", "name_ta": "தஞ்சாவூர்", "district": "Thanjavur", "lat": 10.7870, "lon": 79.1378},
    "madurai": {"name_en": "Madurai", "name_ta": "மதுரை", "district": "Madurai", "lat": 9.9252, "lon": 78.1198},
    "மதுரை": {"name_en": "Madurai", "name_ta": "மதுரை", "district": "Madurai", "lat": 9.9252, "lon": 78.1198},
    "coimbatore": {"name_en": "Coimbatore", "name_ta": "கோயம்புத்தூர்", "district": "Coimbatore", "lat": 11.0168, "lon": 76.9558},
    "கோயம்புத்தூர்": {"name_en": "Coimbatore", "name_ta": "கோயம்புத்தூர்", "district": "Coimbatore", "lat": 11.0168, "lon": 76.9558},
    "கோவை": {"name_en": "Coimbatore", "name_ta": "கோயம்புத்தூர்", "district": "Coimbatore", "lat": 11.0168, "lon": 76.9558},
    "trichy": {"name_en": "Tiruchirappalli", "name_ta": "திருச்சிராப்பள்ளி", "district": "Tiruchirappalli", "lat": 10.7905, "lon": 78.7047},
    "tiruchirappalli": {"name_en": "Tiruchirappalli", "name_ta": "திருச்சிராப்பள்ளி", "district": "Tiruchirappalli", "lat": 10.7905, "lon": 78.7047},
    "திருச்சிராப்பள்ளி": {"name_en": "Tiruchirappalli", "name_ta": "திருச்சிராப்பள்ளி", "district": "Tiruchirappalli", "lat": 10.7905, "lon": 78.7047},
    "திருச்சி": {"name_en": "Tiruchirappalli", "name_ta": "திருச்சிராப்பள்ளி", "district": "Tiruchirappalli", "lat": 10.7905, "lon": 78.7047},
    "salem": {"name_en": "Salem", "name_ta": "சேலம்", "district": "Salem", "lat": 11.6643, "lon": 78.1460},
    "சேலம்": {"name_en": "Salem", "name_ta": "சேலம்", "district": "Salem", "lat": 11.6643, "lon": 78.1460},
    "erode": {"name_en": "Erode", "name_ta": "ஈரோடு", "district": "Erode", "lat": 11.3410, "lon": 77.7172},
    "ஈரோடு": {"name_en": "Erode", "name_ta": "ஈரோடு", "district": "Erode", "lat": 11.3410, "lon": 77.7172},
    "dindigul": {"name_en": "Dindigul", "name_ta": "திண்டுக்கல்", "district": "Dindigul", "lat": 10.3673, "lon": 77.9803},
    "திண்டுக்கல்": {"name_en": "Dindigul", "name_ta": "திண்டுக்கல்", "district": "Dindigul", "lat": 10.3673, "lon": 77.9803},
    "tirunelveli": {"name_en": "Tirunelveli", "name_ta": "திருநெல்வேலி", "district": "Tirunelveli", "lat": 8.7139, "lon": 77.7567},
    "திருநெல்வேலி": {"name_en": "Tirunelveli", "name_ta": "திருநெல்வேலி", "district": "Tirunelveli", "lat": 8.7139, "lon": 77.7567},
    "நெல்லை": {"name_en": "Tirunelveli", "name_ta": "திருநெல்வேலி", "district": "Tirunelveli", "lat": 8.7139, "lon": 77.7567},
    "cuddalore": {"name_en": "Cuddalore", "name_ta": "கடலூர்", "district": "Cuddalore", "lat": 11.7480, "lon": 79.7714},
    "கடலூர்": {"name_en": "Cuddalore", "name_ta": "கடலூர்", "district": "Cuddalore", "lat": 11.7480, "lon": 79.7714},
    "villupuram": {"name_en": "Villupuram", "name_ta": "விழுப்புரம்", "district": "Villupuram", "lat": 11.9401, "lon": 79.4861},
    "விழுப்புரம்": {"name_en": "Villupuram", "name_ta": "விழுப்புரம்", "district": "Villupuram", "lat": 11.9401, "lon": 79.4861},
    "kallakurichi": {"name_en": "Kallakurichi", "name_ta": "கள்ளக்குறிச்சி", "district": "Kallakurichi", "lat": 11.7384, "lon": 78.9639},
    "கள்ளக்குறிச்சி": {"name_en": "Kallakurichi", "name_ta": "கள்ளக்குறிச்சி", "district": "Kallakurichi", "lat": 11.7384, "lon": 78.9639},
    "vellore": {"name_en": "Vellore", "name_ta": "வேலூர்", "district": "Vellore", "lat": 12.9165, "lon": 79.1325},
    "வேலூர்": {"name_en": "Vellore", "name_ta": "வேலூர்", "district": "Vellore", "lat": 12.9165, "lon": 79.1325},
    "tirupattur": {"name_en": "Tirupattur", "name_ta": "திருப்பத்தூர்", "district": "Tirupattur", "lat": 12.4958, "lon": 78.5678},
    "திருப்பத்தூர்": {"name_en": "Tirupattur", "name_ta": "திருப்பத்தூர்", "district": "Tirupattur", "lat": 12.4958, "lon": 78.5678},
    "ranipet": {"name_en": "Ranipet", "name_ta": "ராணிப்பேட்டை", "district": "Ranipet", "lat": 12.9273, "lon": 79.3330},
    "ராணிப்பேட்டை": {"name_en": "Ranipet", "name_ta": "ராணிப்பேட்டை", "district": "Ranipet", "lat": 12.9273, "lon": 79.3330},
    "tiruvannamalai": {"name_en": "Tiruvannamalai", "name_ta": "திருவண்ணாமலை", "district": "Tiruvannamalai", "lat": 12.2253, "lon": 79.0747},
    "திருவண்ணாமலை": {"name_en": "Tiruvannamalai", "name_ta": "திருவண்ணாமலை", "district": "Tiruvannamalai", "lat": 12.2253, "lon": 79.0747},
    "kanchipuram": {"name_en": "Kanchipuram", "name_ta": "காஞ்சிபுரம்", "district": "Kanchipuram", "lat": 12.8342, "lon": 79.7036},
    "காஞ்சிபுரம்": {"name_en": "Kanchipuram", "name_ta": "காஞ்சிபுரம்", "district": "Kanchipuram", "lat": 12.8342, "lon": 79.7036},
    "chengalpattu": {"name_en": "Chengalpattu", "name_ta": "செங்கல்பட்டு", "district": "Chengalpattu", "lat": 12.6922, "lon": 79.9768},
    "செங்கல்பட்டு": {"name_en": "Chengalpattu", "name_ta": "செங்கல்பட்டு", "district": "Chengalpattu", "lat": 12.6922, "lon": 79.9768},
    "thiruvallur": {"name_en": "Tiruvallur", "name_ta": "திருவள்ளூர்", "district": "Tiruvallur", "lat": 13.1432, "lon": 79.9079},
    "திருவள்ளூர்": {"name_en": "Tiruvallur", "name_ta": "திருவள்ளூர்", "district": "Tiruvallur", "lat": 13.1432, "lon": 79.9079},
    "chennai": {"name_en": "Chennai", "name_ta": "சென்னை", "district": "Chennai", "lat": 13.0827, "lon": 80.2707},
    "சென்னை": {"name_en": "Chennai", "name_ta": "சென்னை", "district": "Chennai", "lat": 13.0827, "lon": 80.2707},
    "dharmapuri": {"name_en": "Dharmapuri", "name_ta": "தருமபுரி", "district": "Dharmapuri", "lat": 12.1211, "lon": 78.1582},
    "தருமபுரி": {"name_en": "Dharmapuri", "name_ta": "தருமபுரி", "district": "Dharmapuri", "lat": 12.1211, "lon": 78.1582},
    "krishnagiri": {"name_en": "Krishnagiri", "name_ta": "கிருஷ்ணகிரி", "district": "Krishnagiri", "lat": 12.5186, "lon": 78.2137},
    "கிருஷ்ணகிரி": {"name_en": "Krishnagiri", "name_ta": "கிருஷ்ணகிரி", "district": "Krishnagiri", "lat": 12.5186, "lon": 78.2137},
    "namakkal": {"name_en": "Namakkal", "name_ta": "நாமக்கல்", "district": "Namakkal", "lat": 11.2189, "lon": 78.1674},
    "நாமக்கல்": {"name_en": "Namakkal", "name_ta": "நாமக்கல்", "district": "Namakkal", "lat": 11.2189, "lon": 78.1674},
    "tiruppur": {"name_en": "Tiruppur", "name_ta": "திருப்பூர்", "district": "Tiruppur", "lat": 11.1085, "lon": 77.3411},
    "திருப்பூர்": {"name_en": "Tiruppur", "name_ta": "திருப்பூர்", "district": "Tiruppur", "lat": 11.1085, "lon": 77.3411},
    "karur": {"name_en": "Karur", "name_ta": "கரூர்", "district": "Karur", "lat": 10.9601, "lon": 78.0766},
    "கரூர்": {"name_en": "Karur", "name_ta": "கரூர்", "district": "Karur", "lat": 10.9601, "lon": 78.0766},
    "perambalur": {"name_en": "Perambalur", "name_ta": "பெரம்பலூர்", "district": "Perambalur", "lat": 11.2342, "lon": 78.8820},
    "பெரம்பலூர்": {"name_en": "Perambalur", "name_ta": "பெரம்பலூர்", "district": "Perambalur", "lat": 11.2342, "lon": 78.8820},
    "ariyalur": {"name_en": "Ariyalur", "name_ta": "அரியலூர்", "district": "Ariyalur", "lat": 11.1401, "lon": 79.0786},
    "அரியலூர்": {"name_en": "Ariyalur", "name_ta": "அரியலூர்", "district": "Ariyalur", "lat": 11.1401, "lon": 79.0786},
    "thiruvarur": {"name_en": "Thiruvarur", "name_ta": "திருவாரூர்", "district": "Thiruvarur", "lat": 10.7725, "lon": 79.6365},
    "திருவாரூர்": {"name_en": "Thiruvarur", "name_ta": "திருவாரூர்", "district": "Thiruvarur", "lat": 10.7725, "lon": 79.6365},
    "nagapattinam": {"name_en": "Nagapattinam", "name_ta": "நாகப்பட்டினம்", "district": "Nagapattinam", "lat": 10.7672, "lon": 79.8449},
    "நாகப்பட்டினம்": {"name_en": "Nagapattinam", "name_ta": "நாகப்பட்டினம்", "district": "Nagapattinam", "lat": 10.7672, "lon": 79.8449},
    "mayiladuthurai": {"name_en": "Mayiladuthurai", "name_ta": "மயிலாடுதுறை", "district": "Mayiladuthurai", "lat": 11.1075, "lon": 79.6524},
    "மயிலாடுதுறை": {"name_en": "Mayiladuthurai", "name_ta": "மயிலாடுதுறை", "district": "Mayiladuthurai", "lat": 11.1075, "lon": 79.6524},
    "pudukkottai": {"name_en": "Pudukkottai", "name_ta": "புதுக்கோட்டை", "district": "Pudukkottai", "lat": 10.3833, "lon": 78.8001},
    "புதுக்கோட்டை": {"name_en": "Pudukkottai", "name_ta": "புதுக்கோட்டை", "district": "Pudukkottai", "lat": 10.3833, "lon": 78.8001},
    "sivaganga": {"name_en": "Sivaganga", "name_ta": "சிவகங்கை", "district": "Sivaganga", "lat": 9.8433, "lon": 78.4809},
    "சிவகங்கை": {"name_en": "Sivaganga", "name_ta": "சிவகங்கை", "district": "Sivaganga", "lat": 9.8433, "lon": 78.4809},
    "ramanathapuram": {"name_en": "Ramanathapuram", "name_ta": "இராமநாதபுரம்", "district": "Ramanathapuram", "lat": 9.3639, "lon": 78.8395},
    "இராமநாதபுரம்": {"name_en": "Ramanathapuram", "name_ta": "இராமநாதபுரம்", "district": "Ramanathapuram", "lat": 9.3639, "lon": 78.8395},
    "ராமநாடு": {"name_en": "Ramanathapuram", "name_ta": "இராமநாதபுரம்", "district": "Ramanathapuram", "lat": 9.3639, "lon": 78.8395},
    "virudhunagar": {"name_en": "Virudhunagar", "name_ta": "விருதுநகர்", "district": "Virudhunagar", "lat": 9.5680, "lon": 77.9624},
    "விருதுநகர்": {"name_en": "Virudhunagar", "name_ta": "விருதுநகர்", "district": "Virudhunagar", "lat": 9.5680, "lon": 77.9624},
    "thoothukudi": {"name_en": "Thoothukudi", "name_ta": "தூத்துக்குடி", "district": "Thoothukudi", "lat": 8.7642, "lon": 78.1348},
    "தூத்துக்குடி": {"name_en": "Thoothukudi", "name_ta": "தூத்துக்குடி", "district": "Thoothukudi", "lat": 8.7642, "lon": 78.1348},
    "tenkasi": {"name_en": "Tenkasi", "name_ta": "தென்காசி", "district": "Tenkasi", "lat": 8.9594, "lon": 77.3150},
    "தென்காசி": {"name_en": "Tenkasi", "name_ta": "தென்காசி", "district": "Tenkasi", "lat": 8.9594, "lon": 77.3150},
    "theni": {"name_en": "Theni", "name_ta": "தேனி", "district": "Theni", "lat": 10.0104, "lon": 77.4768},
    "தேனி": {"name_en": "Theni", "name_ta": "தேனி", "district": "Theni", "lat": 10.0104, "lon": 77.4768},
    "kanniyakumari": {"name_en": "Kanniyakumari", "name_ta": "கன்னியாகுமரி", "district": "Kanniyakumari", "lat": 8.0883, "lon": 77.5385},
    "கன்னியாகுமரி": {"name_en": "Kanniyakumari", "name_ta": "கன்னியாகுமரி", "district": "Kanniyakumari", "lat": 8.0883, "lon": 77.5385},
    "குமரி": {"name_en": "Kanniyakumari", "name_ta": "கன்னியாகுமரி", "district": "Kanniyakumari", "lat": 8.0883, "lon": 77.5385},
    "ooty": {"name_en": "Udhagamandalam", "name_ta": "உதகை (நீலகிரி)", "district": "Nilgiris", "lat": 11.4102, "lon": 76.6950},
    "நீலகிரி": {"name_en": "Udhagamandalam", "name_ta": "நீலகிரி", "district": "Nilgiris", "lat": 11.4102, "lon": 76.6950},

    # Prominent Agricultural Taluks, Mandis & Villages
    "kumbakonam": {"name_en": "Kumbakonam", "name_ta": "கும்பகோணம்", "district": "Thanjavur", "lat": 10.96209, "lon": 79.39124},
    "கும்பகோணம்": {"name_en": "Kumbakonam", "name_ta": "கும்பகோணம்", "district": "Thanjavur", "lat": 10.96209, "lon": 79.39124},
    "pattukkottai": {"name_en": "Pattukkottai", "name_ta": "பட்டுக்கோட்டை", "district": "Thanjavur", "lat": 10.4264, "lon": 79.3175},
    "பட்டுக்கோட்டை": {"name_en": "Pattukkottai", "name_ta": "பட்டுக்கோட்டை", "district": "Thanjavur", "lat": 10.4264, "lon": 79.3175},
    "thiruvaiyaru": {"name_en": "Thiruvaiyaru", "name_ta": "திருவையாறு", "district": "Thanjavur", "lat": 10.8808, "lon": 79.1065},
    "திருவையாறு": {"name_en": "Thiruvaiyaru", "name_ta": "திருவையாறு", "district": "Thanjavur", "lat": 10.8808, "lon": 79.1065},
    "oddanchatram": {"name_en": "Oddanchatram", "name_ta": "ஒட்டன்சத்திரம்", "district": "Dindigul", "lat": 10.4851, "lon": 77.7471},
    "ஒட்டன்சத்திரம்": {"name_en": "Oddanchatram", "name_ta": "ஒட்டன்சத்திரம்", "district": "Dindigul", "lat": 10.4851, "lon": 77.7471},
    "pollachi": {"name_en": "Pollachi", "name_ta": "பொள்ளாச்சி", "district": "Coimbatore", "lat": 10.6583, "lon": 77.0090},
    "பொள்ளாச்சி": {"name_en": "Pollachi", "name_ta": "பொள்ளாச்சி", "district": "Coimbatore", "lat": 10.6583, "lon": 77.0090},
    "sathyamangalam": {"name_en": "Sathyamangalam", "name_ta": "சத்தியமங்கலம்", "district": "Erode", "lat": 11.5034, "lon": 77.2344},
    "சத்தியமங்கலம்": {"name_en": "Sathyamangalam", "name_ta": "சத்தியமங்கலம்", "district": "Erode", "lat": 11.5034, "lon": 77.2344},
    "gobichettipalayam": {"name_en": "Gobichettipalayam", "name_ta": "கோபிசெட்டிபாளையம்", "district": "Erode", "lat": 11.4551, "lon": 77.4379},
    "கோபி": {"name_en": "Gobichettipalayam", "name_ta": "கோபிசெட்டிபாளையம்", "district": "Erode", "lat": 11.4551, "lon": 77.4379},
    "mettur": {"name_en": "Mettur", "name_ta": "மேட்டூர்", "district": "Salem", "lat": 11.7915, "lon": 77.8016},
    "மேட்டூர்": {"name_en": "Mettur", "name_ta": "மேட்டூர்", "district": "Salem", "lat": 11.7915, "lon": 77.8016},
    "palani": {"name_en": "Palani", "name_ta": "பழனி", "district": "Dindigul", "lat": 10.4500, "lon": 77.5167},
    "பழனி": {"name_en": "Palani", "name_ta": "பழனி", "district": "Dindigul", "lat": 10.4500, "lon": 77.5167},
    "chidambaram": {"name_en": "Chidambaram", "name_ta": "சிதம்பரம்", "district": "Cuddalore", "lat": 11.3992, "lon": 79.6936},
    "சிதம்பரம்": {"name_en": "Chidambaram", "name_ta": "சிதம்பரம்", "district": "Cuddalore", "lat": 11.3992, "lon": 79.6936},
    "kovilpatti": {"name_en": "Kovilpatti", "name_ta": "கோவில்பட்டி", "district": "Thoothukudi", "lat": 9.1738, "lon": 77.8687},
    "கோவில்பட்டி": {"name_en": "Kovilpatti", "name_ta": "கோவில்பட்டி", "district": "Thoothukudi", "lat": 9.1738, "lon": 77.8687},
    "panruti": {"name_en": "Panruti", "name_ta": "பண்ருட்டி", "district": "Cuddalore", "lat": 11.7700, "lon": 79.5539},
    "பண்ருட்டி": {"name_en": "Panruti", "name_ta": "பண்ருட்டி", "district": "Cuddalore", "lat": 11.7700, "lon": 79.5539},
}

# Known ambiguous location disambiguation dictionary for Tamil Nadu
AMBIGUOUS_LOCATIONS = {
    "attur": [
        {"name": "Attur", "district": "Salem", "state": "Tamil Nadu", "lat": 11.59414, "lon": 78.60143, "desc_ta": "சேலம் ஆத்தூர் (Salem Attur)"},
        {"name": "Attur", "district": "Kanniyakumari", "state": "Tamil Nadu", "lat": 8.3224, "lon": 77.25575, "desc_ta": "கன்னியாகுமரி ஆத்தூர் (Kanniyakumari Attur)"},
        {"name": "Attur", "district": "Chengalpattu", "state": "Tamil Nadu", "lat": 12.73135, "lon": 79.94906, "desc_ta": "செங்கல்பட்டு ஆத்தூர் (Chengalpattu Attur)"},
    ],
    "ஆத்தூர்": [
        {"name": "Attur", "district": "Salem", "state": "Tamil Nadu", "lat": 11.59414, "lon": 78.60143, "desc_ta": "சேலம் ஆத்தூர் (Salem Attur)"},
        {"name": "Attur", "district": "Kanniyakumari", "state": "Tamil Nadu", "lat": 8.3224, "lon": 77.25575, "desc_ta": "கன்னியாகுமரி ஆத்தூர் (Kanniyakumari Attur)"},
        {"name": "Attur", "district": "Chengalpattu", "state": "Tamil Nadu", "lat": 12.73135, "lon": 79.94906, "desc_ta": "செங்கல்பட்டு ஆத்தூர் (Chengalpattu Attur)"},
    ],
    "ambur": [
        {"name": "Ambur", "district": "Tirupattur", "state": "Tamil Nadu", "lat": 12.7904, "lon": 78.7166, "desc_ta": "திருப்பத்தூர் ஆம்பூர் (Tirupattur Ambur)"},
        {"name": "Ambattur", "district": "Chennai", "state": "Tamil Nadu", "lat": 13.1143, "lon": 80.1548, "desc_ta": "சென்னை அம்பத்தூர் (Chennai Ambattur)"},
    ],
    "ஆம்பூர்": [
        {"name": "Ambur", "district": "Tirupattur", "state": "Tamil Nadu", "lat": 12.7904, "lon": 78.7166, "desc_ta": "திருப்பத்தூர் ஆம்பூர் (Tirupattur Ambur)"},
        {"name": "Ambattur", "district": "Chennai", "state": "Tamil Nadu", "lat": 13.1143, "lon": 80.1548, "desc_ta": "சென்னை அம்பத்தூர் (Chennai Ambattur)"},
    ],
}


class ResolvedLocation(BaseModel):
    query: str
    resolved_name: str
    resolved_name_ta: str
    district: Optional[str] = "Tamil Nadu"
    state: str = "Tamil Nadu"
    latitude: float
    longitude: float
    is_ambiguous: bool = False
    candidates: List[Dict[str, Any]] = []
    disambiguation_prompt_ta: Optional[str] = None
    disambiguation_prompt_en: Optional[str] = None


async def resolve_place_geocoding(
    location_query: str,
    selected_district: Optional[str] = None,
) -> ResolvedLocation:
    """
    Resolve village, taluk, or district name through local gazetteer and Open-Meteo Geocoding API.
    Detects ambiguous locations and prompts for spoken voice confirmation.
    """
    q_raw = location_query.strip()
    q_lower = q_raw.lower()

    # 1. Check if user already provided disambiguation selection (e.g. "சேலம்" or "Salem" for Attur)
    if selected_district:
        sel_lower = selected_district.lower()
        if q_lower in AMBIGUOUS_LOCATIONS:
            for cand in AMBIGUOUS_LOCATIONS[q_lower]:
                if cand["district"].lower() in sel_lower or cand["desc_ta"].lower() in sel_lower:
                    logger.info(f"Disambiguated '{location_query}' to {cand['district']} via user selection '{selected_district}'")
                    return ResolvedLocation(
                        query=q_raw,
                        resolved_name=cand["name"],
                        resolved_name_ta=cand["desc_ta"],
                        district=cand["district"],
                        state=cand["state"],
                        latitude=cand["lat"],
                        longitude=cand["lon"],
                        is_ambiguous=False,
                    )

    # 2. Check for explicit ambiguity in known ambiguous locations
    if q_lower in AMBIGUOUS_LOCATIONS:
        cands = AMBIGUOUS_LOCATIONS[q_lower]
        districts_ta = " அல்லது ".join([c["district"] for c in cands[:3]])
        districts_en = " or ".join([c["district"] for c in cands[:3]])
        prompt_ta = f"நீங்கள் கேட்ட '{q_raw}' எந்த மாவட்டத்தில் உள்ளது? ({districts_ta} என்று சொல்லுங்கள்)"
        prompt_en = f"Which district is '{q_raw}' located in? (Please say {districts_en})"
        logger.info(f"Location '{location_query}' is ambiguous. Requesting spoken disambiguation.")
        return ResolvedLocation(
            query=q_raw,
            resolved_name=cands[0]["name"],
            resolved_name_ta=cands[0]["desc_ta"],
            district=cands[0]["district"],
            state="Tamil Nadu",
            latitude=cands[0]["lat"],
            longitude=cands[0]["lon"],
            is_ambiguous=True,
            candidates=cands,
            disambiguation_prompt_ta=prompt_ta,
            disambiguation_prompt_en=prompt_en,
        )

    # 3. Check instant high-speed local Tamil Nadu Gazetteer
    for key, info in TAMIL_NADU_GAZETTEER.items():
        if key in q_lower or q_raw == key:
            return ResolvedLocation(
                query=q_raw,
                resolved_name=info["name_en"],
                resolved_name_ta=info["name_ta"],
                district=info.get("district", "Tamil Nadu"),
                state="Tamil Nadu",
                latitude=info["lat"],
                longitude=info["lon"],
                is_ambiguous=False,
            )

    # 4. Query Open-Meteo Geocoding API
    try:
        url = f"https://geocoding-api.open-meteo.com/v1/search?name={q_raw}&count=5&language=en&format=json"
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                results = resp.json().get("results", [])
                if results:
                    # Filter for Tamil Nadu / Indian candidates
                    tn_candidates = [r for r in results if r.get("admin1") == "Tamil Nadu"]
                    in_candidates = [r for r in results if r.get("country_code") == "IN"]
                    selected = tn_candidates or in_candidates or results

                    # Check for ambiguity among top candidates if different districts
                    if len(selected) > 1 and selected[0].get("name", "").lower() == selected[1].get("name", "").lower():
                        dist1 = selected[0].get("admin2", selected[0].get("admin1", "Tamil Nadu"))
                        dist2 = selected[1].get("admin2", selected[1].get("admin1", "Other"))
                        if dist1 != dist2:
                            cands_data = [
                                {
                                    "name": r.get("name"),
                                    "district": r.get("admin2", r.get("admin1", "")),
                                    "state": r.get("admin1", "India"),
                                    "lat": r.get("latitude"),
                                    "lon": r.get("longitude"),
                                    "desc_ta": f"{r.get('admin2', '')} {r.get('name')}",
                                }
                                for r in selected[:3]
                            ]
                            prompt_ta = f"நீங்கள் கேட்ட '{q_raw}' {dist1} அல்லது {dist2} மாவட்டத்திலா? ({dist1} / {dist2} என்று சொல்லுங்கள்)"
                            prompt_en = f"Did you mean '{q_raw}' in {dist1} or {dist2}? (Please say {dist1} or {dist2})"
                            return ResolvedLocation(
                                query=q_raw,
                                resolved_name=selected[0].get("name", q_raw),
                                resolved_name_ta=q_raw,
                                district=dist1,
                                state=selected[0].get("admin1", "Tamil Nadu"),
                                latitude=selected[0].get("latitude"),
                                longitude=selected[0].get("longitude"),
                                is_ambiguous=True,
                                candidates=cands_data,
                                disambiguation_prompt_ta=prompt_ta,
                                disambiguation_prompt_en=prompt_en,
                            )

                    top = selected[0]
                    dist_name = top.get("admin2", top.get("admin1", "Tamil Nadu"))
                    return ResolvedLocation(
                        query=q_raw,
                        resolved_name=top.get("name", q_raw),
                        resolved_name_ta=q_raw,
                        district=dist_name,
                        state=top.get("admin1", "Tamil Nadu"),
                        latitude=top.get("latitude"),
                        longitude=top.get("longitude"),
                        is_ambiguous=False,
                    )
    except Exception as e:
        logger.warning(f"Open-Meteo geocoding network error: {e}. Falling back to default region.")

    # 5. Default Fallback: Delta agricultural hub Thanjavur
    default_info = TAMIL_NADU_GAZETTEER["thanjavur"]
    return ResolvedLocation(
        query=q_raw,
        resolved_name=default_info["name_en"],
        resolved_name_ta=default_info["name_ta"],
        district=default_info["district"],
        state="Tamil Nadu",
        latitude=default_info["lat"],
        longitude=default_info["lon"],
        is_ambiguous=False,
    )
