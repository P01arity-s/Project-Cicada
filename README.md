# Phishing Awareness Simulation Tool (Python)

A beginner-friendly **defensive cybersecurity** project that simulates phishing awareness campaigns in a **safe local environment**. It sends simulated phishing emails, tracks user behavior (clicks/reports + time-to-report), shows an educational training page after a click, and generates CSV-based metrics with a simple web dashboard.

> This project is for awareness training and education only. It is designed to run locally using MailHog and test users.

## What this tool does

- Sends **simulated phishing emails** using 5 safe templates (no real brands)
- Targets users by **cohort** (example: `students`, `new_hires`)
- Generates **unique tracking links per user & campaign**
- Tracks events in CSV:
  - `sent`
  - `clicked`
  - `reported`
  - `time_to_report`
- Shows a **post-click training page** (micro-lesson + quiz content)
- Exports metrics to CSV and provides a **browser dashboard**

## Tech stack

- Python
- Flask (local web app + dashboard)
- MailHog (local SMTP inbox for safe email testing)
- CSV files for storage and reporting

## Project structure (high level)

- `main.py` — app logic (sending, tracking, training page, exporting, dashboard)
- `templates/` — email templates (with placeholders like `{name}` and `{tracking_link}`)
- `data/`
  - `users.csv` — recipients + cohort
  - `campaigns.csv` — campaign definition (template + cohort)
  - `events.csv` — tracked events (generated during runs)
- `exports/` — generated metric reports (created by `python main.py export`)

## Setup (Windows)

### 1) Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 2) Start MailHog

MailHog provides:
- SMTP server at `localhost:1025` (your app sends emails here)
- Web inbox at `http://localhost:8025` (you view emails here)

### 3) Run the web app

```bash
python main.py
```

Open:
- Home: `http://127.0.0.1:5000/`
- Dashboard: `http://127.0.0.1:5000/dashboard`

## How to run a campaign (demo)

In a second terminal (same project folder), send a campaign:

```bash
python main.py send CAMP001
```

Then open MailHog (`http://localhost:8025`) and click the links inside the email:
- **Review Message** → logs a `clicked` event and shows the training page
- **Report This Email** → logs a `reported` event and records time-to-report

## Export metrics (CSV reports)

After sending/testing, generate exports:

```bash
python main.py export
```

This creates:
- `exports/campaign_summary.csv` — metrics per campaign
- `exports/cohort_summary.csv` — metrics grouped by cohort
- `exports/user_activity.csv` — per-user totals across campaigns

### What metrics mean (quick)

- **click_rate** = clicks ÷ sent
- **report_rate** = reports ÷ sent
- **avg_time_to_report_seconds** = average time-to-report (in seconds) for reports

## Example campaigns included

Campaigns live in `data/campaigns.csv` and map to the templates in `templates/`:
- `CAMP001` → `password_reset_alert`
- `CAMP002` → `shared_document`
- `CAMP003` → `account_verification`
- `CAMP004` → `delivery_failed`
- `CAMP005` → `internal_policy`

## Safety & ethics

This tool is intentionally limited to **local simulation**:
- Do not send campaigns to real targets or real organizations.
- Do not collect passwords or sensitive information.
- Templates avoid real brand impersonation.

## Recruiter-friendly summary

This project demonstrates:
- Security awareness simulation workflow (campaigns → user behavior → education → reporting)
- Event logging and metrics generation
- Cohort-based analysis (useful for training programs)
- Building a small, testable local system with Python + Flask + MailHog
