"""AEROSENTINEL - Official sources registry and fetch logic.

All sources are official/institutional public feeds. Fetching is ALWAYS
triggered manually by the user (no schedulers, no background jobs).
"""
import time
from datetime import datetime, timezone

import feedparser
import httpx

from database import IntelItem, SessionLocal, prune_old_items

USER_AGENT = "AEROSENTINEL-demo/1.0 (+global security intelligence demo)"
TIMEOUT = 15.0
MAX_PER_SOURCE = 25

# type: 'rss' (feedparser), 'cisa_kev', 'reliefweb', 'gdelt'
SOURCES = [
    {
        "id": "cisa_advisories",
        "name": "CISA Cybersecurity Advisories",
        "organization": "US Cybersecurity & Infrastructure Security Agency",
        "url": "https://www.cisa.gov/cybersecurity-advisories/all.xml",
        "type": "rss",
        "category": "cyber",
    },
    {
        "id": "cisa_kev",
        "name": "CISA Known Exploited Vulnerabilities",
        "organization": "US Cybersecurity & Infrastructure Security Agency",
        "url": "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
        "type": "cisa_kev",
        "category": "cyber",
    },
    {
        # Disabled: ENISA discontinued its RSS feeds with its 2025 site
        # redesign and has not announced a replacement
        # (https://www.enisa.europa.eu/rss-feeds-discontinued-new-subscription-mechanism-coming-soon).
        "id": "enisa_news",
        "name": "ENISA News",
        "organization": "EU Agency for Cybersecurity",
        "url": "https://www.enisa.europa.eu/media/news-items/news-wires/RSS",
        "type": "rss",
        "category": "cyber",
        "enabled": False,
    },
    {
        "id": "state_dept_advisories",
        "name": "US State Dept Travel Advisories",
        "organization": "US Department of State",
        "url": "https://travel.state.gov/_res/rss/TAsTWs.xml",
        "type": "rss",
        "category": "travel_advisory",
    },
    {
        "id": "fcdo_travel",
        "name": "UK FCDO Foreign Travel Advice",
        "organization": "UK Foreign, Commonwealth & Development Office",
        "url": "https://www.gov.uk/foreign-travel-advice.atom",
        "type": "rss",
        "category": "travel_advisory",
    },
    {
        "id": "easa_news",
        "name": "EASA Newsroom",
        "organization": "EU Aviation Safety Agency",
        "url": "https://www.easa.europa.eu/en/newsroom-and-events/news/feed.xml",
        "type": "rss",
        "category": "aviation_safety",
    },
    {
        "id": "faa_news",
        "name": "FAA Newsroom",
        "organization": "US Federal Aviation Administration",
        "url": "https://www.faa.gov/rss.xml",
        "type": "rss",
        "category": "aviation_safety",
    },
    {
        # Disabled: NATO has retired its old "natolive" RSS endpoints and no
        # current public RSS feed could be located on nato.int.
        "id": "nato_news",
        "name": "NATO News",
        "organization": "North Atlantic Treaty Organization",
        "url": "https://www.nato.int/cps/rss/en/natolive/news.rss",
        "type": "rss",
        "category": "geopolitical",
        "enabled": False,
    },
    {
        # Disabled: ReliefWeb API v1 was shut down (410 Gone) and v2 has
        # required a pre-approved "appname" since 1 Nov 2025
        # (https://apidoc.reliefweb.int/). Re-enable once an appname is
        # approved and the URL below is migrated to /v2/reports.
        "id": "reliefweb",
        "name": "ReliefWeb Situation Reports",
        "organization": "UN OCHA",
        "url": ("https://api.reliefweb.int/v1/reports?appname=aerosentinel"
                "&limit=20&sort[]=date:desc&fields[include][]=title"
                "&fields[include][]=url&fields[include][]=date"
                "&fields[include][]=source"),
        "type": "reliefweb",
        "category": "humanitarian",
        "enabled": False,
    },
    {
        "id": "gdelt_aero",
        "name": "GDELT Global Monitor (aerospace security)",
        "organization": "GDELT Project",
        "url": ("https://api.gdeltproject.org/api/v2/doc/doc?"
                "query=(aviation%20OR%20aerospace)%20security"
                "&mode=artlist&maxrecords=20&format=json&timespan=3d"),
        "type": "gdelt",
        "category": "geopolitical",
    },
]


