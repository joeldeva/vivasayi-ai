import logging
from typing import Dict, Any, Optional
from .registry import registry, ParameterSchema

logger = logging.getLogger("vivasayi.tools.crop_retrieval")

CROP_AGRONOMY_KB = {
    "paddy": {
        "name_ta": "நெல்",
        "name_en": "Paddy / Rice",
        "seasons_ta": "குறுவை (ஜூன் - ஜூலை), சம்பா (ஆகஸ்ட் - செப்டம்பர்), தாளடி / நவரை (அக்டோபர் - நவம்பர்).",
        "seasons_en": "Kuruvai (June - July), Samba (August - September), Thaladi / Navarai (October - November).",
        "pests_and_diseases": {
            "stem_borer": {
                "name_ta": "குருத்து பூச்சி (தண்டு துளைப்பான்)",
                "symptoms_ta": "தூர்களில் நடுக்குருத்து காய்ந்து வெண் கதிர்கள் தோன்றுதல் (வெண்கதிர்).",
                "organic_remedy_ta": "ஏக்கருக்கு 5 இனக்கவர்ச்சி பொறிகள் வைத்தல். வேப்பங்கொட்டை சாறு 5% தெளிக்கவும். பேசில்லஸ் துரிஞ்சியென்சிஸ் 1 கிராம்/லிட்டர்.",
                "chemical_remedy_ta": "கார்டாப் ஹைட்ரோகுளோரைடு 50% SP 400 கிராம்/ஏக்கர் தெளிக்கவும்.",
                "remedy_en": "Install 5 pheromone traps/acre. Spray Neem Seed Kernel Extract (NSKE 5%) or Cartap Hydrochloride 50 SP @ 400g/acre.",
            },
            "blast": {
                "name_ta": "குலை நோய் (Blast disease)",
                "symptoms_ta": "இலைகளில் கண் போன்ற அல்லது படகு வடிவ புள்ளிகள் தோன்றுதல்.",
                "organic_remedy_ta": "சூடோமோனாஸ் ஃப்ளோரசன்ஸ் 10 கிராம்/லிட்டர் அல்லது பஞ்சகவ்யா 3% தெளிக்கவும்.",
                "chemical_remedy_ta": "டிரைசைக்ளோசோல் 75% WP ஏக்கருக்கு 120 கிராம் தெளிக்கவும்.",
                "remedy_en": "Spray Pseudomonas fluorescens @ 10g/L or Tricyclazole 75 WP @ 120g/acre.",
            },
            "bph": {
                "name_ta": "புகையான் (Brown Planthopper)",
                "symptoms_ta": "பயிர் வட்ட வடிவில் காய்ந்து எரிந்தது போல் காணப்படுதல் (Hopper burn).",
                "organic_remedy_ta": "வயலில் நீரை வடித்து காய விடவும். வேப்ப எண்ணெய் 3% தூர்களின் அடிப்பகுதியில் படுமாறு தெளிக்கவும்.",
                "chemical_remedy_ta": "பைமெட்ரோசின் 50% WG 120 கிராம்/ஏக்கர் தெளிக்கவும்.",
                "remedy_en": "Drain field water completely. Spray Neem oil 3% targeting base of plants or Pymetrozine 50 WG @ 120g/acre.",
            },
        },
        "irrigation_ta": "காய்ச்சலும் பாய்ச்சலுமாக நீர் மேலாண்மை (AWD) செய்வதால் 30% தண்ணீர் மிச்சமாகும், வேர் வளர்ச்சி அதிகமாகும்.",
        "irrigation_en": "Adopt Alternate Wetting and Drying (AWD) irrigation to save 30% water and promote deep root development.",
    },
    "tomato": {
        "name_ta": "தக்காளி",
        "name_en": "Tomato",
        "seasons_ta": "மே - ஜூன் (ஆடி பட்டம்) மற்றும் நவம்பர் - டிசம்பர் (தை பட்டம்).",
        "seasons_en": "May - June (Aadi season) and November - December (Thai season).",
        "pests_and_diseases": {
            "fruit_borer": {
                "name_ta": "காய்ப்புழு (Helicoverpa)",
                "symptoms_ta": "காய்களில் துளைகள் இட்டு உள்ளே இருந்து சதைப்பகுதியை உண்ணுதல்.",
                "organic_remedy_ta": "ஹெலிகோவெர்பா இனக்கவர்ச்சி பொறி ஏக்கருக்கு 5 வைக்கவும். பேசில்லஸ் துரிஞ்சியென்சிஸ் 2 கிராம்/லிட்டர்.",
                "chemical_remedy_ta": "குளோரான்ட்ரனிலிப்ரோல் 18.5% SC 60 மிலி/ஏக்கர் தெளிக்கவும்.",
                "remedy_en": "Install pheromone traps (5/acre). Spray Chlorantraniliprole 18.5 SC @ 60ml/acre.",
            },
            "leaf_curl": {
                "name_ta": "இலைச்சுருட்டு வைரஸ் (Leaf Curl Virus)",
                "symptoms_ta": "இலைகள் மேல்நோக்கி சுருங்கி செடி வளர்ச்சி குன்றுதல். வெள்ளை ஈக்களால் பரவுகிறது.",
                "organic_remedy_ta": "மஞ்சள் நிற ஒட்டும் பொறிகள் ஏக்கருக்கு 12 வைக்கவும். வேப்ப எண்ணெய் 5 மிலி/லிட்டர் தெளிக்கவும்.",
                "chemical_remedy_ta": "வெள்ளை ஈ கட்டுப்பாட்டுக்கு அசிடமிபிரிட் 20% SP 50 கிராம்/ஏக்கர்.",
                "remedy_en": "Set up yellow sticky traps (12/acre). Spray Acetamiprid 20 SP @ 50g/acre to control whitefly vector.",
            },
        },
        "irrigation_ta": "சொட்டு நீர் பாசனம் மிக சிறந்தது. காய் பிடிக்கும் போது சீரான நீர் பாசனம் வெடிப்பு நோயை தடுக்கும்.",
        "irrigation_en": "Drip irrigation is ideal. Consistent moisture prevents blossom end rot and fruit cracking.",
    },
    "turmeric": {
        "name_ta": "மஞ்சள்",
        "name_en": "Turmeric",
        "seasons_ta": "மே - ஜூன் (வைகாசி - ஆனி பட்டம்).",
        "seasons_en": "May - June sowing period.",
        "pests_and_diseases": {
            "rhizome_rot": {
                "name_ta": "கிழங்கு அழுகல் நோய்",
                "symptoms_ta": "செடியின் கீழ் இலைகள் மஞ்சள் நிறமாகி கிழங்கு அழுகி துர்நாற்றம் வீசுதல்.",
                "organic_remedy_ta": "விதை நேர்த்தி: டிரைக்கோடெர்மா விரிடி 4 கிராம்/கிலோ. வயலில் தண்ணீர் தேங்காமல் வடிகால் அமைக்கவும்.",
                "chemical_remedy_ta": "காப்பர் ஆக்ஸிகுளோரைடு 2.5 கிராம்/லிட்டர் கரைசலை தூர்களில் ஊற்றவும் (Drenching).",
                "remedy_en": "Treat seed rhizomes with Trichoderma viride @ 4g/kg. Drench with Copper Oxychloride @ 2.5g/L.",
            },
        },
        "irrigation_ta": "7 முதல் 10 நாட்களுக்கு ஒருமுறை மண்ணின் ஈரப்பதத்திற்கு ஏற்ப பாசனம் செய்யவும்.",
        "irrigation_en": "Irrigate at 7-10 day intervals based on soil texture; avoid waterlogging.",
    },
}


