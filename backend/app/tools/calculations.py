import logging
from typing import Dict, Any, Optional
from .registry import registry, ParameterSchema, ToolExecutionResult

logger = logging.getLogger("vivasayi.tools.calculations")

# Agronomic recommendations based on Tamil Nadu Agricultural University (TNAU) Agritech Portal
# Values represent kg per acre for standard cultivation
TNAU_FERTILIZER_DATABASE = {
    "paddy": {
        "name_ta": "நெல்",
        "name_en": "Paddy / Rice",
        "urea_kg": 65,      # Nitrogen source (split application)
        "dap_kg": 50,       # Phosphorus source (basal)
        "mop_kg": 35,       # Potash source (split)
        "zinc_sulphate": 10,# Micro-nutrient
        "split_schedule_ta": "அடி உரமாக: DAP 50 கிலோ + MOP 15 கிலோ. தூர் கட்டும் போது: யூரியா 35 கிலோ. கதிர் வரும் போது: யூரியா 30 கிலோ + MOP 20 கிலோ.",
        "split_schedule_en": "Basal: DAP 50 kg + MOP 15 kg. Tillering stage: Urea 35 kg. Panicle stage: Urea 30 kg + MOP 20 kg.",
        "yield_per_acre_bags": 25, # 75kg bags
        "water_liters_day": 25000,
    },
    "tomato": {
        "name_ta": "தக்காளி",
        "name_en": "Tomato",
        "urea_kg": 75,
        "dap_kg": 85,
        "mop_kg": 50,
        "split_schedule_ta": "அடி உரமாக: DAP 85 கிலோ + MOP 25 கிலோ. நட்ட 30-ம் நாள்: யூரியா 40 கிலோ. 60-ம் நாள்: யூரியா 35 கிலோ + MOP 25 கிலோ.",
        "split_schedule_en": "Basal: DAP 85 kg + MOP 25 kg. 30 Days after planting: Urea 40 kg. 60 Days: Urea 35 kg + MOP 25 kg.",
        "yield_per_acre_tons": 10.0,
        "water_liters_day": 18000,
    },
    "turmeric": {
        "name_ta": "மஞ்சள்",
        "name_en": "Turmeric",
        "urea_kg": 110,
        "dap_kg": 60,
        "mop_kg": 90,
        "split_schedule_ta": "அடி உரமாக: DAP 60 கிலோ + வேப்பம் புண்ணாக்கு 100 கிலோ. 30, 60, 90 மற்றும் 120-ம் நாட்களில் யூரியா மற்றும் பொட்டாஷ் பிரித்து இடவும்.",
        "split_schedule_en": "Basal: DAP 60 kg + Neem cake 100 kg. Top-dress Urea and Potash equally at 30, 60, 90 and 120 days.",
        "yield_per_acre_tons": 8.0,
        "water_liters_day": 22000,
    },
    "sugarcane": {
        "name_ta": "கரும்பு",
        "name_en": "Sugarcane",
        "urea_kg": 240,
        "dap_kg": 120,
        "mop_kg": 110,
        "split_schedule_ta": "அடி உரமாக: DAP 120 கிலோ. நட்ட 30, 60, 90-ம் நாட்களில் யூரியா மற்றும் பொட்டாஷ் பிரித்து இட்டு மண் அணைக்கவும்.",
        "split_schedule_en": "Basal: DAP 120 kg. Split Urea and Potash equally at 30, 60, 90 days during earthing up.",
        "yield_per_acre_tons": 45.0,
        "water_liters_day": 35000,
    },
    "cotton": {
        "name_ta": "பருத்தி",
        "name_en": "Cotton",
        "urea_kg": 80,
        "dap_kg": 45,
        "mop_kg": 40,
        "split_schedule_ta": "அடி உரமாக: DAP 45 கிலோ. நட்ட 45-ம் நாள் பூக்கும் போது: யூரியா 40 கிலோ. 65-ம் நாள் காய் பிடிக்கும் போது: யூரியா 40 கிலோ + MOP 40 கிலோ.",
        "split_schedule_en": "Basal: DAP 45 kg. 45 days at flowering: Urea 40 kg. 65 days at boll formation: Urea 40 kg + MOP 40 kg.",
        "yield_per_acre_quintals": 8.0,
        "water_liters_day": 15000,
    },
    "banana": {
        "name_ta": "வாழை",
        "name_en": "Banana",
        "urea_kg": 200,
        "dap_kg": 90,
        "mop_kg": 250,
        "split_schedule_ta": "நட்ட 3, 5, 7 மற்றும் 9-ம் மாதங்களில் யூரியா மற்றும் பொட்டாஷ் பிரித்து இட வேண்டும். வாழைக்கு பொட்டாஷ் மிக முக்கியம்.",
        "split_schedule_en": "Split Urea and MOP equally at 3rd, 5th, 7th and 9th months. Potash is critical for bunch weight.",
        "yield_per_acre_bunches": 1000,
        "water_liters_day": 30000,
    },
    "onion": {
        "name_ta": "வெங்காயம்",
        "name_en": "Onion",
        "urea_kg": 50,
        "dap_kg": 65,
        "mop_kg": 35,
        "split_schedule_ta": "அடி உரமாக: DAP 65 கிலோ + MOP 35 கிலோ. நட்ட 30-ம் நாள்: யூரியா 50 கிலோ.",
        "split_schedule_en": "Basal: DAP 65 kg + MOP 35 kg. 30 days after transplanting: Urea 50 kg.",
        "yield_per_acre_tons": 6.5,
        "water_liters_day": 14000,
    },
}


