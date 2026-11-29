"""Offline farming knowledge base. Used when Gemini is unavailable so the assistant still answers."""
from __future__ import annotations

import re

from crop_model import CROPS
from insurance_data import (CLAIM_TIPS, CLAIM_TYPES, DOCUMENTS, ELIGIBILITY, FAQS, HELPLINE, PORTAL,
                            PREMIUM_RATES, REPORT_WINDOW_HOURS)
from leaf_model import GUIDANCE

CROP_ALIASES = {"paddy": "rice", "arhar": "pigeonpea", "tur": "pigeonpea", "toor": "pigeonpea", "peanut": "groundnut",
                "corn": "maize", "gram": "chickpea", "bengal gram": "chickpea", "green gram": "mungbean",
                "moong": "mungbean", "urad": "blackgram", "black gram": "blackgram", "jawar": "jowar",
                "sorghum": "jowar", "pearl millet": "bajra", "finger millet": "ragi", "grape": "grapes",
                "banana": "banana", "cane": "sugarcane", "sarson": "mustard"}

TOPICS: list[tuple[tuple[str, ...], str]] = [
    (("fertili", "urea", "dap", "npk", "nutrient", "manure", "compost", "fym"),
     "**Fertilizer basics**\n- Do a soil test first; apply nitrogen in 2-3 splits rather than all at once.\n"
     "- Phosphorus (DAP / SSP) goes in at sowing; potassium (MOP) helps fruit, grain filling and disease resistance.\n"
     "- Add farmyard manure or compost (about 5-10 tonnes/ha) to improve soil structure.\n"
     "- Too much nitrogen gives soft, disease-prone growth. Follow product labels and local recommendations."),
    (("irrigat", "water", "drip", "sprinkler", "drought", "dry spell", "moisture"),
     "**Irrigation tips**\n- Water at the critical stages: crown-root initiation, flowering and grain / fruit filling.\n"
     "- Irrigate early morning or evening; avoid waterlogging, which causes root rot.\n"
     "- Drip irrigation and mulching can save 30-50% water for vegetables and orchards.\n"
     "- During a dry spell, give a protective irrigation at flowering before anything else."),
    (("pest", "insect", "aphid", "whitefly", "bollworm", "mite", "thrips", "caterpillar", "borer", "neem"),
     "**Pest management**\n- Scout the field twice a week; look under leaves.\n"
     "- Start with low-risk steps: yellow sticky traps, pheromone traps, neem oil (5 ml/L) and removing infested leaves.\n"
     "- Spray chemicals only when pest counts cross the local threshold; rotate products and follow the label.\n"
     "- If the problem is spreading fast, contact your Krishi Vigyan Kendra or agriculture officer."),
    (("soil", "ph", "salin", "acidic", "alkaline", "lime", "gypsum"),
     "**Soil health**\n- Test soil every 2-3 years (nutrients, pH and organic carbon). Many districts offer a free Soil Health Card.\n"
     "- Acidic soil (pH below 6) responds to lime; alkaline or sodic soil to gypsum and organic matter.\n"
     "- Crop rotation with pulses restores nitrogen."),
    (("kharif", "rabi", "zaid", "season", "sowing time", "when to sow"),
     "**Crop seasons in India**\n- **Kharif** (June-October, monsoon): rice, maize, cotton, soybean, bajra, groundnut, pigeonpea.\n"
     "- **Rabi** (October-March, winter): wheat, barley, mustard, chickpea, lentil, potato.\n"
     "- **Zaid** (March-June, summer): mungbean, watermelon, cucumber, fodder crops.\n"
     "Use the Crop Planner tab to see which crops suit your weather and soil."),
    (("weather", "rain", "forecast", "temperature", "humidity", "heat", "frost"),
     "**Weather and crops**\n- Use the Crop Planner tab: it reads live temperature, humidity and 30-day rainfall for your town.\n"
     "- Heavy rain: drain fields and delay fertilizer or spraying. Heat waves: irrigate lightly in the evening and mulch.\n"
     "- Cold spells: light irrigation and smoke / cover for vegetables help against frost."),
    (("organic", "natural farming", "jeevamrut", "vermi"),
     "**Organic and natural farming**\n- Build soil with compost, vermicompost, green manure (dhaincha, sunhemp) and mulch.\n"
     "- Jeevamrut and Beejamrut are low-cost microbial boosters used in natural farming.\n"
     "- Use neem-based sprays and trap crops for pests."),
    (("storage", "post harvest", "post-harvest", "drying", "moisture content", "godown"),
     "**Storage tips**\n- Dry grain to safe moisture (about 12-14% for cereals, 8-9% for oilseeds) before storing.\n"
     "- Use clean, dry, rodent-proof bins; keep bags off the floor; check for insects monthly."),
    (("price", "mandi", "msp", "market", "sell"),
     "**Prices and markets**\n- I cannot see live prices offline. Check your state mandi board, Agmarknet or the eNAM app for today's rates.\n"
     "- MSP (minimum support price) is announced by the Government for major crops each season."),
    (("tractor", "harvester", "rent", "rental", "equipment", "sprayer", "machinery", "hire", "booking"),
     "**Renting equipment in AgriVision**\n- Open **Equipment Rental** from the sidebar. Filter by type, town and price, then press *Request booking*.\n"
     "- Own a machine? Use *List my equipment* to earn from it. You approve or decline requests under *Requests for my equipment*.\n"
     "- Always inspect the machine, agree on fuel, operator and deposit in advance, and pay only after meeting. AgriVision does not process payments."),
    (("community", "post", "forum", "share my problem", "ask other farmers"),
     "**Farmer Community**\n- Open **Farmer Community** to post a crop problem with up to 3 photos, reply to others and mark answers as helpful.\n"
     "- Mark your post as solved once you find the fix so others can learn from it."),
    (("scan", "leaf photo", "upload leaf", "leaf doctor", "diagnos"),
     "**Leaf Doctor**\n- Pick your crop, then upload one clear, well-lit leaf photo (no hands or soil in the frame).\n"
     "- You get the likely condition, treatment and a fertilizer suggestion. It is decision support, not a lab diagnosis."),
]