def _match_crop(crop_name: str) -> str:
    c = crop_name.lower().strip()
    if any(k in c for k in ["paddy", "rice", "நெல்"]):
        return "paddy"
    if any(k in c for k in ["tomato", "தக்காளி"]):
        return "tomato"
    if any(k in c for k in ["turmeric", "மஞ்சள்"]):
        return "turmeric"
    return "paddy"


def get_crop_info(crop: str, topic: str = "general") -> Dict[str, Any]:
    """
    Retrieve agricultural guidelines, pest/disease solutions, sowing seasons,
    or irrigation management for Tamil Nadu crops.
    """
    crop_key = _match_crop(crop)
    info = CROP_AGRONOMY_KB.get(crop_key, CROP_AGRONOMY_KB["paddy"])

    crop_ta = info["name_ta"]
    crop_en = info["name_en"]
    top = topic.lower().strip()

    if any(k in top for k in ["pest", "disease", "பூச்சி", "நோய்", "மருந்து"]):
        # Pest and disease management
        pests = info.get("pests_and_diseases", {})
        p_list = list(pests.values())
        first_pest = p_list[0] if p_list else {}

        spoken_ta = (
            f"{crop_ta} பயிரில் முக்கிய நோய்/பூச்சி: {first_pest.get('name_ta', '')}. "
            f"அறிகுறி: {first_pest.get('symptoms_ta', '')} "
            f"இயற்கை தீர்வு: {first_pest.get('organic_remedy_ta', '')} "
            f"வேதியியல் தீர்வு: {first_pest.get('chemical_remedy_ta', '')}"
        )
        spoken_en = (
            f"Major pest in {crop_en}: {first_pest.get('name_ta', '')}. "
            f"Recommended treatment: {first_pest.get('remedy_en', '')}"
        )

        return {
            "card_title": f"பயிர் பாதுகாப்பு (Pest & Disease: {crop_en})",
            "card_badge": "TNAU CROP PROTECTION",
            "card_data": {
                "crop": crop_en,
                "crop_ta": crop_ta,
                "topic": "Pest & Disease Management",
                "pests": [
                    {
                        "name": p.get("name_ta"),
                        "symptoms": p.get("symptoms_ta"),
                        "organic_solution": p.get("organic_remedy_ta"),
                        "chemical_solution": p.get("chemical_remedy_ta"),
                        "en_remedy": p.get("remedy_en"),
                    }
                    for p in p_list
                ],
            },
            "spoken_text_ta": spoken_ta,
            "spoken_text_en": spoken_en,
        }

    elif any(k in top for k in ["season", "sowing", "பட்டம்", "விதைப்பு"]):
        spoken_ta = f"{crop_ta} பயிருக்கான ஏற்ற பட்டங்கள்: {info['seasons_ta']}"
        spoken_en = f"Optimal sowing seasons for {crop_en}: {info['seasons_en']}"

        return {
            "card_title": f"விதைப்பு பட்டம் (Sowing Seasons: {crop_en})",
            "card_badge": "AGRONOMY GUIDE",
            "card_data": {
                "crop": crop_en,
                "crop_ta": crop_ta,
                "topic": "Sowing Seasons",
                "seasons_ta": info["seasons_ta"],
                "seasons_en": info["seasons_en"],
            },
            "spoken_text_ta": spoken_ta,
            "spoken_text_en": spoken_en,
        }

    else:
        # General agronomic overview
        spoken_ta = (
            f"{crop_ta} சாகுபடி வழிகாட்டி: ஏற்ற பட்டங்கள் {info['seasons_ta']} "
            f"நீர் மேலாண்மை: {info['irrigation_ta']}"
        )
        spoken_en = (
            f"{crop_en} Cultivation Guide: Seasons {info['seasons_en']} "
            f"Irrigation: {info['irrigation_en']}"
        )

        return {
            "card_title": f"சாகுபடி வழிகாட்டி (Cultivation Guide: {crop_en})",
            "card_badge": "AGRONOMY GUIDE",
            "card_data": {
                "crop": crop_en,
                "crop_ta": crop_ta,
                "topic": "Cultivation Guide",
                "seasons_ta": info["seasons_ta"],
                "seasons_en": info["seasons_en"],
                "irrigation_ta": info["irrigation_ta"],
                "irrigation_en": info["irrigation_en"],
            },
            "spoken_text_ta": spoken_ta,
            "spoken_text_en": spoken_en,
        }


