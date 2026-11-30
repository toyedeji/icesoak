"""Decide each studio's metro from the studio's OWN location.

Why this exists
---------------
Every crawler stamps records with the metro it was *searching*, not the metro
the business is in:

  crawlers/google_maps.py  _parse()              metro/city/state = search metro
  crawlers/franchise.py    _extract_locations()  metro/city/state = search metro,
                                                 even when the chain's locator
                                                 page lists every US location
  crawlers/listicles.py    _parse_listicle()     metro/city/state = search metro
  processors/geocoder.py   _compose_address()    used the stamped state when it
                                                 rebuilt an address ("Arlington,
                                                 CO 22202" for a Virginia studio)
  processors/geocoder.py   bbox check            rejected coords outside the
                                                 *search* metro's box

That is how SweatHouz locations in Virginia and Maryland were listed under
Denver. The crawl metro is now only a hint; this module overrides it after
geocoding.

Rule
----
1. Coordinates known: the nearest metro centre whose own `maxKm` (data/
   metros.json) contains the point AND whose `allowedStates` contains the
   studio's address state (when the address names one). Nothing qualifies →
   out of coverage.
2. No coordinates: the address's "City, ST" must match a city on a metro's
   search list in that same state. Otherwise → out of coverage.

Out-of-coverage records are never published. Nothing is guessed.
"""
import json
import math
import re
from pathlib import Path
from typing import Optional

DEFAULT_METROS_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "metros.json"

# ", City, ST" or ", City, ST 12345" at the end of an address.
_CITY_STATE_RE = re.compile(r",\s*([A-Za-z][A-Za-z .'-]*?)\s*,\s*([A-Z]{2})\s*(?:\d{5}(?:-\d{4})?)?\s*$")


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def load_metros(path: Path = DEFAULT_METROS_PATH) -> list:
    """Load metros.json and insist every metro carries its own limit."""
    metros = json.loads(Path(path).read_text(encoding="utf-8"))
    for m in metros:
        if not isinstance(m.get("maxKm"), (int, float)) or not m.get("allowedStates"):
            raise ValueError(f"metro {m.get('metro')} has no maxKm/allowedStates in {path}")
        if m["maxKm"] > 120:
            raise ValueError(f"metro {m['metro']} maxKm {m['maxKm']} exceeds the 120 km ceiling")
    return metros


def address_city_state(address: Optional[str]) -> tuple:
    """('Arlington', 'VA') from '1409 S Fern St, Arlington, VA 22202', else (None, None)."""
    m = _CITY_STATE_RE.search(address or "")
    if not m:
        return None, None
    return m.group(1).strip(), m.group(2)


def build_city_index(all_metros: list) -> dict:
    """(city lower, ST) -> metro id, from scrape.ALL_METROS-shaped dicts.

    Keyed on the state as well, so Aurora CO / Aurora IL, Glendale CA / AZ and
    Bellevue WA / TN resolve to different metros.
    """
    idx = {}
    for m in all_metros:
        for c in m.get("cities", []):
            idx[(c.lower(), m["state"])] = m["id"]
    return idx


def decide_metro(studio: dict, metros: list, city_index: Optional[dict] = None) -> tuple:
    """Return (metro_id or None, reason).  Pure: does not modify `studio`."""
    city, addr_state = address_city_state(studio.get("address"))
    lat, lng = studio.get("lat"), studio.get("lng")

    if lat is not None and lng is not None:
        try:
            lat, lng = float(lat), float(lng)
        except (TypeError, ValueError):
            lat = lng = None
    if lat is not None and lng is not None:
        nearest = None
        best = None
        for m in metros:
            d = haversine_km(lat, lng, m["lat"], m["lng"])
            if nearest is None or d < nearest[0]:
                nearest = (d, m)
            if d > m["maxKm"]:
                continue
            if addr_state and addr_state not in m["allowedStates"]:
                continue
            if best is None or d < best[0]:
                best = (d, m)
        if best:
            return best[1]["metro"], f"{best[0]:.0f} km from {best[1]['name']} (limit {best[1]['maxKm']})"
        d, m = nearest
        if d <= m["maxKm"] and addr_state:
            return None, (f"address state {addr_state} not allowed for {m['name']} "
                          f"({'/'.join(m['allowedStates'])}) although {d:.0f} km from its centre")
        return None, f"{d:.0f} km from nearest metro {m['name']} (limit {m['maxKm']})"

    if city and addr_state and city_index:
        mid = city_index.get((city.lower(), addr_state))
        if mid:
            return mid, f"no coordinates; address city {city}, {addr_state} is on the {mid} list"
        return None, f"no coordinates; {city}, {addr_state} is not a covered city"
    return None, UNLOCATED


UNLOCATED = "no coordinates and no parseable city/state in the address"


def assign_metros(studios: list, metros: list, city_index: Optional[dict] = None,
                  keep_unlocated: bool = False, unlocated: Optional[list] = None) -> tuple:
    """Set each record's metro (and state) from its own location.

    keep_unlocated: a record with NO location evidence at all (no coords, no
    City, ST) is not proof of being out of coverage. Fresh crawl records like
    that are not published (pass 1, False); already-published records are kept
    where they are and appended to `unlocated` for a human to decide (pass 2).

    Returns (kept, moved, out_of_coverage):
      kept            records with a covered metro (metro/state updated in place)
      moved           [{id, name, from, to, reason}] where the metro changed
      out_of_coverage [{id, name, address, lat, lng, crawl_metro, reason}]
    """
    by_id = {m["metro"]: m for m in metros}
    kept, moved, ooc = [], [], []
    for s in studios:
        crawl_metro = s.get("metro")
        mid, reason = decide_metro(s, metros, city_index)
        if mid is None and keep_unlocated and reason == UNLOCATED:
            if unlocated is not None:
                unlocated.append({"id": s.get("id"), "name": s.get("name"), "metro": crawl_metro})
            kept.append(s)
            continue
        if mid is None:
            ooc.append({
                "id": s.get("id"), "name": s.get("name"), "address": s.get("address"),
                "lat": s.get("lat"), "lng": s.get("lng"),
                "crawl_metro": crawl_metro, "reason": reason,
            })
            continue
        _, addr_state = address_city_state(s.get("address"))
        s["state"] = addr_state or by_id[mid]["state"]
        if mid != crawl_metro:
            moved.append({"id": s.get("id"), "name": s.get("name"),
                          "from": crawl_metro, "to": mid, "reason": reason})
            s["metro"] = mid
            city, _ = address_city_state(s.get("address"))
            if city:
                s["city"] = city
        kept.append(s)
    return kept, moved, ooc
