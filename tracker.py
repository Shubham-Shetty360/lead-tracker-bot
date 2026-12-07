"""Core logic for the Lead Tracker & Follow-up Bot.

Everything here is plain pandas, so it can be used from the Streamlit app,
from the daily report script, or from a notebook.
"""

from __future__ import annotations

import numbers
from datetime import date
from urllib.parse import quote

import pandas as pd

OPEN_STATUSES = ["New", "Contacted", "Visit Scheduled", "Visited"]
CLOSED_STATUSES = ["Converted", "Lost"]
ALL_STATUSES = OPEN_STATUSES + CLOSED_STATUSES

LEAD_COLUMNS = [
    "lead_id", "created_date", "customer_name", "phone", "branch", "source",
    "loan_amount", "status", "last_updated", "notes",
]
BRANCH_COLUMNS = ["branch", "manager_name", "manager_phone", "manager_email", "city"]


# --------------------------------------------------------------------------- #
# Loading and checking data
# --------------------------------------------------------------------------- #
def _check_columns(df: pd.DataFrame, required: list[str], name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{name} file is missing columns: {', '.join(missing)}")


def load_leads(source) -> pd.DataFrame:
    """Read a leads CSV (path or uploaded file) and clean it."""
    df = pd.read_csv(source, dtype={"phone": str})
    df.columns = [c.strip().lower() for c in df.columns]
    _check_columns(df, LEAD_COLUMNS, "Leads")

    df["created_date"] = pd.to_datetime(df["created_date"], errors="coerce").dt.date
    df["last_updated"] = pd.to_datetime(df["last_updated"], errors="coerce").dt.date
    df["last_updated"] = df["last_updated"].fillna(df["created_date"])
    df["loan_amount"] = pd.to_numeric(df["loan_amount"], errors="coerce").fillna(0)
    for col in ["branch", "source", "status", "customer_name"]:
        df[col] = df[col].astype(str).str.strip()
    df["notes"] = df["notes"].fillna("")
    return df


def load_branches(source) -> pd.DataFrame:
    df = pd.read_csv(source, dtype={"manager_phone": str})
    df.columns = [c.strip().lower() for c in df.columns]
    _check_columns(df, BRANCH_COLUMNS, "Branches")
    df["branch"] = df["branch"].astype(str).str.strip()
    return df


def latest_date(leads: pd.DataFrame) -> date:
    """Most recent update in the data (handy as the 'as of' date for sample data)."""
    return max(leads["last_updated"].max(), leads["created_date"].max())


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #
def _rate(part: float, whole: float) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def funnel_summary(leads: pd.DataFrame) -> dict:
    total = len(leads)
    converted = int((leads["status"] == "Converted").sum())
    lost = int((leads["status"] == "Lost").sum())
    return {
        "total_leads": total,
        "open_leads": int(leads["status"].isin(OPEN_STATUSES).sum()),
        "converted": converted,
        "lost": lost,
        "conversion_rate": _rate(converted, total),
        "loan_value_converted": float(
            leads.loc[leads["status"] == "Converted", "loan_amount"].sum()
        ),
        "status_counts": leads["status"].value_counts().reindex(ALL_STATUSES, fill_value=0),
    }


def by_source(leads: pd.DataFrame) -> pd.DataFrame:
    g = leads.assign(is_converted=leads["status"] == "Converted").groupby("source")
    out = pd.DataFrame({
        "leads": g.size(),
        "converted": g["is_converted"].sum().astype(int),
    })
    out["conversion_%"] = [_rate(c, t) for c, t in zip(out["converted"], out["leads"])]
    out["loan_value_converted"] = (
        leads[leads["status"] == "Converted"].groupby("source")["loan_amount"].sum()
    ).reindex(out.index, fill_value=0)
    return out.sort_values("leads", ascending=False)


def stale_leads(leads: pd.DataFrame, as_of: date, stale_days: int = 2) -> pd.DataFrame:
    """Open leads that the branch has not updated for `stale_days` days or more."""
    open_leads = leads[leads["status"].isin(OPEN_STATUSES)].copy()
    open_leads["days_since_update"] = open_leads["last_updated"].apply(
        lambda d: (as_of - d).days
    )
    stale = open_leads[open_leads["days_since_update"] >= stale_days]
    return stale.sort_values(["branch", "days_since_update"], ascending=[True, False])


def by_branch(leads: pd.DataFrame, as_of: date, stale_days: int = 2) -> pd.DataFrame:
    g = leads.assign(
        is_converted=leads["status"] == "Converted",
        is_open=leads["status"].isin(OPEN_STATUSES),
    ).groupby("branch")
    out = pd.DataFrame({
        "leads": g.size(),
        "open": g["is_open"].sum().astype(int),
        "converted": g["is_converted"].sum().astype(int),
    })
    out["conversion_%"] = [_rate(c, t) for c, t in zip(out["converted"], out["leads"])]
    stale_counts = stale_leads(leads, as_of, stale_days).groupby("branch").size()
    out["pending_update"] = stale_counts.reindex(out.index, fill_value=0).astype(int)
    return out.sort_values("pending_update", ascending=False)


# --------------------------------------------------------------------------- #
# Follow-up messages
# --------------------------------------------------------------------------- #
def whatsapp_link(phone: str, text: str) -> str:
    """Click-to-chat link. Opens WhatsApp with the message typed in; you press send."""
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    if len(digits) == 10:  # Indian mobile without country code
        digits = "91" + digits
    return f"https://wa.me/{digits}?text={quote(text)}"


def followup_message(branch: str, manager_name: str, stale: pd.DataFrame,
                     as_of: date, max_lines: int = 10) -> str:
    first_name = str(manager_name).split()[0] if manager_name else "Team"
    lines = [
        f"Hi {first_name}, quick lead update request for {branch} branch "
        f"({as_of:%d %b %Y}).",
        "",
        f"These {len(stale)} leads have no update yet:",
    ]
    for i, row in enumerate(stale.head(max_lines).itertuples(), start=1):
        lines.append(
            f"{i}. {row.customer_name} ({row.lead_id}) - {row.status}, "
            f"no update for {row.days_since_update} days"
        )
    if len(stale) > max_lines:
        lines.append(f"...and {len(stale) - max_lines} more.")
    lines += [
        "",
        "Please share the latest status (contacted / visit fixed / converted / lost) "
        "by end of day. Thank you!",
    ]
    return "\n".join(lines)


def build_followups(leads: pd.DataFrame, branches: pd.DataFrame,
                    as_of: date, stale_days: int = 2) -> list[dict]:
    """One follow-up per branch that has pending leads."""
    stale = stale_leads(leads, as_of, stale_days)
    contacts = branches.set_index("branch").to_dict("index")
    followups = []
    for branch, rows in stale.groupby("branch"):
        info = contacts.get(branch, {})
        manager = info.get("manager_name", "")
        message = followup_message(branch, manager, rows, as_of)
        phone = info.get("manager_phone", "")
        followups.append({
            "branch": branch,
            "manager_name": manager or "(not in branches file)",
            "manager_email": info.get("manager_email", ""),
            "pending": len(rows),
            "oldest_days": int(rows["days_since_update"].max()),
            "message": message,
            "whatsapp_link": whatsapp_link(phone, message) if phone else "",
        })
    return sorted(followups, key=lambda f: f["pending"], reverse=True)


# --------------------------------------------------------------------------- #
# Insights and daily summary
# --------------------------------------------------------------------------- #
def rule_based_insights(leads: pd.DataFrame, as_of: date, stale_days: int = 2) -> list[str]:
    """Simple insights that work without any AI key."""
    insights = []
    src = by_source(leads)
    eligible = src[src["leads"] >= 5]
    if not eligible.empty:
        best = eligible["conversion_%"].idxmax()
        worst = eligible["conversion_%"].idxmin()
        insights.append(
            f"Best lead source: {best} converts at {eligible.loc[best, 'conversion_%']}%."
        )
        if worst != best:
            insights.append(
                f"Weakest lead source: {worst} converts at "
                f"{eligible.loc[worst, 'conversion_%']}%. Check lead quality or targeting."
            )
    br = by_branch(leads, as_of, stale_days)
    if br["pending_update"].sum() > 0:
        top = br["pending_update"].idxmax()
        insights.append(
            f"{top} branch has the most leads waiting for an update "
            f"({br.loc[top, 'pending_update']}). Follow up there first."
        )
    br_ok = br[br["leads"] >= 5]
    if not br_ok.empty:
        star = br_ok["conversion_%"].idxmax()
        insights.append(
            f"Top converting branch: {star} ({br_ok.loc[star, 'conversion_%']}%). "
            "Ask what they do differently and share it with other branches."
        )
    return insights


def to_markdown_table(df: pd.DataFrame) -> str:
    """Small markdown table writer (avoids an extra dependency)."""
    df = df.reset_index()
    header = "| " + " | ".join(str(c) for c in df.columns) + " |"
    sep = "| " + " | ".join("---" for _ in df.columns) + " |"
    rows = []
    for row in df.itertuples(index=False):
        cells = [f"{v:,.0f}" if isinstance(v, numbers.Number) and v >= 1000 else str(v) for v in row]
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join([header, sep] + rows)


def markdown_to_html(md: str) -> str:
    """Turn the daily report into a simple HTML email (headings, bullets, tables)."""
    import html
    import re

    def inline(text: str) -> str:
        text = html.escape(text)
        text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
        return re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"<i>\1</i>", text)

    out, in_list, table = [], False, []

    def flush_table():
        if not table:
            return
        rows = [r for r in table if not set(r.replace("|", "").strip()) <= {"-", " "}]
        cell = 'style="border:1px solid #ddd;padding:4px 8px;text-align:left"'
        parts = ['<table style="border-collapse:collapse;font-size:13px">']
        for i, r in enumerate(rows):
            tag = "th" if i == 0 else "td"
            cells = [c.strip() for c in r.strip().strip("|").split("|")]
            parts.append("<tr>" + "".join(f"<{tag} {cell}>{inline(c)}</{tag}>" for c in cells) + "</tr>")
        parts.append("</table>")
        out.append("".join(parts))
        table.clear()

    for line in md.splitlines():
        if line.startswith("|"):
            table.append(line)
            continue
        flush_table()
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{inline(line[2:])}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        if line.startswith("## "):
            out.append(f"<h3>{inline(line[3:])}</h3>")
        elif line.startswith("# "):
            out.append(f"<h2>{inline(line[2:])}</h2>")
        elif line.strip():
            out.append(f"<p>{inline(line)}</p>")
    flush_table()
    if in_list:
        out.append("</ul>")
    return '<div style="font-family:Segoe UI,Arial,sans-serif">' + "\n".join(out) + "</div>"


