"""Libraries, free computer centers and public restrooms near a ZIP code.

Sources, both on NYC Open Data and both downloaded whole and filtered here,
so the person's ZIP code never leaves this server:

- Citywide Public Computer Centers (dataset sejx-2gn3): places with free
  public computers, run or overseen by the three public library systems
  (NYPL, Brooklyn, Queens), NYC Aging older adult centers, DYCD community
  centers, NYC Parks recreation centers and NYCHA. Each row has an address,
  phone number, hours for each day and the services offered. Only the most
  recent year in the dataset is used, so a place isn't listed twice.
- Public Restrooms (dataset i7jb-7jku): restrooms in parks, libraries,
  plazas and transit sites. Only rows marked "Operational" are used.

Hours are passed along as the city wrote them; every result says to check
before going.
"""
from datetime import datetime
import json
import ssl
import threading
import time
import urllib.parse
import urllib.request

from .pantries import NYC, ZIPS, _miles

COMPUTERS_URL = "https://data.cityofnewyork.us/resource/sejx-2gn3.json"
RESTROOMS_URL = "https://data.cityofnewyork.us/resource/i7jb-7jku.json"
COMPUTERS_PAGE = "https://data.cityofnewyork.us/d/sejx-2gn3"
RESTROOMS_PAGE = "https://data.cityofnewyork.us/d/i7jb-7jku"
REFRESH_SECONDS = 12 * 3600
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_WORDS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
BOROUGHS = ("Bronx", "Brooklyn", "Manhattan", "Queens", "Staten Island")
KINDS = {
    "library": "Public libraries",
    "computers": "Free computers and Wi-Fi",
    "restroom": "Public restrooms",
}
SERVICES = [   # (column in the computer centers data, what to tell people)
    ("general_tech_help", "Tech help"),
    ("job_readiness_ex_resume_help", "Job and résumé help"),
    ("technology_related_courses", "Computer classes"),
    ("device_loaning", "Lends devices"),
    ("assistive_technology", "Assistive technology"),
]


class PlacesUnavailable(RuntimeError):
    pass


def _get(url, params, timeout=20):
    request = urllib.request.Request(url + "?" + urllib.parse.urlencode(params),
                                     headers={"User-Agent": "neighbor-benefits-prototype"})
    context = None
    try:
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
        return json.load(response)


def _fetch_raw():
    computers = _get(COMPUTERS_URL, {"$limit": 5000})
    restrooms = _get(RESTROOMS_URL, {"$limit": 5000, "$where": "status='Operational'"})
    return computers, restrooms


def _url(value):
    if isinstance(value, dict):
        value = value.get("url")
    value = (value or "").strip()
    return value if value.startswith(("http://", "https://")) else ""


def _borough(text):
    lowered = (text or "").lower()
    for name in BOROUGHS:
        if name.lower() in lowered:
            return name
    return ""


