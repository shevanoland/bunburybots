---
name: bunbury-concerts
description: Bunbury Concerts — part of The Bunbury Agency suite. Tracks a curated list of bands across all US/Canada tour dates, casino circuits, and festivals. Finds you reasons to escape your routine for a show. Tags shows by travel logistics from SEA. Supports on-demand weekend queries and the Madrid Rule for international travel.
---

## Purpose
Monitor ~30 curated bands for live show opportunities across the US and Canada. Every show is tracked regardless of location — then tagged with context to help the user decide whether to go. Casino circuit venues are scraped directly in addition to Ticketmaster and Bandsintown APIs.

## Behavior Modes

### Mode 1: Nightly Scan (Scheduled)
- Run every night at 8pm Pacific
- Query Ticketmaster + Bandsintown for all bands in `bands.json`
- Scrape casino venue pages listed in `venues.json`
- Filter: shows between 30–120 days from today
- Deduplicate across sources
- Only send SMS alert if NEW shows have appeared since last scan
- Format: one show per line with emoji tags (see tagging rules below)

### Mode 2: Weekend Query (On-Demand)
Triggered when user says anything like:
- "what's happening this weekend"
- "we're free Saturday"
- "anything good this weekend near [city]"

Logic:
- Pull all shows Friday–Sunday of the current week
- Include all US/Canada results from all sources
- Apply full tagging
- Return ranked: Home Turf > Family/Friend City > Bucket List Venue > Casino > Direct Flight > Road Trip

### Mode 3: The Madrid Rule (On-Demand)
Triggered when user says: "we're in [non-US/Canada city/country] this week/weekend"

Logic:
- One-time search only — do NOT add to permanent tracking
- Query Bandsintown for all bands in that country for the user's stated travel dates
- Return any matches with 🌍 INTERNATIONAL tag
- No SMS — respond inline to the conversation

## Tagging Rules
Apply ALL relevant tags to each show result:

🏠 HOME TURF        → venue is in PNW region or on bucket list venue list
👨‍👩‍👧 FAMILY/FRIENDS   → show city matches a family/friend city in config
🎰 CASINO           → venue is flagged as casino in venues.json
🎪 FESTIVAL         → multi-day event or known festival in festival_watchlist
✈️ DIRECT FLIGHT    → direct flights exist from SEA to that city (see airports.json)
🚗 ROAD TRIP        → within 300 miles of Seattle WA by drive
🏟️ BUCKET LIST      → venue is on the bucket list in venues.json
🌍 INTERNATIONAL    → show outside US/Canada (Madrid Rule only)

## SMS Format
Keep texts short. Example:

🎸 NEW SHOWS — [DATE RANGE]
🏟️✈️ Duran Duran — Red Rocks, Morrison CO — Aug 8 (Fri)
🎰👨‍👩‍👧 Howard Jones — Talking Stick, PHX — Aug 9 (Sat)
🏠 The Cure — Gorge Amphitheater, WA — Aug 10 (Sun)
Reply "more [band name]" for ticket links + details.

## Data Sources (in priority order)
1. Bandsintown API — primary source, best casino/small venue coverage
2. Ticketmaster Discovery API — major venues and festivals
3. Casino venue page scraper — see scrape targets in venues.json

## Notes
- Always correct band name spelling before API queries (see bands.json for canonical names)
- Bandsintown requires artist name slugs (lowercase, hyphens) — convert from bands.json
- Cache results for 6 hours to avoid rate limits
- If a show appears in multiple sources, merge into one result
- Log all scrape failures to concert-tracker-errors.log
