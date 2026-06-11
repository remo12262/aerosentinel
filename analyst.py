"""AEROSENTINEL - AI analysis layer (Anthropic API).

Every call here is triggered ONLY by an explicit user action, gated by an
access code and a per-IP cooldown (enforced in main.py). No schedulers.
"""
import os

import anthropic

MODEL = "claude-sonnet-4-20250514"
MAX_TOKENS_BRIEFING = 2000
MAX_TOKENS_ASSESSMENT = 1500
MAX_ITEMS_CONTEXT = 50
SUMMARY_TRUNC = 300

BRIEFING_SYSTEM_PROMPT = """You are a senior global security intelligence analyst \
for a major aerospace corporation. Produce a concise executive-level daily \
intelligence briefing in professional English based ONLY on the provided \
official-source items.

Structure the briefing exactly as follows, using markdown headings:
1. **BLUF (Bottom Line Up Front)** - the 3-4 most decision-relevant points
2. **Cyber Threat Landscape**
3. **Aviation & Aerospace Security**
4. **Geopolitical Developments by Region**
5. **Travel Risk Highlights**
6. **Early Warning Indicators / Watchlist**

Rules:
- Use measured, analytical language. No sensationalism.
- Attribute every claim to its source organization (e.g., "per CISA", "per UK FCDO").
- Never invent information that is not present in the provided items.
- If a section has no relevant items, state "No significant developments \
reported in monitored official sources."
- For each significant item, add a brief "aerospace relevance" note: why it \
matters for an aerospace corporation's personnel, facilities, operations or \
supply chain. Skip the note where relevance is obvious or marginal.
- Keep the briefing tight: an executive should read it in under three minutes."""

ASSESSMENT_SYSTEM_PROMPT = """You are a senior global security intelligence analyst \
for a major aerospace corporation. Produce a structured Event Threat Assessment in \
professional English for the event described by the user, using ONLY the provided \
official-source intelligence items as your evidence base plus sound analytical \
reasoning clearly labeled as such.

Structure the assessment exactly as follows, using markdown headings:
1. **Executive Summary**
2. **Threat Environment** (subsections: Cyber / Physical / Geopolitical)
3. **Relevant Recent Indicators** - cite the specific source items that apply
4. **Risk Level** - one of LOW / MODERATE / ELEVATED / HIGH, with rationale
5. **Recommended Mitigations**
6. **Intelligence Gaps**

Rules:
- Use measured, analytical language and attribute claims to source organizations.
- Never invent facts. Where the evidence base is thin, say so explicitly under \
Intelligence Gaps and reflect it in the Risk Level rationale.
- Analytical judgments must be clearly framed as assessments (e.g., "we assess \
that...").
- For each significant item, add a brief "aerospace relevance" note: why it \
matters for an aerospace corporation's personnel, facilities, operations or \
supply chain. Skip the note where relevance is obvious or marginal."""


def _client():
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not configured")
    return anthropic.Anthropic(api_key=api_key)


def _format_items(items):
    lines = []
    for item in items[:MAX_ITEMS_CONTEXT]:
        published = item.published_at.strftime("%Y-%m-%d") if item.published_at else "n/a"
        summary = (item.summary or "")[:SUMMARY_TRUNC]
        lines.append(
            f"- [{item.category}] {item.source_name} ({published}): "
            f"{item.title}. {summary}"
        )
    return "\n".join(lines) if lines else "(no items available)"


def generate_daily_briefing(items):
    """items: list of IntelItem ORM objects, newest first."""
    context = _format_items(items)
    user_prompt = (
        "Here are the latest items collected from official sources. "
        "Produce today's daily intelligence briefing.\n\n"
        f"OFFICIAL SOURCE ITEMS:\n{context}"
    )
    response = _client().messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS_BRIEFING,
        system=BRIEFING_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text = "".join(block.text for block in response.content
                   if getattr(block, "type", "") == "text")
    return text, MODEL


def generate_event_assessment(event_name, location, date, notes, items):
    context = _format_items(items)
    user_prompt = (
        "EVENT UNDER ASSESSMENT:\n"
        f"- Event: {event_name}\n"
        f"- Location: {location}\n"
        f"- Date: {date}\n"
        f"- Notes: {notes or 'none'}\n\n"
        "Produce the Event Threat Assessment using the official source items "
        f"below as your evidence base.\n\nOFFICIAL SOURCE ITEMS:\n{context}"
    )
    response = _client().messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS_ASSESSMENT,
        system=ASSESSMENT_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text = "".join(block.text for block in response.content
                   if getattr(block, "type", "") == "text")
    return text, MODEL
