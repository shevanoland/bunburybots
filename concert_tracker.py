"""
concert_tracker.py
Bunbury Concerts — Part of The Bunbury Agency suite
Tracks curated bands across Ticketmaster, Bandsintown, and casino venue pages.
"""

import json
import os
import re
import math
import hashlib
from datetime import datetime, timedelta
from typing import Optional
import requests
from bs4 import BeautifulSoup

# ── Config ────────────────────────────────────────────────────────────────────

BASE_DIR = os.path.dirname(__file__)
BANDS    = json.load(open(f"{BASE_DIR}/bands.json"))["bands"]
VENUES   = json.load(open(f"{BASE_DIR}/venues.json"))

TM_API_KEY  = os.environ["TICKETMASTER_API_KEY"]
BIT_API_KEY = os.environ["BANDSINTOWN_API_KEY"]

HOME_LAT = VENUES["home_base"]["lat"]
HOME_LON = VENUES["home_base"]["lon"]
ROAD_TRIP_MILES = VENUES["home_base"]["road_trip_radius_miles"]  # 300

# ── Helpers ───────────────────────────────────────────────────────────────────

def haversine_miles(lat1, lon1, lat2, lon2) -> float:
    """Straight-line distance in miles between two lat/lon points."""
    R = 3958.8
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    return R * 2 * math.asin(math.sqrt(a))

def show_id(band: str, venue: str, date: str) -> str:
    return hashlib.md5(f"{band}|{venue}|{date}".encode()).hexdigest()

def is_casino_venue(venue_name: str) -> bool:
    casino_keywords = ["casino", "resort casino", "hard rock", "mgm", "caesars",
                       "harrah", "horseshoe", "talking stick", "wild horse", "winstar",
                       "pechanga", "morongo", "agua caliente", "spirit mountain",
                       "tulalip", "snoqualmie", "ilani", "coeur d alene"]
    vl = venue_name.lower()
    return any(k in vl for k in casino_keywords)

def is_festival(event_name: str) -> bool:
    festival_keywords = ["festival", "fest ", "totally tubular", "flock of", "80s in the"]
    el = event_name.lower()
    return any(k in el for k in festival_keywords)

def is_bucket_list_venue(venue_name: str) -> bool:
    bl = [v["name"].lower() for v in VENUES["bucket_list_venues"]]
    return any(b in venue_name.lower() for b in bl)

def is_home_turf(city: str, state: str) -> bool:
    pnw = VENUES["pnw_region"]
    if state in pnw["states"]:
        return True
    if city in pnw["cities"]:
        return True
    return False

def is_family_friend_city(city: str, state: str) -> Optional[str]:
    for fc in VENUES["family_friend_cities"]:
        if fc["city"].lower() in city.lower() and fc["state"] == state:
            return fc["note"]
    return None

def is_direct_flight(city: str) -> bool:
    direct = [c.lower() for c in VENUES["direct_flight_cities_from_SEA"]]
    return any(c in city.lower() for c in direct)

def is_road_trip(lat: float, lon: float) -> bool:
    if lat and lon:
        return haversine_miles(HOME_LAT, HOME_LON, lat, lon) <= ROAD_TRIP_MILES
    return False

def build_tags(event: dict) -> list:
    tags = []
    venue_name = event.get("venue_name", "")
    city       = event.get("city", "")
    state      = event.get("state", "")
    event_name = event.get("event_name", "")
    lat        = event.get("lat")
    lon        = event.get("lon")

    if is_home_turf(city, state):      tags.append("🏠 HOME TURF")
    if is_bucket_list_venue(venue_name): tags.append("🏟️ BUCKET LIST")
    if is_casino_venue(venue_name):    tags.append("🎰 CASINO")
    if is_festival(event_name):        tags.append("🎪 FESTIVAL")

    friend_note = is_family_friend_city(city, state)
    if friend_note:                    tags.append(f"👨‍👩‍👧 FAMILY/FRIENDS ({friend_note})")

    if not tags or "HOME TURF" not in str(tags):
        if is_road_trip(lat, lon):     tags.append("🚗 ROAD TRIP")
        elif is_direct_flight(city):   tags.append("✈️ DIRECT FLIGHT")

    return tags

# ── Data Sources ──────────────────────────────────────────────────────────────