def _parse_date(value):
    if not value:
        return None
    if isinstance(value, time.struct_time):
        try:
            return datetime.fromtimestamp(time.mktime(value), tz=timezone.utc)
        except Exception:
            return None
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d",
                "%Y%m%dT%H%M%SZ"):
        try:
            dt = datetime.strptime(str(value), fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue
    return None


def _clean(text, limit=600):
    if not text:
        return ""
    # strip basic HTML tags
    import re
    text = re.sub(r"<[^>]+>", " ", str(text))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _items_from_rss(source, raw_bytes):
    feed = feedparser.parse(raw_bytes)
    items = []
    for entry in feed.entries[:MAX_PER_SOURCE]:
        link = entry.get("link") or ""
        title = _clean(entry.get("title"), 300)
        if not link or not title:
            continue
        items.append({
            "title": title,
            "summary": _clean(entry.get("summary") or entry.get("description")),
            "link": link,
            "published_at": _parse_date(entry.get("published_parsed")
                                        or entry.get("updated_parsed")),
        })
    return items


def _items_from_cisa_kev(source, response):
    data = response.json()
    items = []
    vulns = sorted(data.get("vulnerabilities", []),
                   key=lambda v: v.get("dateAdded", ""), reverse=True)
    for v in vulns[:MAX_PER_SOURCE]:
        cve = v.get("cveID", "")
        if not cve:
            continue
        items.append({
            "title": f"KEV: {cve} - {_clean(v.get('vulnerabilityName'), 200)}",
            "summary": _clean(
                f"{v.get('vendorProject', '')} {v.get('product', '')}: "
                f"{v.get('shortDescription', '')} Required action: "
                f"{v.get('requiredAction', '')}"),
            "link": f"https://nvd.nist.gov/vuln/detail/{cve}",
            "published_at": _parse_date(v.get("dateAdded")),
        })
    return items


def _items_from_reliefweb(source, response):
    data = response.json()
    items = []
    for entry in data.get("data", [])[:MAX_PER_SOURCE]:
        fields = entry.get("fields", {})
        url = fields.get("url", "")
        title = _clean(fields.get("title"), 300)
        if not url or not title:
            continue
        src_names = ", ".join(s.get("name", "") for s in fields.get("source", []))
        items.append({
            "title": title,
            "summary": _clean(f"Source: {src_names}") if src_names else "",
            "link": url,
            "published_at": _parse_date((fields.get("date") or {}).get("created", "")[:19] + "Z"
                                        if (fields.get("date") or {}).get("created") else None),
        })
    return items


def _items_from_gdelt(source, response):
    data = response.json()
    items = []
    for art in data.get("articles", [])[:MAX_PER_SOURCE]:
        url = art.get("url", "")
        title = _clean(art.get("title"), 300)
        if not url or not title:
            continue
        items.append({
            "title": title,
            "summary": _clean(f"{art.get('domain', '')} ({art.get('sourcecountry', '')})"),
            "link": url,
            "published_at": _parse_date(art.get("seendate")),
        })
    return items


PARSERS = {
    "cisa_kev": _items_from_cisa_kev,
    "reliefweb": _items_from_reliefweb,
    "gdelt": _items_from_gdelt,
}


def fetch_all_sources():
    """Fetch every source, store new items, return a per-source report.

    Called ONLY from the manual /api/refresh endpoint.
    """
    report = []
    session = SessionLocal()
    headers = {"User-Agent": USER_AGENT}
    try:
        with httpx.Client(timeout=TIMEOUT, headers=headers,
                          follow_redirects=True) as client:
            for source in SOURCES:
                if not source.get("enabled", True):
                    continue
                entry = {"id": source["id"], "name": source["name"],
                         "status": "ok", "new_items": 0, "error": None}
                try:
                    resp = client.get(source["url"])
                    resp.raise_for_status()
                    if source["type"] == "rss":
                        items = _items_from_rss(source, resp.content)
                    else:
                        items = PARSERS[source["type"]](source, resp)
                    new_count = 0
                    for item in items:
                        exists = session.query(IntelItem).filter(
                            IntelItem.link == item["link"]).first()
                        if exists:
                            continue
                        session.add(IntelItem(
                            source_id=source["id"],
                            source_name=source["name"],
                            category=source["category"],
                            title=item["title"],
                            summary=item["summary"],
                            link=item["link"],
                            published_at=item["published_at"],
                        ))
                        new_count += 1
                    session.commit()
                    entry["new_items"] = new_count
                except Exception as exc:  # one failing source must not block others
                    session.rollback()
                    entry["status"] = "error"
                    entry["error"] = str(exc)[:200]
                report.append(entry)
        prune_old_items(session)
    finally:
        session.close()
    return report
