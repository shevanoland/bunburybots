from datetime import date
from typing import Callable, List, Optional

from models import Event


def _within_window(event: Event, start_date: Optional[date], end_date: Optional[date]) -> bool:
    if not event.event_datetime:
        return False
    event_day = event.event_datetime.date()
    if start_date and event_day < start_date:
        return False
    if end_date and event_day > end_date:
        return False
    return True


def _bucket_predicate(bucket: str) -> tuple[str, Callable[[Event], bool]]:
    mapping = {
        "local": ("local/home turf", lambda e: e.is_home_turf),
        "family_city": ("family cities", lambda e: e.is_family_city),
        "road_trip": ("road trip range", lambda e: e.is_road_trip),
        "direct_flight": ("direct-flight cities", lambda e: e.is_direct_flight),
    }
    return mapping.get(bucket, (bucket, lambda e: False))


def find_bucket_matches(
    events: List[Event],
    bucket: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> tuple[str, List[Event]]:
    label, predicate = _bucket_predicate(bucket)
    matches = [event for event in events if predicate(event) and _within_window(event, start_date, end_date)]
    matches = sorted(matches, key=lambda e: (e.event_date or "9999-99-99", e.band_name.lower()))
    return label, matches


def render_bucket_matches(
    events: List[Event],
    bucket: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> str:
    label, matches = find_bucket_matches(events, bucket, start_date=start_date, end_date=end_date)
    if not matches:
        return "No luck. They've Bunburyed to the country."

    lines = ["Found it. Delightfully wicked, don't you think?", f"Watched bands in {label}:"]
    for event in matches:
        url = event.ticket_url or event.source_url or "No link available"
        location = f"{event.venue_name}, {event.city} {event.state_region}".strip()
        lines.append(f"- {event.band_name} — {event.display_date()} — {location} — {url}")
    return "\n".join(lines)