def daily_summary_text(leads: pd.DataFrame, branches: pd.DataFrame,
                       as_of: date, stale_days: int = 2) -> str:
    """Markdown report for the marketing manager."""
    f = funnel_summary(leads)
    today_new = int((leads["created_date"] == as_of).sum())
    followups = build_followups(leads, branches, as_of, stale_days)

    lines = [
        f"# Daily Lead Report - {as_of:%d %b %Y}",
        "",
        "## Snapshot",
        f"- New leads today: **{today_new}**",
        f"- Total leads: **{f['total_leads']}** (open: {f['open_leads']})",
        f"- Converted: **{f['converted']}** ({f['conversion_rate']}%)",
        f"- Loan value converted: **Rs {f['loan_value_converted']:,.0f}**",
        "",
        "## Lead sources",
        to_markdown_table(by_source(leads)),
        "",
        "## Branches",
        to_markdown_table(by_branch(leads, as_of, stale_days)),
        "",
        f"## Follow-ups needed (no update for {stale_days}+ days)",
    ]
    if followups:
        for fu in followups:
            lines.append(
                f"- **{fu['branch']}** ({fu['manager_name']}): {fu['pending']} leads, "
                f"oldest {fu['oldest_days']} days"
            )
    else:
        lines.append("- All branches are up to date.")
    lines += ["", "## Insights"] + [f"- {i}" for i in rule_based_insights(leads, as_of, stale_days)]
    return "\n".join(lines)
