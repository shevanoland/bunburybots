from typing import List

from models import Event
from normalize import canonicalize_band


def find_matching_events(events: List[Event], band_name: str) -> List[Event]:
    target = canonicalize_band(band_name)
    matches = [event for event in events if canonicalize_band(event.band_name) == target]
    return sorted(matches, key=lambda e: (e.event_date or "9999-99-99", e.venue_name.lower(), e.city.lower()))


def render_ticket_links(events: List[Event], band_name: str) -> str:
    matches = find_matching_events(events, band_name)
    if not matches:
        return "No luck. They've Bunburyed to the country."

    lines = [f"Found it. Delightfully wicked, don't you think?", f"Ticket links for {matches[0].band_name}:"]
    for event in matches:
        location = f"{event.venue_name}, {event.city} {event.state_region}".strip()
        date_str = event.display_date()
        url = event.ticket_url or event.source_url or "No link available"
        lines.append(f"- {date_str} — {location} — {url}")
    return "\n".join(lines)
