"""AEROSENTINEL - Global Security Intelligence Platform (demo).

FastAPI application. All AI calls are user-triggered, access-code gated and
rate-limited. No background jobs of any kind.
"""
import os
import time
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402
from sqlalchemy import desc, or_  # noqa: E402

import analyst  # noqa: E402
from database import Briefing, IntelItem, SessionLocal, init_db  # noqa: E402
from sources import SOURCES, fetch_all_sources  # noqa: E402

app = FastAPI(title="AEROSENTINEL", version="1.0",
              docs_url=None, redoc_url=None)

init_db()

COOLDOWN_SECONDS = 60
_last_ai_call_by_ip: dict[str, float] = {}


class BriefingRequest(BaseModel):
    access_code: str


class AssessmentRequest(BaseModel):
    access_code: str
    event_name: str
    location: str
    date: str
    notes: str = ""


def _check_access(access_code: str, request: Request):
    expected = os.getenv("DEMO_ACCESS_CODE")
    if not expected:
        raise HTTPException(status_code=503,
                            detail="DEMO_ACCESS_CODE is not configured on the server.")
    if access_code.strip() != expected:
        raise HTTPException(
            status_code=403,
            detail="Invalid access code. The code was provided in the presentation letter.")
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    last = _last_ai_call_by_ip.get(ip, 0.0)
    if now - last < COOLDOWN_SECONDS:
        wait = int(COOLDOWN_SECONDS - (now - last))
        raise HTTPException(status_code=429,
                            detail=f"Please wait {wait}s before the next AI request.")
    _last_ai_call_by_ip[ip] = now


@app.get("/")
def index():
    return FileResponse("static/index.html")


@app.get("/api/health")
def health():
    session = SessionLocal()
    try:
        count = session.query(IntelItem).count()
        last = (session.query(IntelItem)
                .order_by(desc(IntelItem.fetched_at)).first())
        return {
            "status": "operational",
            "utc_time": datetime.now(timezone.utc).isoformat(),
            "items_count": count,
            "sources_configured": len([s for s in SOURCES if s.get("enabled", True)]),
            "last_fetch": last.fetched_at.isoformat() if last else None,
        }
    finally:
        session.close()


@app.post("/api/refresh")
def refresh_sources():
    """Manual refresh of all official sources. Free of AI cost, no code needed."""
    report = fetch_all_sources()
    ok = sum(1 for r in report if r["status"] == "ok")
    new_items = sum(r["new_items"] for r in report)
    return {"sources_ok": ok, "sources_total": len(report),
            "new_items": new_items, "report": report}


@app.get("/api/items")
def list_items(category: str = "", q: str = "", limit: int = 100):
    limit = max(1, min(limit, 200))
    session = SessionLocal()
    try:
        query = session.query(IntelItem)
        if category and category != "all":
            query = query.filter(IntelItem.category == category)
        if q:
            like = f"%{q}%"
            query = query.filter(or_(IntelItem.title.ilike(like),
                                     IntelItem.summary.ilike(like)))
        items = (query.order_by(desc(IntelItem.published_at),
                                desc(IntelItem.fetched_at))
                 .limit(limit).all())
        return {"items": [i.to_dict() for i in items]}
    finally:
        session.close()


@app.post("/api/briefing")
def create_briefing(payload: BriefingRequest, request: Request):
    _check_access(payload.access_code, request)
    session = SessionLocal()
    try:
        items = (session.query(IntelItem)
                 .order_by(desc(IntelItem.published_at),
                           desc(IntelItem.fetched_at))
                 .limit(analyst.MAX_ITEMS_CONTEXT).all())
        if not items:
            raise HTTPException(status_code=400,
                                detail="No intelligence items in database. Run REFRESH SOURCES first.")
        try:
            content, model = analyst.generate_daily_briefing(items)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"AI analysis failed: {exc}")
        briefing = Briefing(briefing_type="daily",
                            input_context=f"{len(items)} items",
                            content=content, model_used=model)
        session.add(briefing)
        session.commit()
        session.refresh(briefing)
        return briefing.to_dict()
    finally:
        session.close()


@app.post("/api/assessment")
def create_assessment(payload: AssessmentRequest, request: Request):
    _check_access(payload.access_code, request)
    if not payload.event_name.strip() or not payload.location.strip():
        raise HTTPException(status_code=400,
                            detail="Event name and location are required.")
    session = SessionLocal()
    try:
        # naive keyword relevance: location/event tokens, fall back to latest items
        tokens = [t for t in (payload.location + " " + payload.event_name).split()
                  if len(t) > 3][:6]
        query = session.query(IntelItem)
        if tokens:
            conds = [IntelItem.title.ilike(f"%{t}%") for t in tokens]
            conds += [IntelItem.summary.ilike(f"%{t}%") for t in tokens]
            relevant = (query.filter(or_(*conds))
                        .order_by(desc(IntelItem.published_at)).limit(25).all())
        else:
            relevant = []
        latest = (session.query(IntelItem)
                  .order_by(desc(IntelItem.published_at),
                            desc(IntelItem.fetched_at)).limit(25).all())
        seen, items = set(), []
        for item in relevant + latest:
            if item.id not in seen:
                seen.add(item.id)
                items.append(item)
        if not items:
            raise HTTPException(status_code=400,
                                detail="No intelligence items in database. Run REFRESH SOURCES first.")
        try:
            content, model = analyst.generate_event_assessment(
                payload.event_name, payload.location, payload.date,
                payload.notes, items[:analyst.MAX_ITEMS_CONTEXT])
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"AI analysis failed: {exc}")
        briefing = Briefing(
            briefing_type="event_assessment",
            input_context=(f"Event: {payload.event_name} | Location: "
                           f"{payload.location} | Date: {payload.date}"),
            content=content, model_used=model)
        session.add(briefing)
        session.commit()
        session.refresh(briefing)
        return briefing.to_dict()
    finally:
        session.close()


@app.get("/api/briefings")
def list_briefings(limit: int = 10):
    limit = max(1, min(limit, 50))
    session = SessionLocal()
    try:
        rows = (session.query(Briefing)
                .order_by(desc(Briefing.created_at)).limit(limit).all())
        return {"briefings": [b.to_dict() for b in rows]}
    finally:
        session.close()


app.mount("/static", StaticFiles(directory="static"), name="static")
