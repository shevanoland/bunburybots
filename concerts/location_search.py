from datetime import date
from typing import List, Optional

from models import Event
from normalize import _slug


def _matches_city(event: Event, city: str, state_region: Optional[str] = None) -> bool:
    if _slug(event.city) != _slug(city):
        return False
    if state_region and event.state_region.upper() != state_region.upper():
        return False
    return True


def _within_window(event: Event, start_date: Optional[date], end_date: Optional[date]) -> bool:
    if not event.event_datetime:
        return False
    event_day = event.event_datetime.date()
    if start_date and event_day < start_date:
        return False
    if end_date and event_day > end_date:
        return False
    return True


def find_location_matches(
    events: List[Event],
    city: str,
    state_region: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> List[Event]:
    matches = [
        event
        for event in events
        if _matches_city(event, city, state_region=state_region)
        and _within_window(event, start_date=start_date, end_date=end_date)
    ]
    return sorted(matches, key=lambda e: (e.event_date or "9999-99-99", e.band_name.lower()))


def render_location_matches(
    events: List[Event],
    city: str,
    state_region: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> str:
    matches = find_location_matches(events, city, state_region=state_region, start_date=start_date, end_date=end_date)
    place = f"{city}, {state_region}" if state_region else city

    if not matches:
        return "No luck. They've Bunburyed to the country."

    lines = ["Found it. Delightfully wicked, don't you think?", f"Watched bands playing in {place}:"]
    for event in matches:
        url = event.ticket_url or event.source_url or "No link available"
        lines.append(f"- {event.band_name} — {event.display_date()} — {event.venue_name} — {url}")
    return "\n".join(lines)
