"""Import NYC's official benefits dataset into data/city_programs.json.

    python -m scripts.import_city_programs

Source: "NYC Benefits Platform: Benefits and Programs Dataset" on NYC Open Data
(https://data.cityofnewyork.us/d/kvhd-5fmu), published by the Mayor's Office
for Economic Opportunity; the same content ACCESS NYC shows. A program is kept
only if it matches a live ACCESS NYC page in the site's sitemap, so every card
links to a real official page. Programs already hand-written in
src/catalog.py are skipped.
"""
import html
import ssl
import json
import re
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "city_programs.json"
DATASET = "https://data.cityofnewyork.us/resource/kvhd-5fmu.json?language=English&$limit=500"
SITEMAP = "https://access.nyc.gov/wp-sitemap-posts-programs-1.xml"

CATEGORY = {"Cash & expenses": "Cash & bills", "Child Care": "Child care & school",
            "Education": "Child care & school", "Enrichment": "Child care & school",
            "Family Services": "Legal, ID & family", "Food": "Food", "Health": "Health",
            "Housing": "Housing", "Work": "Work", "City ID Card": "Legal, ID & family"}
# Help you can get the same day (walk in, call, pick up) rather than apply and wait.
SAME_DAY = {"homeless-intake-shelters-and-drop-in-centers-dics", "runaway-and-homeless-youth-drop-in-centers",
            "adult-protective-services", "summer-meals", "school-age-and-early-childhood-face-centers"}
# Extra everyday words people use for these needs.
EXTRA_WORDS = {
    "earned-income-tax-credit-eitc": "tax refund taxes money working low wage paycheck credit",
    "child-tax-credit-ctc": "tax refund taxes money kids children credit",
    "child-and-dependent-care-tax-credit": "tax refund daycare babysitter child care cost credit",
    "school-tax-relief-program-star": "homeowner property tax house own home school tax",
    "senior-citizen-homeowners%ca%bc-exemption-sche": "homeowner property tax senior older retired own home house",
    "disabled-homeowners-exemption-dhe": "homeowner property tax disabled disability own home house",
    "veterans-exemption": "veteran veterans military homeowner property tax",
    "nys-unemployment-insurance": "unemployment laid off fired lost job jobless benefits weekly",
    "lifeline": "phone cell internet bill discount",
    "affordable-broadband-act": "internet wifi broadband bill cheap",
    "nyc-ferry-discount-program": "ferry discount senior disabled fare",
    "section-8": "rent voucher housing apartment afford landlord",
    "public-housing": "nycha apartment housing rent afford",
    "homebase": "eviction evicted behind on rent landlord homeless prevent shelter",
    "family-homelessness-and-eviction-prevention-supplement-fheps": "rent help eviction shelter voucher behind",
    "home-care-services-program": "home care aide attendant help at home senior disabled bathing medicaid",
    "adult-protective-services": "elder elderly abuse neglect neglected scam scammed exploited stealing stolen money confused older alone unsafe eaten",
    "runaway-and-homeless-youth-drop-in-centers": "runaway kicked teen teenager youth young homeless sleep nowhere couch",
    "summer-meals": "free lunch kids summer food children",
    "home-energy-assistance-program-heap": "heat heating gas electric bill utility shutoff con ed",
    "supportive-housing-for-veterans": "veteran homeless housing military",
    "nyc-nurse-family-partnership-nfp": "pregnant first baby nurse visits",
    "family-planning-benefit-program-fpbp": "birth control contraception family planning",
    "qualified-health-plans": "health insurance marketplace coverage",
    "learn-and-earn": "teen job high school paid internship",
    "train-and-earn": "young adult job training paid",
    "comprehensive-after-school-system-of-nyc": "after school kids program free",
    "big-apple-connect": "free internet cable nycha",
}
STOP = set("a an and are as at be by can for from get have help if in into is it its may more of on or our "
           "that the their them they this to up we will with you your who what when how program programs "
           "nyc new york city state get services service all regardless status youre yorkers offers support "
           "also must need people provides provide including other information".split())


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 neighbor-benefits-prototype"})
    import certifi
    context = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(request, timeout=30, context=context) as response:
        return response.read().decode("utf-8")


def text(value):
    if not value or value == "NULL":
        return ""
    value = re.sub(r"</(p|li|h\d)>", "\n", value)
    value = re.sub(r"<[^>]+>", "", value)
    return re.sub(r"[ \t]+", " ", html.unescape(value)).strip()


