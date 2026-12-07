"""Daily report from the command line (can run on a schedule).

Examples:
    python daily_report.py                         # uses the sample data, prints the report
    python daily_report.py --leads my_leads.csv --branches my_branches.csv
    python daily_report.py --email-report you@company.com
    python daily_report.py --email-branches        # emails each branch manager their pending leads

Emails are sent from your Outlook account (run `python outlook_mail.py login` once).
Writes reports/daily_report_YYYY-MM-DD.md and prints it.
"""

import argparse
import os
import sys
from datetime import date
from pathlib import Path

import tracker
from ai_insights import ai_available, ai_summary

ROOT = Path(__file__).parent


def main() -> None:
    p = argparse.ArgumentParser(description="Daily lead report")
    p.add_argument("--leads", default=ROOT / "data" / "sample_leads.csv")
    p.add_argument("--branches", default=ROOT / "data" / "sample_branches.csv")
    p.add_argument("--stale-days", type=int, default=2)
    p.add_argument("--as-of", help="YYYY-MM-DD (default: today)")
    p.add_argument("--email-report", nargs="?", const=os.getenv("REPORT_TO", ""),
                   metavar="TO", help="Email the report via Outlook (default: REPORT_TO)")
    p.add_argument("--cc", default=os.getenv("REPORT_CC", ""), help="CC for the report email")
    p.add_argument("--email-branches", action="store_true",
                   help="Email each branch manager their follow-up via Outlook")
    args = p.parse_args()

    leads = tracker.load_leads(args.leads)
    branches = tracker.load_branches(args.branches)
    if args.as_of:
        as_of = date.fromisoformat(args.as_of)
    elif Path(args.leads).name == "sample_leads.csv":
        as_of = tracker.latest_date(leads)  # keeps the demo meaningful on any day
    else:
        as_of = date.today()

    report = tracker.daily_summary_text(leads, branches, as_of, args.stale_days)
    if ai_available():
        try:
            report += "\n\n## AI action points\n" + ai_summary(report)
        except Exception as e:  # keep the report even if the AI call fails
            report += f"\n\n_(AI summary skipped: {e})_"

    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"daily_report_{as_of.isoformat()}.md"
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"\nSaved to {out}")

    if args.email_report is None and not args.email_branches:
        return

    import outlook_mail

    failed = False
    if args.email_report is not None:
        if not args.email_report:
            sys.exit("No address: use --email-report you@company.com or set REPORT_TO.")
        try:
            outlook_mail.send_mail(
                args.email_report, f"Daily Lead Report - {as_of:%d %b %Y}",
                tracker.markdown_to_html(report), cc=args.cc, html=True,
            )
            print(f"Report emailed to {args.email_report}")
        except Exception as e:
            failed = True
            print(f"Report email failed: {e}", file=sys.stderr)

    if args.email_branches:
        for fu in tracker.build_followups(leads, branches, as_of, args.stale_days):
            if not fu["manager_email"]:
                print(f"Skipped {fu['branch']}: no manager_email in branches file")
                continue
            try:
                outlook_mail.send_mail(
                    fu["manager_email"],
                    f"Lead update needed - {fu['branch']} ({fu['pending']} leads)",
                    fu["message"],
                )
                print(f"Follow-up emailed to {fu['branch']} ({fu['manager_email']})")
            except Exception as e:
                failed = True
                print(f"Follow-up to {fu['branch']} failed: {e}", file=sys.stderr)

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
