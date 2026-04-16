# Bunbury Agents

Prototype workspace for Bunbury Concerts, an OpenClaw agent that tracks a curated band list across the US and Canada using Ticketmaster and casino venue pages.

## Current prototype

This repo currently includes:
- shared config for locations and travel rules
- Bunbury Concerts config files
- initial Python modules for event models, normalization, formatting, Ticketmaster access, casino scraping, and orchestration

## Setup

1. Copy `.env.template` to `.env`
2. Fill in `TICKETMASTER_API_KEY`
3. Optionally fill in `TAVILY_API_KEY`
4. Run the prototype locally from the `concerts/` folder

## Notes

- Ticketmaster is the primary structured data source
- Casino venue scraping fills gaps for the casino circuit
- Tavily is optional for later enhancement, not required for the prototype
- Telegram digest replies can now be polled locally to return ticket links, with local update state stored under `concerts/.state/`
- Telegram replies currently arrive on a polling loop, so user-visible response time is usually within about 2 minutes
