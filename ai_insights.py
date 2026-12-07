"""Optional AI layer: turns the numbers into a short manager-style summary.

Works only if ANTHROPIC_API_KEY is set. Without it, the app falls back to
rule-based insights from tracker.py, so the project still runs for anyone.
"""

import os

DEFAULT_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")


def ai_available() -> bool:
    if not os.getenv("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def ai_summary(report_markdown: str) -> str:
    """Ask Claude for 3-5 practical actions based on today's report."""
    import anthropic

    client = anthropic.Anthropic()
    prompt = (
        "You are a marketing analyst for a gold loan company in India. "
        "Below is today's lead report. Write 3 to 5 short, practical action points "
        "for the marketing executive: which ad sources to scale or cut, which branches "
        "to push for follow-ups, and anything unusual. Use simple English and bullet "
        "points. Do not repeat the whole report.\n\n" + report_markdown
    )
    response = client.messages.create(
        model=DEFAULT_MODEL,
        max_tokens=600,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text
