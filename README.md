# AEROSENTINEL

**Global Security Intelligence Platform — Official Sources Only (Demonstration)**

AEROSENTINEL is a demonstration intelligence platform for the aerospace sector.
It collects items exclusively from **official, institutional public sources** and
generates executive-level intelligence products in English using AI analysis
(Anthropic Claude), strictly on user request.

> Demo built by **Remo Pulcini**. Not affiliated with or endorsed by Boeing.

## What it does

- **Intelligence Feed** — aggregates and categorizes items from official feeds:
  CISA (advisories + Known Exploited Vulnerabilities), ENISA, EASA, FAA,
  US State Department and UK FCDO travel advisories, NATO, UN OCHA ReliefWeb,
  and the GDELT global monitor.
- **Daily Intelligence Briefing** — one click produces an executive briefing
  (BLUF, cyber threat landscape, aviation security, geopolitical developments,
  travel risk, early warning watchlist), attributed to source organizations.
- **Event Threat Assessment** — structured assessment (threat environment,
  indicators, risk level, mitigations, intelligence gaps) for a specific event,
  e.g. an international air show or an executive off-site.
- **Briefing Archive** — every generated product is stored and retrievable.

## Design principles

- **Official sources only.** No scraping, no unverified media.
- **Human-triggered AI.** No schedulers or background jobs: every AI call is an
  explicit user action, gated by an access code and a per-IP cooldown.
- **Attribution and honesty.** The analyst model is instructed to attribute every
  claim to its source organization and never to invent information.

## Stack

FastAPI · SQLAlchemy (SQLite by default, PostgreSQL-ready via `DATABASE_URL`) ·
vanilla HTML/CSS/JS frontend · Anthropic API · deployable on Render.

## Run locally

```bash
pip install -r requirements.txt
cp .env.example .env   # then set ANTHROPIC_API_KEY and DEMO_ACCESS_CODE
uvicorn main:app --reload
```

Open http://127.0.0.1:8000 — press **REFRESH SOURCES**, then generate a briefing
with your access code.

## Deploy on Render

1. Push this repository to GitHub.
2. Create a new **Web Service** on Render from the repo.
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
5. Set environment variables: `ANTHROPIC_API_KEY`, `DEMO_ACCESS_CODE`.

Note: with SQLite on Render's free tier the database resets on each deploy or
restart — acceptable for a demo (just press REFRESH SOURCES again). Set
`DATABASE_URL` to a PostgreSQL instance (e.g. Neon) for persistence.

## License

Demonstration project. All collected content remains the property of the
respective source organizations.
