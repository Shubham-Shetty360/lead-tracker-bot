# 📈 Lead Tracker & Follow-up Bot

A dashboard plus bot that tracks leads from ads and offline campaigns, shows which
branches haven't updated their leads, and writes the WhatsApp follow-up message
for each branch manager, ready to send in one click.

Built by a marketing executive to solve a real daily problem: **chasing branches
for lead updates** in a multi-branch gold loan business.

![Follow-ups](docs/followups.png)

## The problem

Leads come in from Meta Ads, Google Ads, walk-ins, referrals and offline events,
and then go to different branches. Every day someone has to:

- check which leads have no update yet,
- message each branch manager with the list,
- work out which ad source and which branch actually converts.

Doing this by hand in Excel and WhatsApp takes about an hour a day, and leads
get forgotten.

## What this tool does

| Feature | What it does |
| --- | --- |
| 🔔 **Auto follow-ups** | Finds open leads with no update for X days and writes one message per branch, with a **Send on WhatsApp** button (click-to-chat, so nothing is sent without you) |
| 📊 **Source performance** | Leads, conversions, conversion % and loan value for each source (Meta, Google, Walk-in...) |
| 🏢 **Branch performance** | Conversion rate and pending updates for each branch |
| 💡 **Insights** | Best and worst lead source, slowest branch, top branch |
| ✨ **AI action points** (optional) | Claude reads the daily report and suggests 3 to 5 actions |
| 📧 **Outlook email** | Email the daily report to your manager and send each branch its pending list from your own Outlook account |
| 📝 **Daily report** | Markdown report you can download, or get by email on a schedule |

![Performance](docs/performance.png)

## Quick start

```bash
git clone https://github.com/Shubham-Shetty360/lead-tracker-bot.git
cd lead-tracker-bot
pip install -r requirements.txt

python generate_sample_data.py   # creates dummy data (optional, sample is included)
streamlit run app.py             # opens the dashboard in your browser
```

Daily report from the terminal:

```bash
python daily_report.py                                   # print and save the report
python daily_report.py --email-report boss@company.com   # email it via Outlook
python daily_report.py --email-branches                  # email every branch its pending leads
python daily_report.py --leads my_leads.csv --branches my_branches.csv --email-report boss@company.com
```

## Use your own data

Upload two CSV files in the sidebar (export them from Google Sheets or Excel):

**leads.csv**

| lead_id | created_date | customer_name | phone | branch | source | loan_amount | status | last_updated | notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L0001 | 2026-12-01 | Rahul Reddy | 9999912345 | Ameerpet | Meta Ads | 150000 | Contacted | 2026-12-02 | Will visit Friday |

`status` is one of: `New`, `Contacted`, `Visit Scheduled`, `Visited`, `Converted`, `Lost`

**branches.csv**

| branch | manager_name | manager_phone | manager_email | city |
| --- | --- | --- | --- | --- |
| Ameerpet | Ravi Kumar | 9999911111 | ameerpet@example.com | Hyderabad |

## Connect Outlook (one-time, about 5 minutes)

Email goes out from **your own Outlook / Microsoft 365 account** through Microsoft Graph,
using a secure sign-in (OAuth). No password is stored. Microsoft is turning off
password-based SMTP for Outlook, so this is the method that keeps working.

1. Open **portal.azure.com**, go to **Microsoft Entra ID**, then **App registrations**, then **New registration**
   - Name: `Lead Tracker Bot`
   - Supported account types: *Accounts in any organizational directory and personal Microsoft accounts*
   - Redirect URI: leave empty, then click **Register**
2. In the new app, go to **Authentication** and turn on **Allow public client flows** (Yes), then click **Save**
3. Go to **API permissions**, then **Add a permission**, **Microsoft Graph**, **Delegated**, and add `Mail.Send` and `User.Read`
4. Copy the **Application (client) ID** from the Overview page into `.env`:
   ```
   OUTLOOK_CLIENT_ID=your-client-id
   ```
5. Sign in once:
   ```bash
   python outlook_mail.py login                 # open the link, enter the code, sign in
   python outlook_mail.py test you@company.com  # sends a test email
   ```

After that, the dashboard shows **Connected as you@company.com**, and the
**Email via Outlook** and **Send report** buttons work.

> Using a company account? Some companies block new apps until IT approves them.
> If sign-in says *"Need admin approval"*, send steps 1 to 3 to your IT team, or ask
> them for a tenant ID to put in `OUTLOOK_TENANT`.

### Send the report automatically every morning (Windows)

Task Scheduler, then **Create Basic Task**, then Daily at 9:30 AM, then **Start a program**:
- Program: `python`
- Arguments: `daily_report.py --leads leads.csv --branches branches.csv --email-report boss@company.com`
- Start in: your project folder

## Other settings (`.env`)

- `REPORT_TO`, `REPORT_CC`: default recipients for the report
- `OUTLOOK_TENANT`: your company's tenant ID (default `common`)
- `ANTHROPIC_API_KEY`: turns on AI action points

## Tech stack

Python · pandas · Streamlit · Microsoft Graph API (Outlook, OAuth via MSAL) · Claude API (optional) · WhatsApp click-to-chat links

## Project structure

```
app.py                   Streamlit dashboard
tracker.py               Core logic: metrics, pending leads, follow-up messages
daily_report.py          Command-line daily report, Outlook email
outlook_mail.py          Outlook sign-in and send mail (Microsoft Graph)
ai_insights.py           Optional Claude-powered action points
generate_sample_data.py  Dummy data generator
data/                    Sample CSVs (all fake names and numbers)
```

## Ideas for next version

- Read leads straight from Google Sheets
- Send WhatsApp messages automatically with the WhatsApp Business API
- Pull lead cost from the Meta and Google Ads APIs to show cost per conversion

---

All data in this repo is dummy data. No real customer or company information is used.