def fetch_bandsintown(band: dict, date_from: str, date_to: str) -> list:
    slug = band["bandsintown_slug"]
    url  = f"https://rest.bandsintown.com/artists/{slug}/events"
    params = {"app_id": BIT_API_KEY, "date": f"{date_from},{date_to}"}
    try:
        r = json.loads(requests.get(url, params=params, timeout=10).text)
        events = []
        for e in r:
            venue = e.get("venue", {})
            events.append({
                "band":       band["display"],
                "event_name": e.get("title", band["display"]),
                "venue_name": venue.get("name", ""),
                "city":       venue.get("city", ""),
                "state":      venue.get("region", ""),
                "country":    venue.get("country", ""),
                "date":       e.get("datetime", "")[:10],
                "url":        e.get("url", ""),
                "lat":        float(venue.get("latitude") or 0) or None,
                "lon":        float(venue.get("longitude") or 0) or None,
                "source":     "bandsintown"
            })
        return events
    except Exception as ex:
        log_error(f"Bandsintown error for {band['display']}: {ex}")
        return []

def fetch_ticketmaster(band: dict, date_from: str, date_to: str) -> list:
    url = "https://app.ticketmaster.com/discovery/v2/events.json"
    params = {
        "apikey":        TM_API_KEY,
        "keyword":       band["ticketmaster_query"],
        "countryCode":   "US,CA",
        "startDateTime": f"{date_from}T00:00:00Z",
        "endDateTime":   f"{date_to}T23:59:59Z",
        "size":          50
    }
    try:
        data   = requests.get(url, params=params, timeout=10).json()
        items  = data.get("_embedded", {}).get("events", [])
        events = []
        for e in items:
            venue  = e.get("_embedded", {}).get("venues", [{}])[0]
            loc    = venue.get("location", {})
            events.append({
                "band":       band["display"],
                "event_name": e.get("name", band["display"]),
                "venue_name": venue.get("name", ""),
                "city":       venue.get("city", {}).get("name", ""),
                "state":      venue.get("state", {}).get("stateCode", ""),
                "country":    venue.get("country", {}).get("countryCode", ""),
                "date":       e.get("dates", {}).get("start", {}).get("localDate", ""),
                "url":        e.get("url", ""),
                "lat":        float(loc.get("latitude") or 0) or None,
                "lon":        float(loc.get("longitude") or 0) or None,
                "source":     "ticketmaster"
            })
        return events
    except Exception as ex:
        log_error(f"Ticketmaster error for {band['display']}: {ex}")
        return []

def scrape_casino_venue(venue: dict) -> list:
    """
    Scrape a casino's events page for any of our tracked bands.
    Returns raw text matches — LLM in OpenClaw will parse and confirm.
    """
    band_names = [b["display"].lower() for b in BANDS]
    try:
        headers = {"User-Agent": "Mozilla/5.0 (compatible; ConcertTrackerBot/1.0)"}
        r    = requests.get(venue["events_url"], headers=headers, timeout=15)
        soup = BeautifulSoup(r.text, "html.parser")
        text = soup.get_text(separator=" ", strip=True).lower()
        hits = []
        for band in BANDS:
            if band["display"].lower() in text:
                hits.append({
                    "band":       band["display"],
                    "event_name": band["display"],
                    "venue_name": venue["name"],
                    "city":       venue["city"],
                    "state":      venue["state"],
                    "country":    "US",
                    "date":       "TBD — verify on venue site",
                    "url":        venue["events_url"],
                    "lat":        None,
                    "lon":        None,
                    "source":     "casino_scrape",
                    "needs_verification": True
                })
        return hits
    except Exception as ex:
        log_error(f"Scrape error for {venue['name']}: {ex}")
        return []

# ── Deduplication ─────────────────────────────────────────────────────────────

def deduplicate(events: list) -> list:
    seen = {}
    for e in events:
        key = show_id(e["band"], e["venue_name"], e["date"])
        if key not in seen:
            seen[key] = e
        else:
            # Prefer verified sources over casino scrapes
            if seen[key]["source"] == "casino_scrape" and e["source"] != "casino_scrape":
                seen[key] = e
    return list(seen.values())

# ── Main Scan ─────────────────────────────────────────────────────────────────

