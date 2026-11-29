"""Crop insurance knowledge for the Insurance Assistant (India: PMFBY and weather-based schemes).

This is general information. Crops covered, sum insured, premium, cut-off dates and even whether a state is
running the scheme in a given season are notified locally. Always confirm on pmfby.gov.in, with helpline 14447
or with your district agriculture officer.
"""
from __future__ import annotations

HELPLINE = "14447"
PORTAL = "pmfby.gov.in"
REPORT_WINDOW_HOURS = 72

PREMIUM_RATES = {
    "Kharif food grains & oilseeds": 2.0,
    "Rabi food grains & oilseeds": 1.5,
    "Annual commercial / horticultural crops": 5.0,
}

SCHEMES = [
    {
        "name": "PMFBY: Pradhan Mantri Fasal Bima Yojana",
        "summary": "Yield-loss cover from sowing to harvest against non-preventable natural risks. "
                   "The farmer pays a small capped share; the Centre and State share the rest of the premium.",
        "covers": [
            "Drought, dry spell, flood, inundation, landslide",
            "Pests and diseases (widespread)",
            "Hailstorm, cyclone, storm, natural fire / lightning",
            "Prevented sowing or planting because of deficient rain or adverse conditions",
            "Localised calamities (hailstorm, landslide, inundation, cloud burst, natural fire) on an individual-farm basis",
            "Post-harvest losses for a short period after harvest (typically up to 14 days) for crops drying in the field "
            "from cyclone, cyclonic or unseasonal rain",
        ],
        "not_covered": ["War, nuclear risk, malicious damage, theft, grazing by animals", "Preventable or avoidable risks"],
    },
    {
        "name": "RWBCIS: Restructured Weather Based Crop Insurance Scheme",
        "summary": "Pays when a weather index (rainfall, temperature, humidity, wind) at the reference weather station "
                   "crosses a threshold. No individual field survey is needed, so payouts can be quicker.",
        "covers": ["Deficit or excess rainfall", "Heat, frost, humidity or wind deviations (crop-specific triggers)"],
        "not_covered": ["Losses that are not captured by the weather index at your reference station"],
    },
]

ELIGIBILITY = [
    "Any farmer growing a notified crop in a notified area (insurance unit) that season, including sharecroppers and tenant farmers.",
    "Non-loanee farmers can enrol voluntarily; farmers with a crop loan or Kisan Credit Card are usually enrolled through the bank (check your bank's opt-out rules).",
    "The crop and village / gram panchayat must be on your state's notified list for that season. Not every crop is notified everywhere.",
    "You must enrol before the cut-off date. Generally about 31 July for Kharif and 31 December for Rabi, but dates are set by crop calendar and vary by state.",
    "The insured area must match your land record or lease, and the crop must actually be sown (or about to be sown).",
    "You need an active bank account, normally linked with Aadhaar, so that any claim can be paid directly.",
    "Availability depends on your state: a few states have opted out for some seasons and later rejoined. Confirm that PMFBY is running in your state this season.",
]

DOCUMENTS = [
    ("Aadhaar card", "Identity proof; commonly required and used to link your bank account."),
    ("Bank passbook / account details", "Account number and IFSC. Claims are paid directly into this account."),
    ("Land record", "Record of rights, such as Pahani, 7/12 extract, Khasra or Khatauni, as used in your state."),
    ("Sowing certificate or self-declaration", "Confirms crop and area sown; some states need a village officer's certificate."),
    ("Passport-size photo and mobile number", "Used for the application and SMS confirmations."),
    ("Lease agreement or landowner's consent", "Only for tenant farmers and sharecroppers."),
    ("Loan / KCC details", "Only if you have a crop loan; the bank usually handles enrolment."),
    ("Premium payment receipt", "Keep it with your application or policy number."),
]

APPLICATION_STEPS = [
    "Check that PMFBY is running in your state this season and that your crop and village are notified (ask the Mandal / block agriculture officer or look on pmfby.gov.in).",
    "Note the cut-off date for your crop and district. Late applications can be rejected.",
    "Collect your documents: Aadhaar, bank passbook, land record, sowing declaration, photo, and a lease or consent if you are a tenant.",
    "Enrol through your bank branch, a Common Service Centre (CSC), the agriculture office, an authorised insurance agent, "
    "or yourself on pmfby.gov.in (Farmer Corner) or the Crop Insurance app.",
    "Declare the crop, area and sowing date accurately, and pay only your farmer share of the premium.",
    "Keep the acknowledgement and application / policy number, then check your policy status on the portal.",
]

