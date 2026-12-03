"""Food pantries and soup kitchens near a ZIP code, from the city's live list.

Source: the data behind Food Help NYC (https://finder.nyc.gov/foodhelp/), the
city's map of emergency food sites (NYC Human Resources Administration,
Emergency Food Assistance Program). The full list (~535 sites) is downloaded
and filtered here, so the person's ZIP code never leaves this server.

Hours come from the list's day-by-day fields. Some sites only open on certain
weeks ("1st & 3rd Friday"); those notes are passed along, and every result
tells people to call ahead.
"""
from datetime import datetime
import json
import math
from pathlib import Path
import re
import ssl
import threading
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

MAP_URL = "https://finder.nyc.gov/foodhelp/"
LAYER_URL = ("https://services6.arcgis.com/yG5s3afENB5iO9fj/arcgis/rest/services/"
             "Food_Help_Programs_PROD_view/FeatureServer/0/query")
NYC = ZoneInfo("America/New_York")
REFRESH_SECONDS = 6 * 3600
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
BOROUGHS = {"BX": "Bronx", "BK": "Brooklyn", "MN": "Manhattan", "QN": "Queens", "SI": "Staten Island"}
SUBTYPES = {"FPH": "Halal", "FPHA": "for people living with HIV", "FPK": "Kosher", "FPM": "Mobile",
            "SKK": "Kosher", "SKM": "Mobile"}
ZIPS = json.loads((Path(__file__).resolve().parent.parent / "data" / "nyc_zip_centroids.json").read_text())


class FoodSitesUnavailable(RuntimeError):
    pass


# ---------- reading the city's list
def _fetch_raw(timeout=12):
    fields = ["program", "type_fp", "type_sk", "org_phone", "distadd", "distboro", "distzip",
              "dist_location_info", "fp_notes", "sk_notes", "status", "lat", "lon"]
    fields += [f"{s}_{d}{suffix}" for s in ("fp", "sk") for d in DAYS
               for suffix in ("", "_open1", "_close1", "_open2", "_close2", "_open3", "_close3")]
    rows, offset = [], 0
    while True:
        query = urllib.parse.urlencode({"where": "status='Open'", "outFields": ",".join(fields),
                                        "returnGeometry": "false", "resultOffset": offset,
                                        "resultRecordCount": 1000, "f": "json"})
        request = urllib.request.Request(f"{LAYER_URL}?{query}", headers={"User-Agent": "neighbor-benefits-prototype"})
        context = None
        try:
            import certifi
            context = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            pass
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            page = json.load(response)
        if "error" in page:
            raise FoodSitesUnavailable(str(page["error"].get("message", "query failed")))
        batch = [f["attributes"] for f in page.get("features", [])]
        rows += batch
        if not page.get("exceededTransferLimit") or not batch:
            return rows
        offset += len(batch)


def _clock(text):
    """'09:00 AM' -> minutes after midnight, or None."""
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*([AP]M)\s*", text or "", re.I)
    if not match:
        return None
    hour, minute = int(match[1]) % 12, int(match[2])
    return (hour + (12 if match[3].upper() == "PM" else 0)) * 60 + minute


def _label(minutes):
    hour, minute = divmod(minutes, 60)
    suffix = "AM" if hour < 12 else "PM"
    hour = hour % 12 or 12
    return f"{hour}:{minute:02d} {suffix}" if minute else f"{hour} {suffix}"


def _service(row, prefix):
    """{day index: [(open, close), ...]} for 'fp' (pantry) or 'sk' (soup kitchen)."""
    week = {}
    for i, day in enumerate(DAYS):
        if (row.get(f"{prefix}_{day}") or "").lower() != "open":
            continue
        spans = []
        for n in (1, 2, 3):
            start, end = _clock(row.get(f"{prefix}_{day}_open{n}")), _clock(row.get(f"{prefix}_{day}_close{n}"))
            if start is not None and end is not None and end > start:
                spans.append((start, end))
        if spans:
            week[i] = spans
    return week


def _name(text):
    words = re.sub(r"\s*\((FP|SK|FP/SK|SK/FP|BK|BX|MN|QN|SI)\)\s*", " ", text or "", flags=re.I)
    words = re.sub(r"\s+", " ", words.strip()).title()
    return re.sub(r"\b(Inc|Llc|Nyc|Ny|Hiv|Aids|Ymca|Ywca|Usa|Ii|Iii|Fp|Sk|Bk|Bx|Si|Qn|Mn)\b",
                  lambda m: m[0].upper(), words).replace("'S ", "'s ")


def parse_site(row):
    lat, lon = row.get("lat"), row.get("lon")
    if lat is None or lon is None:
        return None
    services = []
    for prefix, label, code_field in (("fp", "Food pantry", "type_fp"), ("sk", "Soup kitchen", "type_sk")):
        code = (row.get(code_field) or "").strip()
        week = _service(row, prefix)
        if not code and not week:
            continue
        kind = label + (f" ({SUBTYPES[code]})" if code in SUBTYPES else "")
        notes = (row.get(f"{prefix}_notes") or "").strip()
        services.append({"kind": kind, "week": week, "notes": notes})
    if not services:
        return None
    address = (row.get("distadd") or "").replace(", New York,", ",").strip()
    return {"name": _name(row.get("program")), "address": address,
            "location_info": (row.get("dist_location_info") or "").strip().capitalize(),
            "borough": BOROUGHS.get(row.get("distboro"), ""), "zip": str(row.get("distzip") or ""),
            "phone": (row.get("org_phone") or "").strip(), "lat": float(lat), "lon": float(lon),
            "services": services}