def _normalize_crop_name(crop: str) -> Optional[str]:
    if not crop:
        return None
    c = crop.lower().strip()
    if any(k in c for k in ["paddy", "rice", "நெல்", "அரிசி"]):
        return "paddy"
    if any(k in c for k in ["tomato", "தக்காளி"]):
        return "tomato"
    if any(k in c for k in ["turmeric", "மஞ்சள்"]):
        return "turmeric"
    if any(k in c for k in ["sugarcane", "கரும்பு"]):
        return "sugarcane"
    if any(k in c for k in ["cotton", "பருத்தி"]):
        return "cotton"
    if any(k in c for k in ["banana", "வாழை"]):
        return "banana"
    if any(k in c for k in ["onion", "வெங்காயம்"]):
        return "onion"
    return None


def _validate_calc_inputs(tool_name: str, crop: str, acreage: float) -> Optional[ToolExecutionResult]:
    crop_key = _normalize_crop_name(crop)
    if not crop_key:
        supported = ", ".join(TNAU_FERTILIZER_DATABASE.keys())
        return ToolExecutionResult(
            tool_name=tool_name,
            category="calculation",
            success=False,
            status="needs_clarification",
            error=f"Unsupported crop for calculation: {crop}",
            spoken_text_ta=f"'{crop}' பயிருக்கு TNAU கணக்கீட்டுத் தரவு இன்னும் சேர்க்கப்படவில்லை. நெல், தக்காளி, மஞ்சள், கரும்பு, பருத்தி, வாழை, வெங்காயம் ஆகியவற்றுக்குக் கணக்கிடலாம்.",
            spoken_text_en=f"TNAU calculation standards are not available for '{crop}'. Supported crops: {supported}.",
            ui_card={
                "type": "clarification",
                "title": "பயிர் விவரம் தேவை (Unsupported Crop)",
                "badge": "CALCULATION",
                "data": {"missing_parameter": "crop", "prompt": f"Supported crops: {supported}"},
            },
        )
    if acreage is None or float(acreage) <= 0:
        return ToolExecutionResult(
            tool_name=tool_name,
            category="calculation",
            success=False,
            status="needs_clarification",
            error="Invalid acreage <= 0",
            spoken_text_ta="நிலத்தின் அளவு பூஜ்ஜியத்தை விட அதிகமாக (எ.கா. 1 அல்லது 2.5 ஏக்கர்) இருக்க வேண்டும்.",
            spoken_text_en="Please specify a valid farm acreage greater than zero.",
            ui_card={
                "type": "clarification",
                "title": "ஏக்கர் அளவு தேவை (Valid Acreage Required)",
                "badge": "CALCULATION",
                "data": {"missing_parameter": "acreage", "prompt": "Please specify a positive acreage (> 0)."},
            },
        )
    return None


