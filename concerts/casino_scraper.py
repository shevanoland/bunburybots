import re
from html import unescape
from typing import Dict, List
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from models import Event

USER_AGENT = "Mozilla/5.0 (compatible; BunburyConcerts/0.1)"
REQUEST_TIMEOUT_SECONDS = 10
DOWNGRADE_TERMS = ["tribute", "cover", "salute", "celebrates", "a night of", "the music of"]
DISQUALIFYING_TERMS = ["presents", "vs."] + DOWNGRADE_TERMS
SHORT_NAME_BANDS = {"sting", "yes"}
STRUCTURED_CLASS_HINTS = ["event", "title", "show", "entertainment", "headline"]
CONTAINER_HINTS = ["event", "entertainment"]
TITLE_TAG_PATTERN = re.compile(
    r"<(h[2-4])\b[^>]*>(.*?)</\1>",
    re.IGNORECASE | re.DOTALL,
)
CLASS_TAG_PATTERN = re.compile(
    r"<([a-z0-9]+)\b[^>]*(?:class|id)=['\"][^'\"]*(?:event|title|show|headline|entertainment)[^'\"]*['\"][^>]*>(.*?)</\1>",
    re.IGNORECASE | re.DOTALL,
)
FALLBACK_CONTAINER_PATTERN = re.compile(
    r"<([a-z0-9]+)\b[^>]*(?:class|id)=['\"][^'\"]*(?:event|entertainment)[^'\"]*['\"][^>]*>(.*?)</\1>",
    re.IGNORECASE | re.DOTALL,
)
INNER_TEXT_PATTERN = re.compile(r"<(li|p)\b[^>]*>(.*?)</\1>", re.IGNORECASE | re.DOTALL)
NEXT_P_TAG_PATTERN = re.compile(r"<p\b[^>]*>(.*?)</p>", re.IGNORECASE | re.DOTALL)
HREF_PATTERN = re.compile(r'href=["\']([^"\']+)["\']', re.IGNORECASE)
EVENT_HREF_PATTERN = re.compile(r'href=["\']([^"\']+/agua-event/[^"\']+)["\']', re.IGNORECASE)
AGUA_CARD_PATTERN = re.compile(
    r'<div class="wp-block-toolset-blocks-container tb-container flex-column ag-shadow-hover"[^>]*>(.*?)</div>\s*</div>\s*</div>',
    re.IGNORECASE | re.DOTALL,
)
DATE_PATTERN = re.compile(
    r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)?\s*(?:,\s*)?(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:,\s*\d{4})?\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b|\b\d{4}-\d{2}-\d{2}\b",
    re.IGNORECASE,
)
SIBLING_DATE_PATTERN = re.compile(
    r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+\w+ \d{1,2}",
    re.IGNORECASE,
)


def fetch_page(url: str) -> str:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return response.read().decode("utf-8", errors="ignore")


def _clean_html_fragment(text: str) -> str:
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    return " ".join(text.split()).strip()


def _extract_nearby_date(fragment: str) -> str | None:
    match = DATE_PATTERN.search(_clean_html_fragment(fragment))
    if match:
        return match.group(0)
    return None


def _extract_sibling_p_date(html: str, end_pos: int) -> str | None:
    sibling_region = html[end_pos : min(len(html), end_pos + 3000)]
    # Strip style and script blocks before scanning for sibling <p> tags
    sibling_region = re.sub(r"<style.*?</style>", " ", sibling_region, flags=re.DOTALL | re.IGNORECASE)
    sibling_region = re.sub(r"<script.*?</script>", " ", sibling_region, flags=re.DOTALL | re.IGNORECASE)
    matches = list(NEXT_P_TAG_PATTERN.finditer(sibling_region))[:6]
    for match in matches:
        text = _clean_html_fragment(match.group(1))
        if SIBLING_DATE_PATTERN.search(text):
            return text
    return None


