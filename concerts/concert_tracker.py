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

from bucket_search import render_bucket_matches
from formatter import render_digest
from location_search import render_location_matches
from models import Event
from normalize import deduplicate, load_band_aliases, normalize_event
from query_parser import parse_user_query
from ticketmaster import search_events
from casino_scraper import scrape_all
from state_store import load_state, save_state
from telegram_send import send_telegram_message
from telegram_poll import extract_band_replies, get_updates
from ticket_links import render_ticket_links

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


def get_help_reply() -> str:
    return (
        "I'm Bunbury. I help you escape to the best shows.\n"
        "Reply with a band name for ticket links, or ask about places and travel buckets.\n"
        "Replies usually arrive within about 2 minutes.\n"
        "Examples:\n"
        "- Halestorm\n"
        "- Rancho Mirage next 6 months\n"
        "- anything in family cities next 6 months?\n"
        "- what's local this weekend?"
    )


def get_working_reply() -> str:
    return "Consulting the diary. One must have something sensational to read."


def _build_search_dataset(start_date: date | None = None, end_date: date | None = None) -> tuple[Dict[str, Any], List[Event]]:
    config = load_config()
    load_band_aliases(config["bands"])

    travel = config["travel"]
    min_days = travel["scan_window_days"]["min"]
    max_days = travel["scan_window_days"]["max"]
    start_date = start_date or (date.today() + timedelta(days=min_days))
    end_date = end_date or (date.today() + timedelta(days=max_days))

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
                    country_codes=["US", "CA"],
                )
            )
        except Exception:
            continue

    events.extend(scrape_all(config["venues"]["priority_casino_venues"], watched_names))
    events = deduplicate([normalize_event(_tag_event(event, config)) for event in events])
    return config, events


def get_ticket_links_reply(band_name: str, mode: str = "scheduled") -> str:
    _, events = _build_search_dataset()
    return render_ticket_links(events, band_name)


def get_search_reply(text: str) -> str:
    config, events = _build_search_dataset(start_date=date.today(), end_date=date.today() + timedelta(days=180))
    parsed = parse_user_query(text, config["locations"])
    if parsed.kind == "bucket_search" and parsed.bucket:
        return render_bucket_matches(
            events,
            parsed.bucket,
            start_date=parsed.start_date,
            end_date=parsed.end_date,
        )
    if parsed.kind == "location_search" and parsed.city:
        return render_location_matches(
            events,
            parsed.city,
            state_region=parsed.state_region,
            start_date=parsed.start_date,
            end_date=parsed.end_date,
        )
    return render_ticket_links(events, text)


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 2 and sys.argv[1] == "links":
        output = get_ticket_links_reply(" ".join(sys.argv[2:]))
        print(output)
    elif len(sys.argv) > 1 and sys.argv[1] == "check-replies":
        chat_id = os.environ.get("TELEGRAM_CHAT_ID")
        state = load_state()
        offset = int(state.get("last_update_id") or os.environ.get("TELEGRAM_LAST_UPDATE_ID", "0") or "0")
        updates = get_updates(offset=offset + 1 if offset else None)
        latest_update_id, reply_items = extract_band_replies(updates, expected_chat_id=chat_id)
        for reply_item in reply_items:
            if reply_item["type"] == "help":
                reply = get_help_reply()
                print(reply)
                result = send_telegram_message(reply, chat_id=chat_id)
                print("\nTELEGRAM_REPLY_SEND_OK")
                print(result)
                continue

            working_reply = get_working_reply()
            print(working_reply)
            working_result = send_telegram_message(working_reply, chat_id=chat_id)
            print("\nTELEGRAM_WORKING_SEND_OK")
            print(working_result)

            reply = get_search_reply(reply_item["text"])
            print(reply)
            result = send_telegram_message(reply, chat_id=chat_id)
            print("\nTELEGRAM_REPLY_SEND_OK")
            print(result)
        if latest_update_id is not None:
            save_state({"last_update_id": latest_update_id})
            print(f"\nLATEST_UPDATE_ID={latest_update_id}")
    else:
        output = run(mode="scheduled")
        if output:
            print(output)
            try:
                result = send_telegram_message(output)
                print("\nTELEGRAM_SEND_OK")
                print(result)
            except Exception as exc:
                print(f"\nTELEGRAM_SEND_FAILED: {exc}")