def parse_computer_center(row):
    try:
        lat, lon = float(row["latitude"]), float(row["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    address = (row.get("full_location_address") or row.get("address_street") or "").strip()
    if address.lower().startswith("mobile"):          # rotating vans have no fixed place to send people
        return None
    agency = (row.get("oversight_agency") or row.get("operator_name") or "").strip()
    hours = {i: (row.get(f"{day}_open") or "").strip() for i, day in enumerate(DAYS)}
    details = [label for column, label in SERVICES if (row.get(column) or "").upper() == "Y"]
    devices = (row.get("type_of_device_available") or "").strip()
    if devices:
        details.insert(0, "Devices: " + devices.replace(",", ", "))
    languages = (row.get("languages_offered") or "").strip()
    if languages and languages.upper() not in ("N/A", "NA"):
        details.append("Languages: " + languages.replace(",", ", "))
    if (row.get("wheelchair_accessible") or "").upper() == "Y":
        details.append("Wheelchair accessible")
    population = (row.get("target_population") or "").strip()
    return {"name": (row.get("location_name") or "").strip(),
            "address": address.replace(", NY", "").strip(),
            "borough": _borough(row.get("borough_name")) or _borough(row.get("full_location_address")),
            "phone": (row.get("full_location_phone_number") or "").strip(),
            "lat": lat, "lon": lon, "agency": agency, "hours": hours,
            "library": "Library" in agency,
            "for": "Serves older adults" if population.lower().startswith("older adult") else "",
            "details": details, "url": _url(row.get("url")),
            "year": str(row.get("calendar_year") or "")}


def parse_restroom(row):
    try:
        lat, lon = float(row["latitude"]), float(row["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    details = []
    for column, label in (("accessibility", ""), ("restroom_type", ""), ("changing_stations", "Changing station: "),
                          ("open", "Open: ")):
        value = (row.get(column) or "").strip().strip('"')
        if value:
            details.append(label + value)
    return {"name": (row.get("facility_name") or "").strip(),
            "address": "", "borough": "", "phone": "", "lat": lat, "lon": lon,
            "agency": (row.get("operator") or "").strip(),
            "where": (row.get("location_type") or "").strip(),
            "hours_text": (row.get("hours_of_operation") or "").strip(),
            "details": details, "url": _url(row.get("website"))}


_cache = {"places": None, "at": 0.0}
_lock = threading.Lock()


def load_places(fetch=_fetch_raw):
    """{'computers': [...], 'restroom': [...]}, refreshed twice a day. A stale
    copy is used if NYC Open Data can't be reached; with no copy this raises."""
    with _lock:
        if _cache["places"] is not None and time.time() - _cache["at"] < REFRESH_SECONDS:
            return _cache["places"]
        try:
            computers, restrooms = fetch()
            centers = [c for c in map(parse_computer_center, computers) if c and c["name"]]
            latest = max((c["year"] for c in centers), default="")
            places = {"computers": [c for c in centers if c["year"] == latest],
                      "restroom": [r for r in map(parse_restroom, restrooms) if r and r["name"]]}
            if not places["computers"] or not places["restroom"]:
                raise PlacesUnavailable("a list was empty")
            _cache.update(places=places, at=time.time())
        except Exception as exc:
            if _cache["places"] is None:
                raise PlacesUnavailable("NYC Open Data couldn't be reached.") from exc
        return _cache["places"]


def _today(place, now):
    day = now.weekday()
    if "hours" in place:
        text = place["hours"].get(day, "")
        return f"Today: {text}" if text else "Call for hours"
    text = place.get("hours_text", "")
    for line in text.splitlines():
        if line.strip().lower().startswith(DAY_WORDS[day]):
            return "Today: " + line.split("\t", 1)[-1].strip() if "\t" in line else "Today: " + line.strip()[len(DAY_WORDS[day]):].strip(" :")
    return ("Hours: " + text.splitlines()[0][:80]) if text else "Hours not listed"


def _week(place):
    if "hours" not in place:
        text = place.get("hours_text", "")
        return text.replace("\t", " ").replace("\n", "; ") if text else ""
    groups = {}
    for day in range(7):
        text = place["hours"].get(day) or "Not listed"
        groups.setdefault(text, []).append(DAY_WORDS[day][:3].title())
    return "; ".join(f"{', '.join(days)} {text}" for text, days in groups.items())


def _public(place, distance, now, kind):
    if place["address"]:
        directions = "https://www.google.com/maps/dir/?api=1&destination=" + urllib.parse.quote(place["address"])
    else:
        directions = f"https://www.google.com/maps/dir/?api=1&destination={place['lat']},{place['lon']}"
    label = place.get("where") or place["agency"]
    return {"name": place["name"], "address": place["address"], "borough": place["borough"],
            "phone": place["phone"], "distance_miles": round(distance, 1), "kind": label,
            "today": _today(place, now), "hours": _week(place),
            "details": ([place["for"]] if place.get("for") else []) + place["details"],
            "website": place["url"], "directions_url": directions}


def find_places(kind, zip_code=None, borough=None, limit=5, now=None, places=None):
    """The nearest libraries, computer centers or restrooms to a NYC ZIP code
    (best) or the middle of a borough."""
    if kind not in KINDS:
        raise ValueError("kind must be library, computers or restroom")
    now = now or datetime.now(NYC)
    places = load_places() if places is None else places
    pool = places["restroom"] if kind == "restroom" else places["computers"]
    if kind == "library":
        pool = [p for p in pool if p["library"]]
    zip_code = (zip_code or "").strip() or None
    if zip_code:
        if zip_code not in ZIPS:
            raise ValueError("Please give a New York City ZIP code (five digits).")
        lat, lon, _ = ZIPS[zip_code]
        where = f"ZIP code {zip_code}"
    elif borough in BOROUGHS:
        points = [(a, b) for a, b, c in ZIPS.values() if c == borough]
        lat = sum(a for a, _ in points) / len(points)
        lon = sum(b for _, b in points) / len(points)
        where = borough
    else:
        raise ValueError("Give a New York City ZIP code or a borough name.")
    scored = sorted(((_miles(lat, lon, p["lat"], p["lon"]), p) for p in pool), key=lambda pair: pair[0])
    if kind == "computers":   # places open to everyone before ones only for older adults, when about as close
        scored.sort(key=lambda pair: pair[0] + (0.75 if pair[1].get("for") else 0))
    chosen = scored[:limit]
    return {"kind": kind, "title": KINDS[kind], "near": where, "checked_at": now.strftime("%A %-I:%M %p"),
            "places": [_public(p, d, now, kind) for d, p in chosen],
            "source": RESTROOMS_PAGE if kind == "restroom" else COMPUTERS_PAGE,
            "note": "From NYC Open Data. Hours can change, so call or check before you go."}