def _extract_structured_titles(html: str, base_url: str) -> List[Dict[str, str]]:
    titles: List[Dict[str, str]] = []
    seen = set()

    def add_entry(text: str, nearby_html: str) -> None:
        cleaned = _clean_html_fragment(text)
        if not (5 <= len(cleaned) <= 200):
            return
        entry_key = (cleaned, nearby_html[:200])
        if entry_key in seen:
            return
        seen.add(entry_key)
        entry: Dict[str, str] = {"title": cleaned}
        nearby_date = _extract_nearby_date(nearby_html)
        if nearby_date:
            entry["raw_date_text"] = nearby_date
        href_match = None
        event_href_matches = list(EVENT_HREF_PATTERN.finditer(nearby_html))
        if event_href_matches:
            href_match = event_href_matches[-1]
        else:
            href_matches = list(HREF_PATTERN.finditer(nearby_html))
            if href_matches:
                href_match = href_matches[-1]
        if href_match:
            entry["source_url"] = urljoin(base_url, href_match.group(1))
        titles.append(entry)

    for match in TITLE_TAG_PATTERN.finditer(html):
        start, end = match.span()
        nearby_html = html[max(0, start - 2500): min(len(html), end + 500)]
        sibling_date = _extract_sibling_p_date(html, end)
        add_entry(match.group(2), sibling_date or nearby_html)

    for match in CLASS_TAG_PATTERN.finditer(html):
        start, end = match.span()
        nearby_html = html[max(0, start - 2500): min(len(html), end + 500)]
        add_entry(match.group(2), nearby_html)

    for container_match in FALLBACK_CONTAINER_PATTERN.finditer(html):
        container_html = container_match.group(2)
        for inner_match in INNER_TEXT_PATTERN.finditer(container_html):
            add_entry(inner_match.group(2), container_html)

    return titles


def _extract_agua_caliente_cards(html: str, base_url: str) -> List[Dict[str, str]]:
    titles: List[Dict[str, str]] = []
    seen = set()

    for match in AGUA_CARD_PATTERN.finditer(html):
        card_html = match.group(1)
        href_match = EVENT_HREF_PATTERN.search(card_html)
        if not href_match:
            continue

        title_match = re.search(r'alt=["\']([^"\']+)["\']', card_html, re.IGNORECASE)
        if not title_match:
            title_match = re.search(r'<h[2-4]\b[^>]*>(.*?)</h[2-4]>', card_html, re.IGNORECASE | re.DOTALL)
        if not title_match:
            continue

        title = _clean_html_fragment(title_match.group(1))
        if not title or title in seen:
            continue
        seen.add(title)

        entry: Dict[str, str] = {
            "title": title,
            "source_url": urljoin(base_url, href_match.group(1)),
        }
        nearby_date = _extract_nearby_date(card_html)
        if nearby_date:
            entry["raw_date_text"] = nearby_date
        titles.append(entry)

    return titles


def _is_disqualified_title(title: str) -> bool:
    lower_title = title.lower()
    return any(term in lower_title for term in DISQUALIFYING_TERMS)


def _is_downgraded_title(title: str) -> bool:
    lower_title = title.lower()
    return any(term in lower_title for term in DOWNGRADE_TERMS)


def _band_matches_title(title: str, band_name: str) -> bool:
    if not title or not band_name:
        return False

    lower_title = title.lower()
    lower_band = band_name.lower()

    if lower_band in SHORT_NAME_BANDS:
        return re.search(rf"\b{re.escape(lower_band)}\b", lower_title) is not None

    return lower_band in lower_title


def scrape_venue(venue: Dict, watched_bands: List[str]) -> List[Event]:
    url = venue.get("events_url")
    if not url:
        return []

    html = fetch_page(url)
    entries = _extract_agua_caliente_cards(html, url) if "aguacalientecasinos.com" in url else _extract_structured_titles(html, url)
    band_lookup = {band.lower(): band for band in watched_bands}
    found: List[Event] = []

    for entry in entries:
        title = unescape(entry["title"].strip())
        if not title or _is_disqualified_title(title):
            continue

        raw_date_text = entry.get("raw_date_text")
        source_url = entry.get("source_url") or url

        for _, canonical_band in band_lookup.items():
            if _band_matches_title(title, canonical_band):
                event = Event(
                    band_name=canonical_band,
                    event_title=title,
                    venue_name=venue.get("name", "Unknown venue"),
                    city=venue.get("city", ""),
                    state_region=venue.get("state", ""),
                    country="US",
                    raw_date_text=raw_date_text,
                    source="casino_scraper",
                    source_url=source_url,
                    confidence=0.55,
                    is_casino=True,
                    needs_verification=True,
                )
                found.append(event)
                break
    return found


def scrape_all(venues: List[Dict], watched_bands: List[str]) -> List[Event]:
    events: List[Event] = []
    for venue in venues:
        try:
            events.extend(scrape_venue(venue, watched_bands))
        except Exception:
            continue
    return events