_cache = {"sites": None, "at": 0.0}
_lock = threading.Lock()


def load_sites(fetch=_fetch_raw):
    """All open sites, refreshed every few hours. A stale copy is used if the
    city's server can't be reached; with no copy at all this raises."""
    with _lock:
        if _cache["sites"] is not None and time.time() - _cache["at"] < REFRESH_SECONDS:
            return _cache["sites"]
        try:
            sites = [s for s in map(parse_site, fetch()) if s]
            if not sites:
                raise FoodSitesUnavailable("the list was empty")
            _cache.update(sites=sites, at=time.time())
        except Exception as exc:
            if _cache["sites"] is None:
                raise FoodSitesUnavailable("The city's food site list couldn't be reached.") from exc
        return _cache["sites"]


# ---------- finding and describing nearby sites
def find_zip(text):
    """A New York City ZIP code in spoken or typed text ('1 0 0 2 7' works)."""
    joined = re.sub(r"(?<=\d)[\s-]+(?=\d)", "", text or "")
    for candidate in re.findall(r"(?<!\d)(1\d{4})(?!\d)", joined):
        if candidate in ZIPS:
            return candidate
    return None


def find_borough(text):
    lowered = (text or "").lower()
    for pattern, name in ((r"\bbronx\b", "Bronx"), (r"\bbrooklyn\b", "Brooklyn"),
                          (r"\b(manhattan|harlem)\b", "Manhattan"), (r"\bqueens\b", "Queens"),
                          (r"\bstaten island\b", "Staten Island")):
        if re.search(pattern, lowered):
            return name
    return None


def _miles(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(a))


WEEK_LIMITED = re.compile(r"\b(1st|2nd|3rd|4th|5th|last|every other|only)\b", re.I)


def _status(services, now):
    """(minutes until it is next open, 0 if open now; text). Looks a week ahead."""
    day, minute = now.weekday(), now.hour * 60 + now.minute
    best = None
    for service in services:
        limited = " (check which weeks)" if WEEK_LIMITED.search(service["notes"]) else ""
        for ahead in range(8):
            d = (day + ahead) % 7
            for start, end in service["week"].get(d, []):
                if ahead == 0 and start <= minute < end:
                    return 0, f"Open now until {_label(end)}{limited}"
                wait = ahead * 1440 + start - minute
                if wait <= 0 or (best and best[0] <= wait):
                    continue
                when = "today" if ahead == 0 else "tomorrow" if ahead == 1 else DAY_NAMES[d]
                best = (wait, f"Opens {when} at {_label(start)}{limited}" if ahead == 0
                        else f"Next open {when} at {_label(start)}{limited}")
    return best or (10 ** 6, "Call for hours")


def _schedule(week):
    """'Tue, Thu 9 AM–11 AM; Sat 10 AM–12 PM', grouping days with the same hours."""
    groups = {}
    for day in sorted(week):
        hours = ", ".join(f"{_label(a)}–{_label(b)}" for a, b in week[day])
        groups.setdefault(hours, []).append(DAY_NAMES[day])
    return "; ".join(f"{', '.join(days)} {hours}" for hours, days in groups.items()) or "Call for hours"


def _public(site, distance, status):
    return {"name": site["name"], "address": site["address"], "location_info": site["location_info"],
            "borough": site["borough"], "phone": site["phone"], "distance_miles": round(distance, 1),
            "today": status,
            "services": [{"kind": s["kind"], "hours": _schedule(s["week"]), "notes": s["notes"]}
                         for s in site["services"]],
            "directions_url": "https://www.google.com/maps/dir/?api=1&destination="
                              + urllib.parse.quote(site["address"])}


def find_food(zip_code=None, borough=None, limit=5, now=None, sites=None):
    """Nearest sites, with ones open now or later today first. Needs a NYC ZIP
    code (best) or a borough."""
    now = now or datetime.now(NYC)
    sites = load_sites() if sites is None else sites
    zip_code = (zip_code or "").strip() or None
    if zip_code:
        if zip_code not in ZIPS:
            raise ValueError("Please give a New York City ZIP code (five digits).")
        lat, lon, borough = ZIPS[zip_code]
        where = f"ZIP code {zip_code}"
    elif borough in BOROUGHS.values():
        here = [s for s in sites if s["borough"] == borough]
        lat = sum(s["lat"] for s in here) / max(1, len(here))
        lon = sum(s["lon"] for s in here) / max(1, len(here))
        where = borough
    else:
        raise ValueError("Give a New York City ZIP code or a borough name.")
    scored = sorted(((_miles(lat, lon, s["lat"], s["lon"]), s) for s in sites), key=lambda pair: pair[0])
    nearby = [pair for pair in scored if pair[0] <= 1.5]
    if len(nearby) < limit:
        nearby = [pair for pair in scored if pair[0] <= 3] or scored[:limit]
    # Sooner beats closer: each extra mile counts like a 90-minute wait.
    ranked = sorted(((_status(s["services"], now), d, s) for d, s in nearby),
                    key=lambda item: item[0][0] + 90 * item[1])[:limit]
    return {"near": where, "checked_at": now.strftime("%A %-I:%M %p"),
            "places": [_public(s, d, status[1]) for status, d, s in ranked],
            "open_now": sum(1 for status, _, _ in ranked if status[0] == 0),
            "open_today": sum(1 for status, _, _ in ranked if status[0] < 1440 - now.hour * 60 - now.minute),
            "source": MAP_URL,
            "note": "Hours come from the city's Food Help list and can change. Call ahead. "
                    "Pantries usually ask for nothing, but some serve only their neighborhood."}
