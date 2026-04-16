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

## CLI usage
- `python3 concert_tracker.py` runs the scheduled scan and sends the digest to Telegram
- `python3 concert_tracker.py links "Halestorm"` prints ticket links for matching events
- `python3 concert_tracker.py check-replies` polls Telegram for the latest new reply text and sends matching ticket links back
- `./run_reply_check.sh` is a cron-friendly wrapper for reply polling

## Reply polling state
- reply polling stores the latest processed Telegram `update_id` in `concerts/.state/telegram.json`
- `concerts/.state/` is local runtime state and is ignored by git
- `start`, `/start`, `help`, and `/help` return a short usage message
- queued new replies are processed in order, instead of only the latest one

## Telegram usage
- wait for the digest message
- reply with a band name from the digest to get ticket links
- you can also ask location questions like `Seattle`, `anything near Seattle this weekend?`, or `Phoenix next 6 months`
- you can ask travel-bucket questions like `what's local?`, `anything in family cities next 6 months?`, `what's worth a road trip this weekend?`, or `anything in direct-flight cities next month?`
- if you send `start` or `help`, the bot replies with usage instructions and examples
- for search-style questions, the bot may send a quick acknowledgment first and then the real result
- expected Telegram reply time is usually within about 2 minutes, based on the current polling schedule
