"""Lead Tracker & Follow-up Bot - Streamlit dashboard.

Run:  streamlit run app.py
"""

import os
from datetime import date
from pathlib import Path

import streamlit as st

import outlook_mail  # also loads .env
import tracker
from ai_insights import ai_available, ai_summary

ROOT = Path(__file__).parent
SAMPLE_LEADS = ROOT / "data" / "sample_leads.csv"
SAMPLE_BRANCHES = ROOT / "data" / "sample_branches.csv"

st.set_page_config(page_title="Lead Tracker & Follow-up Bot", page_icon="📈", layout="wide")


# --------------------------------------------------------------------------- #
# Sidebar: data and settings
# --------------------------------------------------------------------------- #
st.sidebar.header("Data")
leads_file = st.sidebar.file_uploader("Leads CSV", type="csv")
branches_file = st.sidebar.file_uploader("Branches CSV", type="csv")
using_sample = leads_file is None or branches_file is None
if using_sample:
    st.sidebar.info("Showing dummy sample data. Upload both files to use your own.")

try:
    leads = tracker.load_leads(leads_file if leads_file else SAMPLE_LEADS)
    branches = tracker.load_branches(branches_file if branches_file else SAMPLE_BRANCHES)
except (ValueError, FileNotFoundError) as e:
    st.error(f"Could not read the data: {e}")
    st.stop()

st.sidebar.header("Settings")
default_as_of = tracker.latest_date(leads) if using_sample else date.today()
as_of = st.sidebar.date_input("Report date", value=default_as_of)
stale_days = st.sidebar.slider("Ask branch for update after (days)", 1, 7, 2)

st.sidebar.header("Outlook")


@st.cache_data(ttl=300, show_spinner=False)
def outlook_account() -> str:
    try:
        return outlook_mail.signed_in_as()
    except Exception:
        return ""


outlook_user = outlook_account()
if outlook_user:
    st.sidebar.success(f"Connected as {outlook_user}")
else:
    st.sidebar.warning(
        "Outlook not connected. Run `python outlook_mail.py login` once, "
        "then refresh. See README > Connect Outlook."
    )

all_branches = sorted(leads["branch"].unique())
all_sources = sorted(leads["source"].unique())
pick_branches = st.sidebar.multiselect("Branches", all_branches, default=all_branches)
pick_sources = st.sidebar.multiselect("Lead sources", all_sources, default=all_sources)
view = leads[leads["branch"].isin(pick_branches) & leads["source"].isin(pick_sources)]

if view.empty:
    st.warning("No leads match these filters.")
    st.stop()


# --------------------------------------------------------------------------- #
# Header and KPIs
# --------------------------------------------------------------------------- #
st.title("📈 Lead Tracker & Follow-up Bot")
st.caption(
    "Tracks leads from ads and offline campaigns, spots branches that have not "
    "updated their leads, and writes the follow-up messages for you."
)

f = tracker.funnel_summary(view)
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total leads", f["total_leads"])
c2.metric("New today", int((view["created_date"] == as_of).sum()))
c3.metric("Open leads", f["open_leads"])
c4.metric("Conversion rate", f"{f['conversion_rate']}%")
c5.metric("Loan value converted", f"₹{f['loan_value_converted'] / 1e5:,.1f} L")

tab_follow, tab_perf, tab_leads, tab_report = st.tabs(
    ["🔔 Follow-ups", "📊 Performance", "📋 All leads", "📝 Daily report"]
)