CLAIM_TYPES = [
    {
        "name": "Localised calamity or post-harvest loss (individual claim)",
        "who": "You must report it yourself within 72 hours.",
        "steps": [
            f"Report the loss within {REPORT_WINDOW_HOURS} hours of the event: Crop Insurance app, Krishi Rakshak helpline {HELPLINE}, "
            "the insurance company's toll-free number, your bank, or the agriculture office.",
            "Give your policy or application number, crop, survey number, date and cause (hail, flood, landslide and so on), and the area affected.",
            "Take clear photos of the damaged field (geo-tagged through the app if possible) and keep them.",
            "A loss assessor / surveyor appointed by the insurer inspects the field and assesses the damage.",
            "The claim is calculated under the scheme rules and paid into your bank account.",
        ],
    },
    {
        "name": "Widespread yield loss (area-based claim)",
        "who": "Usually no individual claim form is needed.",
        "steps": [
            "Your village falls in an insurance unit. Crop-cutting experiments or technology-based estimates measure the actual yield for the unit.",
            "If the actual yield is below the threshold yield, all insured farmers in that unit are eligible.",
            "Claim = (threshold yield - actual yield) / threshold yield x sum insured.",
            "Payment is made to the bank accounts of insured farmers. Track it on the portal or call the helpline.",
        ],
    },
    {
        "name": "Prevented sowing / failed planting",
        "who": "Notified by the State when most farmers in an area could not sow because of adverse conditions.",
        "steps": [
            "Insure before the cut-off date. The State notifies the affected area.",
            "Eligible farmers typically receive a part of the sum insured (commonly up to 25%).",
        ],
    },
    {
        "name": "Mid-season adversity",
        "who": "Triggered by the State when widespread loss is expected during the season.",
        "steps": [
            "If notified, an on-account payment of part of the likely claim may be released before harvest.",
            "The balance is settled after final yield data.",
        ],
    },
]

CLAIM_TIPS = [
    "Report within 72 hours even if you are unsure of the damage. Missing the window is the most common reason claims fail.",
    "Keep the policy number, premium receipt, photos and any complaint reference together.",
    f"If a claim is delayed or rejected, file a grievance through the helpline {HELPLINE} or the {PORTAL} portal, "
    "or approach the district agriculture officer.",
    "Make sure your bank account is active and Aadhaar-linked so the payment is not stuck.",
]

FAQS = [
    ("How much premium do I pay?",
     "Your share is capped at 2% of the sum insured for Kharif food grains and oilseeds, 1.5% for Rabi food grains and oilseeds, "
     "and 5% for annual commercial or horticultural crops. The Centre and State pay the rest."),
    ("Is crop insurance compulsory?",
     "Enrolment is voluntary for farmers, including those with crop loans, though your bank may enrol loanee farmers unless you opt out in writing before the cut-off date."),
    ("What is the last date to enrol?",
     "It depends on crop and district. As a rule of thumb about 31 July for Kharif and 31 December for Rabi, but some states set earlier dates or extend them."),
    ("What is the sum insured?",
     "It is set per hectare for each crop by the State (usually linked to the cost of cultivation or scale of finance). Ask your bank or agriculture office."),
    ("Can tenant farmers insure their crops?",
     "Yes, usually with a lease agreement or the landowner's consent as per state rules."),
    ("How long does a claim take?",
     "Individual claims depend on survey and documents; area-based claims follow yield data after harvest. Track status on the portal or call the helpline."),
    ("My state is not offering PMFBY. What now?",
     "Ask your district agriculture officer about state-run schemes or the weather-based scheme, and check the portal at the start of each season."),
]


def farmer_premium(sum_insured_per_ha: float, area_ha: float, rate_percent: float) -> dict[str, float]:
    """Farmer's share of premium, capped by the scheme rates (rate_percent is the capped percentage)."""
    if sum_insured_per_ha < 0 or area_ha < 0 or rate_percent < 0:
        raise ValueError("Values cannot be negative.")
    total_si = sum_insured_per_ha * area_ha
    return {"sum_insured": round(total_si, 2), "premium": round(total_si * rate_percent / 100.0, 2)}


def check_eligibility(*, state_runs_pmfby: str, crop_notified: str, farmer_type: str, has_land_proof: bool,
                      has_bank_account: bool, has_aadhaar: bool, crop_sown_or_planned: bool,
                      before_cutoff: str) -> dict[str, object]:
    """Return {'verdict', 'blockers', 'todo'}. Yes/No/Not sure answers are plain strings."""
    blockers: list[str] = []
    todo: list[str] = []

    if state_runs_pmfby == "No":
        blockers.append("Your state is not running PMFBY this season. Ask the agriculture office about state or weather-based schemes.")
    elif state_runs_pmfby == "Not sure":
        todo.append("Confirm with your district agriculture officer or on pmfby.gov.in that PMFBY is running in your state this season.")

    if crop_notified == "No":
        blockers.append("Your crop is not notified for your village this season. Only notified crops can be insured.")
    elif crop_notified == "Not sure":
        todo.append("Ask the agriculture office or your bank whether your crop is notified for your village / insurance unit.")

    if not crop_sown_or_planned:
        blockers.append("Enrolment is for a crop you have sown or are about to sow.")

    if before_cutoff == "No":
        blockers.append("The enrolment cut-off date has passed. You may have to wait for the next season unless your state extended it.")
    elif before_cutoff == "Not sure":
        todo.append("Find out the cut-off date for your crop and district, usually about 31 July (Kharif) or 31 December (Rabi).")

    if farmer_type == "Tenant / sharecropper":
        todo.append("Get a lease agreement or the landowner's consent, as your state requires.")
    elif not has_land_proof:
        todo.append("Get your land record (Pahani / 7-12 / Khasra) ready.")

    if not has_bank_account:
        todo.append("Open a bank account. Claims are paid directly into it.")
    if not has_aadhaar:
        todo.append("Get an Aadhaar number and link it with your bank account.")

    if blockers:
        verdict = "Probably not eligible right now"
    elif todo:
        verdict = "Likely eligible after a few checks"
    else:
        verdict = "Likely eligible: you can apply"
    return {"verdict": verdict, "blockers": blockers, "todo": todo}