from ..rag import get_source_grounded_advisory, normalize_growth_stage


async def get_crop_advisory(
    crop: str,
    location: str,
    growth_stage: str,
    query: str = "",
) -> Dict[str, Any]:
    """Execute source-grounded crop advisory using SQLite FTS5 RAG against TNAU knowledge base."""
    normalized_stage = normalize_growth_stage(growth_stage) or growth_stage
    res = await get_source_grounded_advisory(
        query=query,
        crop=crop,
        location=location,
        growth_stage=normalized_stage,
        language="ta",
    )
    return res


# Register crop advisory RAG tool
registry.register(
    name="get_crop_advisory",
    category="crop",
    description="Retrieve source-grounded crop advisory from verified TNAU database using local RAG. Requires crop, location/district, and crop growth stage. Never invents diagnoses or chemical dosages.",
    parameters=[
        ParameterSchema(
            name="crop",
            type="string",
            description="Crop name (paddy, tomato, turmeric, banana, cotton, onion)",
            required=True,
            clarification_prompt_ta="எந்த பயிரைப் பற்றி கேட்கிறீர்கள்? (நெல், தக்காளி, மஞ்சள், வாழை, பருத்தி, வெங்காயம்)",
            clarification_prompt_en="Which crop is this regarding? (paddy, tomato, turmeric, banana, cotton, onion)",
        ),
        ParameterSchema(
            name="location",
            type="string",
            description="District or town in Tamil Nadu (e.g. Thanjavur, Madurai, Coimbatore, Trichy, Erode, Salem)",
            required=True,
            clarification_prompt_ta="உங்கள் ஊர் அல்லது மாவட்டம் எது? (எ.கா. தஞ்சாவூர், மதுரை, திருச்சி, கோவை)",
            clarification_prompt_en="Which district or location is your farm in? (e.g. Thanjavur, Madurai, Coimbatore, Trichy)",
        ),
        ParameterSchema(
            name="growth_stage",
            type="string",
            description="Crop growth stage: nursery (நாற்று), vegetative/tillering (வளர்ச்சி/தூர்), flowering (பூக்கும் பருவம்), fruiting/milking (காய்/கதிர் பருவம்)",
            required=True,
            clarification_prompt_ta="பயிர் இப்போது எந்த பருவத்தில் உள்ளது? (நாற்று, தூர் கட்டுதல்/வளர்ச்சி பருவம், பூக்கும் பருவம், அல்லது காய்/கதிர் பருவம்?)",
            clarification_prompt_en="What growth stage is the crop in? (Nursery, Vegetative/Tillering, Flowering, or Fruiting?)",
        ),
        ParameterSchema(
            name="query",
            type="string",
            description="Symptoms or pest/disease query description (e.g. yellow leaves, leaf curl, blast, caterpillar)",
            required=False,
            default="",
        ),
    ],
    handler=get_crop_advisory,
    ui_card_type="crop_advisory_rag",
    requires_confirmation=False,
)

registry.register(
    name="get_crop_info",
    category="crop",
    description="Retrieve agronomic guidelines, pest/disease remedies, sowing seasons (pattam), and irrigation methods for Tamil Nadu crops.",
    parameters=[
        ParameterSchema(
            name="crop",
            type="string",
            description="Crop name (paddy, tomato, turmeric, sugarcane, etc.)",
            required=True,
            clarification_prompt_ta="எந்த பயிரைப் பற்றி தகவல் அறிய வேண்டும்? (நெல், தக்காளி, மஞ்சள்)",
            clarification_prompt_en="Which crop do you need agronomic information for? (paddy, tomato, turmeric)",
        ),
        ParameterSchema(
            name="topic",
            type="string",
            description="Agronomic topic: 'pest_disease' (பூச்சி/நோய்), 'sowing_season' (விதைப்பு பட்டம்), 'irrigation' (பாசனம்), or 'general'",
            required=False,
            default="general",
        ),
    ],
    handler=get_crop_info,
    ui_card_type="crop_info",
    requires_confirmation=False,
)
