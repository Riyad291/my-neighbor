"""Small, reviewed program catalog. Retrieval is NOT an eligibility decision.

Teammates can extend these entries without changing the agent or web routes.
Summaries intentionally omit changing income limits and application windows.
"""
import re

REVIEWED_ON = "2026-11-26"
BASE = "https://access.nyc.gov/programs/"
HRA = "https://a069-access.nyc.gov/accesshra/"

PROGRAMS = [
    dict(id="snap", name="SNAP", category="Food", icon="basket",
         description="Help paying for groceries through an EBT card.",
         keywords="food groceries grocery hungry hunger meals snap children family",
         source_url=BASE + "supplemental-nutrition-assistance-program-snap/",
         application_url=HRA, next_step="Review the SNAP application steps on ACCESS NYC, then apply through ACCESS HRA."),
    dict(id="cash_assistance", name="Cash Assistance", category="Cash & expenses", icon="wallet",
         description="Cash support that can help a household meet basic needs.",
         keywords="cash income bills expenses unemployed unemployment lost job rent family",
         source_url=BASE + "cash-assistance/", application_url=HRA,
         next_step="Review the required documents and start a Cash Assistance application through ACCESS HRA."),
    dict(id="one_shot_deal", name="One Shot Deal", category="Housing", icon="home",
         description="Emergency assistance for a financial crisis, including certain housing or utility emergencies. Some assistance may need to be repaid.",
         keywords="rent eviction evicted arrears behind housing emergency shutoff overdue lost job bills",
         source_url=BASE + "one-shot-deal/", application_url=HRA,
         next_step="Read the case-by-case requirements and repayment information, then request Emergency Assistance through ACCESS HRA."),
    dict(id="medicaid", name="Medicaid", category="Health", icon="heart",
         description="Health coverage for eligible New York residents. Enrollment routes depend on your situation.",
         keywords="health insurance uninsured medical doctor medicine hospital disability coverage",
         source_url=BASE + "medicaid/", application_url=BASE + "medicaid/#how-to-apply",
         next_step="Use the official application guide to choose NY State of Health or ACCESS HRA for your situation."),
    dict(id="fair_fares", name="Fair Fares NYC", category="Transportation", icon="train",
         description="Discounted public transportation for eligible NYC residents.",
         keywords="transport transportation transit subway bus commute train fares metro omny",
         source_url=BASE + "fair-fares/", application_url=HRA + "fairfares",
         next_step="Check the current age, residency and income requirements, then apply through the Fair Fares portal."),
    dict(id="heap", name="HEAP", category="Energy", icon="sun",
         description="Help with certain heating, cooling and home-energy expenses. Availability varies by benefit and season.",
         keywords="heat heating energy electricity electric gas utility utilities winter shutoff bills",
         source_url=BASE + "home-energy-assistance-program-heap/", application_url=BASE + "home-energy-assistance-program-heap/",
         next_step="Check which HEAP component is currently open and follow its official application instructions."),
    dict(id="wic", name="WIC", category="Food & family", icon="leaf",
         description="Nutrition support for eligible pregnant or postpartum people, infants and young children.",
         keywords="baby infant pregnant pregnancy postpartum breastfeeding toddler nutrition wic children food",
         source_url=BASE + "women-infants-and-children-wic/", application_url=BASE + "women-infants-and-children-wic/#how-to-apply",
         next_step="Contact a local WIC office using the official guide to arrange an appointment."),
]


def public_program(program):
    return {key: value for key, value in program.items() if key != "keywords"} | {
        "reviewed_on": REVIEWED_ON, "status": "Worth exploring",
        "basis": "Topic match only; eligibility has not been assessed.",
    }


def search_programs(query: str) -> list[dict]:
    if not isinstance(query, str) or not query.strip() or len(query) > 1000:
        raise ValueError("query must contain 1–1000 characters")
    words = set(re.findall(r"[a-z]+", query.lower()))
    ranked = []
    for index, program in enumerate(PROGRAMS):
        matched = words & set(program["keywords"].split())
        if matched:
            item = public_program(program)
            item["basis"] = "Related to your request: " + ", ".join(sorted(matched)) + ". Eligibility is not yet assessed."
            ranked.append((len(matched), index, item))
    return [item for _, _, item in sorted(ranked, key=lambda row: (-row[0], row[1]))]