def _has(text: str, key: str) -> bool:
    """Match at a word start (so 'fertili' finds 'fertilizer'); short keys must be whole words ('ph' != 'aphids')."""
    pattern = r"\b" + re.escape(key) + (r"\b" if len(key) <= 3 else "")
    return re.search(pattern, text) is not None


def _find_crops(text: str) -> list[str]:
    found: list[str] = []
    for name in [*CROP_ALIASES, *CROPS]:
        crop = CROP_ALIASES.get(name, name)
        if crop not in found and re.search(r"\b" + re.escape(name) + r"s?\b", text):
            found.append(crop)
    return found


def _crop_card(crop: str) -> str:
    info = CROPS[crop]
    rng = info["ranges"]
    return (f"**{crop.title()}** {info['icon']}\n- Season: {' / '.join(info['seasons'])}\n"
            f"- Suitable soils: {', '.join(info['soils'])}\n"
            f"- Temperature {rng[3][0]:g}-{rng[3][1]:g} °C, soil pH {rng[5][0]:g}-{rng[5][1]:g}, "
            f"rainfall about {rng[6][0]:g}-{rng[6][1]:g} mm per month\n- Fertilizer: {info['fertilizer']}")


def _insurance_answer(q: str) -> str | None:
    keys = ("insur", "pmfby", "fasal bima", "claim", "premium", "crop loss", "compensation")
    if not any(_has(q, k) for k in keys):
        return None
    parts: list[str] = []
    if any(_has(q, k) for k in ("document", "papers", "required", "need to apply")):
        parts.append("**Documents usually needed**\n" + "\n".join(f"- {n}: {d}" for n, d in DOCUMENTS))
    if any(_has(q, k) for k in ("claim", "loss", "damage", "compensation", "report", "hail", "flood")):
        first = CLAIM_TYPES[0]
        parts.append(f"**Claiming for crop loss**\n- Report within {REPORT_WINDOW_HOURS} hours: Crop Insurance app, helpline {HELPLINE}, "
                     "your bank, the insurance company or the agriculture office.\n"
                     + "\n".join(f"- {s}" for s in first["steps"][1:3]) + "\n- " + CLAIM_TIPS[0])
    if any(_has(q, k) for k in ("eligib", "who can", "qualify", "tenant", "sharecrop")):
        parts.append("**Who can insure**\n" + "\n".join(f"- {e}" for e in ELIGIBILITY[:4]))
    if any(_has(q, k) for k in ("premium", "cost", "pay", "how much")):
        parts.append("**Farmer's premium (maximum)**\n" + "\n".join(f"- {k}: {v:g}% of sum insured" for k, v in PREMIUM_RATES.items()))
    if not parts:
        question, answer = FAQS[0]
        parts.append(f"**Crop insurance (PMFBY)**\n- {answer}\n- Open the **Crop Insurance** page for eligibility, documents, "
                     f"application steps and claims. Helpline {HELPLINE}; portal {PORTAL}.")
    return "\n\n".join(parts)


def local_answer(question: str, scan: str | None = None) -> str:
    q = (question or "").lower()
    sections: list[str] = []

    insurance = _insurance_answer(q)
    if insurance:
        sections.append(insurance)

    for crop in _find_crops(q)[:2]:
        sections.append(_crop_card(crop))

    for disease, (treat, fert) in GUIDANCE.items():
        if _has(q, disease.lower()) and disease != "Healthy":
            sections.append(f"**{disease}**\n- Treatment: {treat}\n- Fertilizer: {fert}")

    if not insurance:
        scored = []
        for keys, text in TOPICS:
            score = sum(1 for k in keys if _has(q, k))
            if score:
                scored.append((score, text))
        scored.sort(key=lambda s: -s[0])
        sections.extend(text for _, text in scored[:2])

    if scan and any(_has(q, w) for w in ("my leaf", "my scan", "last scan", "my crop", "this leaf", "result")):
        sections.insert(0, f"**Your latest leaf scan:** {scan}")

    if not sections:
        return ("I can help with crops, diseases, fertilizer, irrigation, pests, soil, seasons, crop insurance, "
                "equipment rental and the farmer community. Try asking, for example:\n"
                "- *Which fertilizer for tomato?*\n- *How do I claim crop insurance?*\n- *How to control aphids?*")
    return "\n\n".join(sections) + "\n\n_Offline answer. Connect a Gemini API key for fuller answers and photo analysis._"