def run_scan(days_from: int = 30, days_to: int = 120) -> list:
    today     = datetime.today()
    date_from = (today + timedelta(days=days_from)).strftime("%Y-%m-%d")
    date_to   = (today + timedelta(days=days_to)).strftime("%Y-%m-%d")

    all_events = []

    # API sources
    for band in BANDS:
        all_events += fetch_bandsintown(band, date_from, date_to)
        all_events += fetch_ticketmaster(band, date_from, date_to)

    # Casino scrapes
    for venue in VENUES["casino_venues"]:
        all_events += scrape_casino_venue(venue)

    # Filter US + Canada only (Madrid Rule events handled separately)
    all_events = [e for e in all_events if e.get("country", "") in ("US", "CA", "United States", "Canada", "")]

    # Deduplicate
    all_events = deduplicate(all_events)

    # Tag everything
    for e in all_events:
        e["tags"] = build_tags(e)

    # Sort by date
    all_events.sort(key=lambda x: x["date"])

    return all_events

def run_weekend_query(override_date: Optional[str] = None) -> list:
    today    = datetime.today() if not override_date else datetime.strptime(override_date, "%Y-%m-%d")
    # Find next Friday
    days_until_friday = (4 - today.weekday()) % 7
    friday   = today + timedelta(days=days_until_friday)
    sunday   = friday + timedelta(days=2)

    date_from = friday.strftime("%Y-%m-%d")
    date_to   = sunday.strftime("%Y-%m-%d")

    events = run_scan(days_from=0, days_to=(sunday - today).days + 1)
    weekend = [e for e in events if date_from <= e["date"] <= date_to]

    # Rank: Home Turf > Family/Friends > Bucket List > Casino > Direct Flight > Road Trip
    def rank(e):
        tags = str(e.get("tags", ""))
        if "HOME TURF" in tags:       return 0
        if "FAMILY/FRIENDS" in tags:  return 1
        if "BUCKET LIST" in tags:     return 2
        if "CASINO" in tags:          return 3
        if "DIRECT FLIGHT" in tags:   return 4
        if "ROAD TRIP" in tags:       return 5
        return 6

    weekend.sort(key=rank)
    return weekend

def run_madrid_rule(city: str, country: str, date_from: str, date_to: str) -> list:
    """One-time international search — does NOT persist."""
    events = []
    for band in BANDS:
        slug = band["bandsintown_slug"]
        url  = f"https://rest.bandsintown.com/artists/{slug}/events"
        params = {"app_id": BIT_API_KEY, "date": f"{date_from},{date_to}"}
        try:
            r = json.loads(requests.get(url, params=params, timeout=10).text)
            for e in r:
                venue = e.get("venue", {})
                if country.lower() in venue.get("country", "").lower():
                    events.append({
                        "band":       band["display"],
                        "venue_name": venue.get("name", ""),
                        "city":       venue.get("city", ""),
                        "country":    venue.get("country", ""),
                        "date":       e.get("datetime", "")[:10],
                        "url":        e.get("url", ""),
                        "tags":       ["🌍 INTERNATIONAL"],
                        "source":     "madrid_rule"
                    })
        except:
            pass
    return events

# ── Formatting ────────────────────────────────────────────────────────────────

def format_sms(events: list, header: str = "🎸 NEW SHOWS") -> str:
    if not events:
        return "No new shows found matching your criteria."
    lines = [header]
    for e in events:
        tag_str  = " ".join(e.get("tags", []))
        date_str = e["date"]
        try:
            d = datetime.strptime(date_str, "%Y-%m-%d")
            date_str = d.strftime("%b %-d (%a)")
        except:
            pass
        verify = " ⚠️verify date" if e.get("needs_verification") else ""
        lines.append(f"{tag_str} {e['band']} — {e['venue_name']}, {e['city']} {e.get('state','')} — {date_str}{verify}")
    lines.append('\nReply "more [band name]" for ticket links + details.')
    return "\n".join(lines)

# ── Logging ───────────────────────────────────────────────────────────────────

def log_error(msg: str):
    with open(f"{BASE_DIR}/concert-tracker-errors.log", "a") as f:
        f.write(f"[{datetime.now().isoformat()}] {msg}\n")

# ── Entry Point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    mode = sys.argv[1] if len(sys.argv) > 1 else "scan"

    if mode == "scan":
        events = run_scan()
        print(format_sms(events))

    elif mode == "weekend":
        events = run_weekend_query()
        print(format_sms(events, header="🎸 THIS WEEKEND"))

    elif mode == "madrid":
        # Usage: python concert_tracker.py madrid "Madrid" "Spain" "2026-04-10" "2026-04-13"
        _, _, city, country, d_from, d_to = sys.argv
        events = run_madrid_rule(city, country, d_from, d_to)
        print(format_sms(events, header=f"🌍 SHOWS IN {country.upper()}"))