# --------------------------------------------------------------------------- #
# Follow-ups
# --------------------------------------------------------------------------- #
with tab_follow:
    followups = tracker.build_followups(view, branches, as_of, stale_days)
    if not followups:
        st.success(f"All branches have updated their leads in the last {stale_days} days. 🎉")
    else:
        total_pending = sum(fu["pending"] for fu in followups)
        st.subheader(f"{len(followups)} branches need a reminder ({total_pending} leads)")
        st.caption(
            "Click **Send on WhatsApp** to open the chat with the message ready. "
            "Nothing is sent until you press send."
        )
        for fu in followups:
            with st.expander(
                f"{fu['branch']} · {fu['manager_name']} · {fu['pending']} pending "
                f"(oldest {fu['oldest_days']} days)",
                expanded=fu is followups[0],
            ):
                st.text_area("Message", fu["message"], height=220,
                             key=f"msg_{fu['branch']}")
                b1, b2 = st.columns(2)
                if fu["whatsapp_link"]:
                    b1.link_button("Send on WhatsApp", fu["whatsapp_link"])
                if fu["manager_email"]:
                    edited = st.session_state.get(f"msg_{fu['branch']}", fu["message"])
                    if b2.button(f"Email via Outlook to {fu['manager_email']}",
                                 key=f"mail_{fu['branch']}", disabled=not outlook_user):
                        try:
                            outlook_mail.send_mail(
                                fu["manager_email"],
                                f"Lead update needed - {fu['branch']} ({fu['pending']} leads)",
                                edited,
                            )
                            st.success(f"Email sent to {fu['manager_email']}")
                        except Exception as e:
                            st.error(f"Could not send: {e}")

        st.divider()
        st.subheader("Leads waiting for an update")
        stale = tracker.stale_leads(view, as_of, stale_days)
        st.dataframe(
            stale[["lead_id", "customer_name", "branch", "source", "status",
                   "last_updated", "days_since_update", "notes"]],
            hide_index=True, width="stretch",
        )


# --------------------------------------------------------------------------- #
# Performance
# --------------------------------------------------------------------------- #
with tab_perf:
    left, right = st.columns(2)
    with left:
        st.subheader("Lead sources")
        src = tracker.by_source(view)
        st.bar_chart(src[["leads", "converted"]], stack=False)
        st.dataframe(src, width="stretch")
    with right:
        st.subheader("Branches")
        br = tracker.by_branch(view, as_of, stale_days)
        st.bar_chart(br[["conversion_%"]])
        st.dataframe(br, width="stretch")

    st.subheader("Lead funnel")
    st.bar_chart(f["status_counts"])

    st.subheader("Leads per day")
    daily = view.groupby("created_date").size().rename("leads")
    st.line_chart(daily)

    st.subheader("Insights")
    for line in tracker.rule_based_insights(view, as_of, stale_days):
        st.markdown(f"- {line}")


# --------------------------------------------------------------------------- #
# All leads
# --------------------------------------------------------------------------- #
with tab_leads:
    status_pick = st.multiselect("Status", tracker.ALL_STATUSES, default=tracker.ALL_STATUSES)
    st.dataframe(
        view[view["status"].isin(status_pick)].sort_values("created_date", ascending=False),
        hide_index=True, width="stretch",
    )
    st.download_button(
        "Download as CSV",
        view.to_csv(index=False).encode(),
        file_name=f"leads_{as_of.isoformat()}.csv",
        mime="text/csv",
    )


# --------------------------------------------------------------------------- #
# Daily report
# --------------------------------------------------------------------------- #
with tab_report:
    report = tracker.daily_summary_text(view, branches, as_of, stale_days)
    if ai_available():
        if st.button("✨ Add AI action points"):
            with st.spinner("Asking Claude..."):
                try:
                    st.session_state["ai_points"] = ai_summary(report)
                except Exception as e:
                    st.error(f"AI summary failed: {e}")
        if st.session_state.get("ai_points"):
            report += "\n\n## AI action points\n" + st.session_state["ai_points"]
    else:
        st.caption("Tip: set ANTHROPIC_API_KEY to get AI-written action points.")
    st.markdown(report)
    st.download_button(
        "Download report (.md)",
        report.encode(),
        file_name=f"daily_report_{as_of.isoformat()}.md",
    )

    st.divider()
    st.subheader("Email this report via Outlook")
    m1, m2 = st.columns(2)
    to = m1.text_input("To", value=os.getenv("REPORT_TO", ""), placeholder="manager@company.com")
    cc = m2.text_input("CC (optional)", value=os.getenv("REPORT_CC", ""))
    if st.button("Send report", disabled=not (outlook_user and to)):
        try:
            outlook_mail.send_mail(
                to, f"Daily Lead Report - {as_of:%d %b %Y}",
                tracker.markdown_to_html(report), cc=cc, html=True,
            )
            st.success(f"Report sent to {to}")
        except Exception as e:
            st.error(f"Could not send: {e}")
