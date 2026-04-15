import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    env_candidates = [
        os.path.join(os.path.dirname(__file__), ".env"),
        os.path.join(os.path.dirname(__file__), "..", ".env"),
    ]
    for env_path in env_candidates:
        env_path = os.path.abspath(env_path)
        if os.path.exists(env_path):
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, val = line.split("=", 1)
                        os.environ[key.strip()] = val.strip()
            break

import json
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List

from formatter import render_digest
from models import Event
from normalize import deduplicate, load_band_aliases
from ticketmaster import search_events
from casino_scraper import scrape_all
from telegram_send import send_telegram_message

BASE_DIR = Path(__file__).resolve().parent
SHARED_DIR = BASE_DIR.parent / "shared"


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_config() -> Dict[str, Any]:
    return {
        "bunbury": _load_json(SHARED_DIR / "bunbury-config.json"),
        "locations": _load_json(SHARED_DIR / "locations.json"),
        "travel": _load_json(SHARED_DIR / "travel-rules.json"),
        "bands": _load_json(BASE_DIR / "bands.json"),
        "venues": _load_json(BASE_DIR / "venues.json"),
        "festivals": _load_json(BASE_DIR / "festivals.json"),
    }


def _tag_event(event: Event, config: Dict[str, Any], madrid_rule_active: bool = False) -> Event:
    locations = config["locations"]
    travel = config["travel"]
    venues = config["venues"]
    festivals = config["festivals"]

    city = event.city.lower()
    state = event.state_region.upper()
    venue_name = event.venue_name.lower()
    title = event.event_title.lower()

    family_cities = {(c["city"].lower(), c["state"].upper()) for c in locations["family_friend_cities"]}
    home_turf = {name.lower() for name in locations.get("home_turf_regions", [])}
    direct_flight_cities = {name.lower() for name in travel.get("direct_flight_cities", [])}

    if (city, state) in family_cities:
        event.is_family_city = True
    if city in home_turf:
        event.is_home_turf = True
    if city in direct_flight_cities and not madrid_rule_active:
        event.is_direct_flight = True

    if not madrid_rule_active and city in {"seattle", "spokane", "yakima", "woodinville", "auburn", "george"}:
        event.is_road_trip = True

    for venue in venues["bucket_list_venues"]:
        if venue["name"].lower() in venue_name:
            event.is_bucket_list = True
            break

    for venue in venues["priority_casino_venues"]:
        if venue["name"].lower() in venue_name:
            event.is_casino = True
            break

    for festival in festivals["festival_watchlist"]:
        names = [festival["name"], *festival.get("aliases", [])]
        if any(name.lower() in title for name in names):
            event.is_festival = True
            break

    return event


def run_full_scan(mode: str = "scheduled") -> str | None:
    config = load_config()
    load_band_aliases(config["bands"])

    travel = config["travel"]
    min_days = travel["scan_window_days"]["min"]
    max_days = travel["scan_window_days"]["max"]
    madrid_rule_active = mode == "madrid"

    if mode == "weekend":
        start_date = date.today()
        end_date = date.today() + timedelta(days=travel["weekend_mode_window_days"])
    else:
        start_date = date.today() + timedelta(days=min_days)
        end_date = date.today() + timedelta(days=max_days)

    country_codes = ["US", "CA"] if not madrid_rule_active else None

    bands = [b for b in config["bands"]["bands"] if b.get("active")]
    watched_names = [b["name"] for b in bands]

    events: List[Event] = []
    for band in bands:
        try:
            events.extend(
                search_events(
                    band["ticketmaster_query"],
                    start_date=start_date,
                    end_date=end_date,
                    country_codes=country_codes,
                )
            )
        except Exception:
            continue

    events.extend(scrape_all(config["venues"]["priority_casino_venues"], watched_names))
    events = deduplicate([_tag_event(event, config, madrid_rule_active=madrid_rule_active) for event in events])
    return render_digest(events, mode=mode, madrid_rule_active=madrid_rule_active)


def run(mode: str = "scheduled", timeout_seconds: int = 60) -> str | None:
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(run_full_scan, mode)
        try:
            return future.result(timeout=timeout_seconds)
        except FuturesTimeout:
            return f"Scan timed out after {timeout_seconds} seconds"


if __name__ == "__main__":
    output = run(mode="scheduled")
    if output:
        print(output)
        try:
            result = send_telegram_message(output)
            print("\nTELEGRAM_SEND_OK")
            print(result)
        except Exception as exc:
            print(f"\nTELEGRAM_SEND_FAILED: {exc}")