def calculate_fertilizer(crop: str, acreage: float, soil_type: str = "normal") -> Any:
    """Calculate TNAU recommended fertilizer dosages for given crop and acreage."""
    invalid = _validate_calc_inputs("calculate_fertilizer", crop, acreage)
    if invalid:
        return invalid
    crop_key = _normalize_crop_name(crop)
    info = TNAU_FERTILIZER_DATABASE[crop_key]

    total_urea = round(info["urea_kg"] * acreage, 1)
    total_dap = round(info["dap_kg"] * acreage, 1)
    total_mop = round(info["mop_kg"] * acreage, 1)

    crop_name_ta = info["name_ta"]
    crop_name_en = info["name_en"]

    spoken_ta = (
        f"{acreage} ஏக்கர் {crop_name_ta} பயிருக்கு பரிந்துரைக்கப்படும் உரம்: "
        f"யூரியா {int(total_urea)} கிலோ, DAP {int(total_dap)} கிலோ, பொட்டாஷ் {int(total_mop)} கிலோ. "
        f"அடி உரமாக DAP முழுவதையும், யூரியாவை பிரித்தும் இடவும்."
    )
    spoken_en = (
        f"For {acreage} acres of {crop_name_en}, recommended dosage is: "
        f"Urea {int(total_urea)} kg, DAP {int(total_dap)} kg, and Potash (MOP) {int(total_mop)} kg."
    )

    return {
        "card_title": f"உர பரிந்துரை (Fertilizer Dosage: {crop_name_en})",
        "card_badge": "TNAU STANDARD",
        "card_data": {
            "crop": crop_name_en,
            "crop_ta": crop_name_ta,
            "acreage": acreage,
            "urea_kg": total_urea,
            "dap_kg": total_dap,
            "mop_kg": total_mop,
            "schedule_ta": info["split_schedule_ta"],
            "schedule_en": info["split_schedule_en"],
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
    }


def calculate_yield_estimate(crop: str, acreage: float, farming_type: str = "conventional") -> Any:
    """Estimate expected harvest yield for crop and acreage."""
    invalid = _validate_calc_inputs("calculate_yield_estimate", crop, acreage)
    if invalid:
        return invalid
    crop_key = _normalize_crop_name(crop)
    info = TNAU_FERTILIZER_DATABASE[crop_key]

    crop_name_ta = info["name_ta"]
    crop_name_en = info["name_en"]

    yield_desc_en = ""
    yield_desc_ta = ""

    if "yield_per_acre_bags" in info:
        total_bags = int(info["yield_per_acre_bags"] * acreage)
        yield_desc_ta = f"தோராயமாக {total_bags} மூட்டைகள் (ஒரு ஏக்கருக்கு 25 மூட்டை வீதம்)"
        yield_desc_en = f"Approx {total_bags} bags (75kg bags)"
    elif "yield_per_acre_tons" in info:
        total_tons = round(info["yield_per_acre_tons"] * acreage, 1)
        yield_desc_ta = f"தோராயமாக {total_tons} டன்கள்"
        yield_desc_en = f"Approx {total_tons} tons"
    elif "yield_per_acre_quintals" in info:
        total_quintals = round(info["yield_per_acre_quintals"] * acreage, 1)
        yield_desc_ta = f"தோராயமாக {total_quintals} குவிண்டால்"
        yield_desc_en = f"Approx {total_quintals} quintals"
    elif "yield_per_acre_bunches" in info:
        total_bunches = int(info["yield_per_acre_bunches"] * acreage)
        yield_desc_ta = f"தோராயமாக {total_bunches} தார்கள்"
        yield_desc_en = f"Approx {total_bunches} bunches"

    spoken_ta = f"{acreage} ஏக்கர் {crop_name_ta} பயிரில் எதிர்பார்க்கப்படும் விளைச்சல் {yield_desc_ta}."
    spoken_en = f"For {acreage} acres of {crop_name_en}, estimated yield is {yield_desc_en}."

    return {
        "card_title": f"விளைச்சல் மதிப்பீடு (Yield Estimate: {crop_name_en})",
        "card_badge": "YIELD CALCULATOR",
        "card_data": {
            "crop": crop_name_en,
            "crop_ta": crop_name_ta,
            "acreage": acreage,
            "farming_type": farming_type,
            "estimate_ta": yield_desc_ta,
            "estimate_en": yield_desc_en,
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
    }


def calculate_water_requirement(crop: str, acreage: float, pump_hp: int = 5) -> Any:
    """Calculate daily irrigation water requirement and required pumping hours."""
    invalid = _validate_calc_inputs("calculate_water_requirement", crop, acreage)
    if invalid:
        return invalid
    crop_key = _normalize_crop_name(crop)
    info = TNAU_FERTILIZER_DATABASE[crop_key]
    pump_hp = max(1, int(pump_hp or 5))

    daily_liters = info.get("water_liters_day", 20000) * acreage
    # 5HP pump yields ~ 25,000 to 30,000 liters per hour
    pump_flow_per_hr = max(10000, pump_hp * 6000)
    pumping_hours = round(daily_liters / pump_flow_per_hr, 1)

    crop_name_ta = info["name_ta"]
    crop_name_en = info["name_en"]

    spoken_ta = f"{acreage} ஏக்கர் {crop_name_ta} பயிருக்கு நாள் ஒன்றுக்கு சுமார் {int(daily_liters):,} லிட்டர் தண்ணீர் தேவைப்படும். {pump_hp} குதிரைத்திறன் மோட்டாரில் சுமார் {pumping_hours} மணி நேரம் பாசனம் தேவை."
    spoken_en = f"For {acreage} acres of {crop_name_en}, daily requirement is {int(daily_liters):,} liters, requiring about {pumping_hours} hours of pumping with a {pump_hp} HP motor."

    return {
        "card_title": f"பாசன நீர் தேவை (Water Requirement: {crop_name_en})",
        "card_badge": "IRRIGATION CALCULATOR",
        "card_data": {
            "crop": crop_name_en,
            "crop_ta": crop_name_ta,
            "acreage": acreage,
            "daily_liters": daily_liters,
            "pump_hp": pump_hp,
            "pumping_hours": pumping_hours,
        },
        "spoken_text_ta": spoken_ta,
        "spoken_text_en": spoken_en,
    }


# Register tools
registry.register(
    name="calculate_fertilizer",
    category="calculation",
    description="Calculate TNAU recommended NPK fertilizer (Urea, DAP, MOP/Potash) dosages for a crop and acreage.",
    parameters=[
        ParameterSchema(
            name="crop",
            type="string",
            description="Crop name (paddy, tomato, turmeric, sugarcane, cotton, banana, onion)",
            required=True,
            clarification_prompt_ta="எந்த பயிருக்கு உரம் கணக்கிட வேண்டும்? (நெல், தக்காளி, மஞ்சள், கரும்பு, பருத்தி, வாழை)",
            clarification_prompt_en="Which crop would you like fertilizer calculation for? (paddy, tomato, turmeric, sugarcane, cotton, banana)",
        ),
        ParameterSchema(
            name="acreage",
            type="number",
            description="Farm field size in acres (e.g. 1.0, 2.5, 0.5)",
            required=True,
            clarification_prompt_ta="எத்தனை ஏக்கர் நிலம் என்று சொல்லுங்கள்.",
            clarification_prompt_en="Please specify the acreage (number of acres).",
        ),
        ParameterSchema(
            name="soil_type",
            type="string",
            description="Soil type: normal, sandy, clay, black",
            required=False,
            default="normal",
        ),
    ],
    handler=calculate_fertilizer,
    ui_card_type="fertilizer_calc",
    requires_confirmation=False,
)

registry.register(
    name="calculate_yield_estimate",
    category="calculation",
    description="Estimate expected crop harvest yield in bags, quintals or tons for a given acreage.",
    parameters=[
        ParameterSchema(
            name="crop",
            type="string",
            description="Crop name (paddy, tomato, turmeric, sugarcane, cotton, banana, onion)",
            required=True,
            clarification_prompt_ta="எந்த பயிரின் விளைச்சல் கணக்கிட வேண்டும்?",
            clarification_prompt_en="Which crop would you like yield estimation for?",
        ),
        ParameterSchema(
            name="acreage",
            type="number",
            description="Farm area in acres",
            required=True,
            clarification_prompt_ta="எத்தனை ஏக்கர் என்று சொல்லுங்கள்.",
            clarification_prompt_en="Please specify the number of acres.",
        ),
    ],
    handler=calculate_yield_estimate,
    ui_card_type="yield_calc",
    requires_confirmation=False,
)

registry.register(
    name="calculate_water_requirement",
    category="calculation",
    description="Calculate daily water and pump running hours needed for crop irrigation.",
    parameters=[
        ParameterSchema(
            name="crop",
            type="string",
            description="Crop name (paddy, tomato, banana, sugarcane, etc.)",
            required=True,
            clarification_prompt_ta="எந்த பயிருக்கு பாசன நீர் கணக்கிட வேண்டும்?",
            clarification_prompt_en="Which crop do you want irrigation calculation for?",
        ),
        ParameterSchema(
            name="acreage",
            type="number",
            description="Number of acres",
            required=True,
            clarification_prompt_ta="எத்தனை ஏக்கர் என்று சொல்லுங்கள்.",
            clarification_prompt_en="Please specify the acreage.",
        ),
        ParameterSchema(
            name="pump_hp",
            type="integer",
            description="Motor pump horse power (default: 5 HP)",
            required=False,
            default=5,
        ),
    ],
    handler=calculate_water_requirement,
    ui_card_type="water_calc",
    requires_confirmation=False,
)