def short(value, limit):
    """First lines/sentences up to `limit` characters, never cut mid-sentence."""
    out = ""
    for line in [l.strip(" -•") for l in value.splitlines() if l.strip()]:
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            piece = sentence if sentence.endswith((".", "!", "?", ":")) else sentence + "."
            if len(out) + len(piece) + 1 > limit:
                return out.strip()
            out += " " + piece
    return out.strip()


def slug_words(value):
    return set(re.findall(r"[a-z0-9]+", value.lower().replace("ʼ", "").replace("'", ""))) - {"the", "of", "and", "nyc", "for"}


# Already in src/catalog.py under another link.
ALREADY_CURATED = {"family-justice-centers", "nyc-988", "nyc-financial-empowerment-centers", "nyc-free-tax-prep",
                   "senior-citizens-rent-increase-exemption-scrie", "disability-rent-increase-exemption-drie"}
ALIASES = {"Section 8 / Housing Choice Voucher Program": "section-8",
           "Veterans' Property Tax Exemption": "veterans-exemption",
           "Veterans Affairs Supported Housing": "supportive-housing-for-veterans"}


def match(row, slugs):
    if ALIASES.get(row["program_name"]) in slugs:
        return ALIASES[row["program_name"]]
    words = slug_words(row["program_name"] + " " + (row.get("program_acronym") or ""))
    best, score = None, 0.0
    for slug in slugs:
        sw = slug_words(slug.replace("%ca%bc", ""))
        overlap = len(words & sw) / len(words | sw)
        if overlap > score:
            best, score = slug, overlap
    return best if score >= 0.5 else None


def main():
    from src.catalog import CURATED
    curated_urls = {p["source_url"] for p in CURATED}
    slugs = re.findall(r"<loc>https://access\.nyc\.gov/programs/([^<]+?)/</loc>", fetch(SITEMAP))
    rows = json.loads(fetch(DATASET))
    entries, skipped = [], []
    for row in rows:
        slug = match(row, slugs)
        url = f"https://access.nyc.gov/programs/{slug}/" if slug else None
        if not url:
            skipped.append(f"no ACCESS NYC page: {row['program_name']}")
            continue
        if url in curated_urls or slug in ALREADY_CURATED:
            continue
        acronym = row.get("program_acronym") if row.get("program_acronym") not in (None, "NULL") else ""
        name = row["program_name"] + (f" ({acronym})" if acronym and acronym not in row["program_name"] else "")
        description = short(text(row.get("brief_excerpt")) or text(row.get("program_description")), 200)
        who = short(text(row.get("plain_language_eligibility")), 300)
        how = short(text(row.get("how_to_apply_summary")) or text(row.get("how_to_apply_or_enroll_online"))
                    or text(row.get("how_to_apply_or_enroll_in_person")) or text(row.get("how_to_apply_or_enroll_by_phone"))
                    or text(row.get("get_help_by_calling_311")), 200)
        # Keywords only from the name, who it serves and hand-picked words; the full
        # description trains the need model instead (too many loose words for keywords).
        from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
        words = slug_words(" ".join([name, row.get("plain_language_program_name") or "",
                                     (row.get("population_served") or "").replace(",", " "),
                                     EXTRA_WORDS.get(slug, "")])) - STOP - set(ENGLISH_STOP_WORDS)
        entries.append({
            "id": "city_" + re.sub(r"[^a-z0-9]+", "_", slug.replace("%ca%bc", "")).strip("_"),
            "name": name, "category": CATEGORY.get(row.get("program_category"), "Cash & bills"),
            "description": description or text(row.get("plain_language_program_name")),
            "who": who or "See the official page for who can get it.",
            "cost": "Check the official page", "how": how or "See the official page for how to apply.",
            "source_url": url, "keywords": " ".join(sorted(w for w in words if len(w) > 2 and not w.isdigit())),
            "speed": "today" if slug in SAME_DAY else "apply", "provider": row.get("government_agency") or "",
            "updated": (row.get("updated_at") or "")[:10],
            # Full official text, used only to train the need-matching model.
            "text": " ".join(filter(None, (text(row.get(k)) for k in (
                "plain_language_program_name", "program_description", "brief_excerpt", "heads_up",
                "plain_language_eligibility", "population_served")))),
        })
    entries.sort(key=lambda e: e["id"])
    OUT.write_text(json.dumps({"source": "https://data.cityofnewyork.us/d/kvhd-5fmu",
                               "imported_on": date.today().isoformat(), "programs": entries}, indent=1) + "\n")
    print(f"Imported {len(entries)} city programs into {OUT.relative_to(ROOT)}")
    for line in skipped:
        print("  skipped,", line)


if __name__ == "__main__":
    main()
