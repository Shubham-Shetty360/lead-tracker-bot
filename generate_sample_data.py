"""Create realistic DUMMY data for the demo (no real customers or branches).

Run:  python generate_sample_data.py
Dates are generated relative to today, so the demo always looks fresh.
"""

import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

random.seed(42)
DATA = Path(__file__).parent / "data"
DATA.mkdir(exist_ok=True)

BRANCHES = [
    ("Ameerpet", "Ravi Kumar", "Hyderabad"),
    ("Kukatpally", "Sneha Reddy", "Hyderabad"),
    ("Dilsukhnagar", "Arjun Rao", "Hyderabad"),
    ("Secunderabad", "Priya Sharma", "Hyderabad"),
    ("Warangal", "Kiran Goud", "Warangal"),
    ("Vijayawada", "Lakshmi Devi", "Vijayawada"),
]

# (source, share of leads, conversion chance)
SOURCES = [
    ("Meta Ads", 0.35, 0.12),
    ("Google Ads", 0.25, 0.20),
    ("Walk-in", 0.15, 0.40),
    ("Referral", 0.10, 0.35),
    ("Offline Event", 0.10, 0.18),
    ("Website", 0.05, 0.15),
]

FIRST = ["Rahul", "Anjali", "Suresh", "Kavya", "Mahesh", "Divya", "Venkat", "Pooja",
         "Srinivas", "Bhavana", "Naveen", "Swathi", "Ramesh", "Harika", "Prakash",
         "Madhavi", "Ajay", "Keerthi", "Naresh", "Sravani"]
LAST = ["Reddy", "Rao", "Kumar", "Naidu", "Sharma", "Goud", "Varma", "Chowdary", "Patel"]

NOTES = {
    "New": ["", "Interested, asked about interest rate"],
    "Contacted": ["Called, will visit this week", "Asked for documents list"],
    "Visit Scheduled": ["Visit fixed", "Coming with gold for valuation"],
    "Visited": ["Gold valued, thinking about it", "Comparing with other lenders"],
    "Converted": ["Loan disbursed", "Disbursed, happy with rate"],
    "Lost": ["Went to competitor", "Not reachable", "Only enquiry, no need now"],
}

# Branches that are slow to update (to make the follow-up demo interesting)
SLOW_BRANCHES = {"Dilsukhnagar", "Warangal"}


def fake_phone() -> str:
    # 99999 prefix + random digits: clearly not a real customer
    return "99999" + "".join(random.choice("0123456789") for _ in range(5))


def main(days: int = 30, leads_per_day: tuple[int, int] = (6, 14)) -> None:
    today = date.today()
    rows, n = [], 1
    for back in range(days, -1, -1):
        day = today - timedelta(days=back)
        for _ in range(random.randint(*leads_per_day)):
            src, _, conv = random.choices(SOURCES, weights=[s[1] for s in SOURCES])[0]
            branch = random.choice(BRANCHES)[0]
            age = back
            # Older leads have had time to reach a final status
            if age >= 7:
                r = random.random()
                status = ("Converted" if r < conv else
                          "Lost" if r < conv + 0.45 else
                          random.choice(["Contacted", "Visited"]))
            elif age >= 2:
                status = random.choice(["New", "Contacted", "Contacted",
                                        "Visit Scheduled", "Visited", "Converted", "Lost"])
            else:
                status = random.choice(["New", "New", "Contacted"])

            max_gap = 6 if branch in SLOW_BRANCHES else 2
            gap = min(age, random.randint(0, max_gap))
            last_updated = today - timedelta(days=gap) if status not in ("Converted", "Lost") \
                else day + timedelta(days=random.randint(0, max(0, min(age, 6))))
            last_updated = max(day, min(last_updated, today))

            rows.append({
                "lead_id": f"L{n:04d}",
                "created_date": day.isoformat(),
                "customer_name": f"{random.choice(FIRST)} {random.choice(LAST)}",
                "phone": fake_phone(),
                "branch": branch,
                "source": src,
                "loan_amount": random.choice(range(20000, 400001, 5000)),
                "status": status,
                "last_updated": last_updated.isoformat(),
                "notes": random.choice(NOTES[status]),
            })
            n += 1

    pd.DataFrame(rows).to_csv(DATA / "sample_leads.csv", index=False)
    pd.DataFrame([
        {
            "branch": b,
            "manager_name": m,
            "manager_phone": fake_phone(),
            "manager_email": f"{b.lower()}.branch@example.com",
            "city": c,
        }
        for b, m, c in BRANCHES
    ]).to_csv(DATA / "sample_branches.csv", index=False)
    print(f"Created {len(rows)} dummy leads and {len(BRANCHES)} branches in {DATA}/")


if __name__ == "__main__":
    main()
