# Bunbury Concerts

This folder contains the first working prototype for the Bunbury Concerts agent.

## Modules
- `models.py` shared event model
- `normalize.py` canonicalization and dedupe
- `formatter.py` digest rendering
- `ticketmaster.py` Ticketmaster fetch client
- `casino_scraper.py` venue scraping stub
- `concert_tracker.py` orchestration entrypoint

## Status
This is a prototype scaffold. Ticketmaster access is wired for real API use. Casino scraping is intentionally conservative and will need venue-specific parsing rules as you expand it.
