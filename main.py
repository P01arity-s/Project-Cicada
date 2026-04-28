from __future__ import annotations
#these are the libs i used, all are bult-in except FLASK which can be installed with pip install flask
import csv
import secrets
import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Dict, List
from urllib.parse import urlencode

from flask import Flask, Response, request


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
TEMPLATES_DIR = BASE_DIR / "templates"
EXPORTS_DIR = BASE_DIR / "exports"

USERS_FILE = DATA_DIR / "users.csv"
CAMPAIGNS_FILE = DATA_DIR / "campaigns.csv"
EVENTS_FILE = DATA_DIR / "events.csv"

MAILHOG_HOST = "localhost"
MAILHOG_PORT = 1025
APP_HOST = "127.0.0.1"
APP_PORT = 5000
SENDER_EMAIL = "awareness@safe-sim.local"

TEMPLATE_MAP = {
    "password_reset_alert": "password_reset_alert",
    "shared_document": "shared_document.txt",
    "account_verification": "account_verification.txt",
    "delivery_failed": "delivery_failed.txt",
    "internal_policy": "internal_polcity.txt",
}

app = Flask(__name__)


def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    if not path.exists() or path.stat().st_size == 0:
        return []

    with path.open("r", newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def append_csv_row(path: Path, fieldnames: List[str], row: Dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = path.exists() and path.stat().st_size > 0

    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def get_user(user_id: str) -> Dict[str, str] | None:
    for user in read_csv_rows(USERS_FILE):
        if user["user_id"] == user_id:
            return user
    return None


def get_campaign(campaign_id: str) -> Dict[str, str] | None:
    for campaign in read_csv_rows(CAMPAIGNS_FILE):
        if campaign["campaign_id"] == campaign_id:
            return campaign
    return None


def log_event(user_id: str, campaign_id: str, event_type: str, details: str = "") -> None:
    append_csv_row(
        EVENTS_FILE,
        ["event_id", "user_id", "campaign_id", "event_type", "timestamp", "details"],
        {
            "event_id": secrets.token_hex(8),
            "user_id": user_id,
            "campaign_id": campaign_id,
            "event_type": event_type,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "details": details,
        },
    )


def tracking_link(user_id: str, campaign_id: str, action: str = "click") -> str:
    params = urlencode(
        {
            "user_id": user_id,
            "campaign_id": campaign_id,
            "action": action,
            "token": secrets.token_urlsafe(12),
        }
    )
    return f"http://{APP_HOST}:{APP_PORT}/track?{params}"


def report_link(user_id: str, campaign_id: str) -> str:
    params = urlencode(
        {
            "user_id": user_id,
            "campaign_id": campaign_id,
            "token": secrets.token_urlsafe(12),
        }
    )
    return f"http://{APP_HOST}:{APP_PORT}/report?{params}"


def load_template(template_key: str) -> str:
    filename = TEMPLATE_MAP[template_key]
    return (TEMPLATES_DIR / filename).read_text(encoding="utf-8")


def render_template(
    template_text: str, user_name: str, phishing_link: str, report_url: str
) -> tuple[str, str, str]:
    lines = template_text.splitlines()
    subject_line = lines[0]
    subject = subject_line.replace("Subject:", "", 1).strip()
    body = "\n".join(lines[1:]).strip()

    body = body.replace("{name}", user_name)
    body = body.replace("{tracking_link}", phishing_link)
    text_body = body + f"\n\nThink this looks suspicious? Report it here:\n{report_url}\n"

    html_body = "".join(f"<p>{line}</p>" for line in body.split("\n\n"))
    html_body += f"""
    <div style="margin: 24px 0;">
      <a href="{phishing_link}" style="display: inline-block; background: #2563eb; color: #ffffff; padding: 12px 18px; border-radius: 6px; text-decoration: none; font-weight: bold;">
        Review Message
      </a>
    </div>
    <p style="margin-top: 24px;">Think this looks suspicious?</p>
    <p>
      <a href="{report_url}" style="display: inline-block; background: #ffffff; color: #b91c1c; padding: 10px 16px; border: 1px solid #b91c1c; border-radius: 6px; text-decoration: none; font-weight: bold;">
        Report This Email
      </a>
    </p>
    <p style="color: #6b7280; font-size: 14px;">If the buttons do not work, copy and paste the links manually.</p>
    <p style="color: #6b7280; font-size: 13px;">Main link: {phishing_link}</p>
    <p style="color: #6b7280; font-size: 13px;">Report link: {report_url}</p>
    """
    return subject, text_body, html_body


def send_email(recipient: str, subject: str, text_body: str, html_body: str) -> None:
    message = EmailMessage()
    message["From"] = SENDER_EMAIL
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(text_body)
    message.add_alternative(
        f"""
        <html>
          <body style="font-family: Arial, sans-serif; max-width: 640px; margin: 24px auto; line-height: 1.6; color: #1f2937;">
            {html_body}
          </body>
        </html>
        """,
        subtype="html",
    )

    with smtplib.SMTP(MAILHOG_HOST, MAILHOG_PORT) as smtp:
        smtp.send_message(message)


def send_campaign(campaign_id: str) -> None:
    campaign = get_campaign(campaign_id)
    if not campaign:
        raise ValueError(f"Campaign '{campaign_id}' was not found in campaigns.csv")

    template_text = load_template(campaign["template_id"])
    users = [user for user in read_csv_rows(USERS_FILE) if user["cohort"] == campaign["cohort"]]

    if not users:
        raise ValueError(f"No users found for cohort '{campaign['cohort']}'")

    for user in users:
        phishing_link = tracking_link(user["user_id"], campaign_id)
        report_url = report_link(user["user_id"], campaign_id)
        subject, text_body, html_body = render_template(
            template_text, user["name"], phishing_link, report_url
        )
        send_email(user["email"], subject, text_body, html_body)
        log_event(user["user_id"], campaign_id, "sent", f"Sent to {user['email']}")

    print(f"Campaign {campaign_id} sent to {len(users)} users.")


def event_time(user_id: str, campaign_id: str, event_type: str) -> datetime | None:
    for event in read_csv_rows(EVENTS_FILE):
        if event["user_id"] == user_id and event["campaign_id"] == campaign_id and event["event_type"] == event_type:
            return datetime.fromisoformat(event["timestamp"])
    return None


def safe_rate(numerator: int, denominator: int) -> str:
    if denominator == 0:
        return "0.00%"
    return f"{(numerator / denominator) * 100:.2f}%"


def average_report_time(report_values: List[float]) -> str:
    if not report_values:
        return ""
    average_seconds = sum(report_values) / len(report_values)
    return f"{average_seconds:.2f}"


def export_reports() -> None:
    users = read_csv_rows(USERS_FILE)
    campaigns = read_csv_rows(CAMPAIGNS_FILE)
    events = read_csv_rows(EVENTS_FILE)

    user_map = {user["user_id"]: user for user in users}
    campaign_map = {campaign["campaign_id"]: campaign for campaign in campaigns}

    campaign_metrics: Dict[str, Dict[str, object]] = {}
    cohort_metrics: Dict[str, Dict[str, object]] = {}
    user_metrics: Dict[str, Dict[str, object]] = {}
    for campaign in campaigns:
        matching_users = [user for user in users if user["cohort"] == campaign["cohort"]]
        campaign_metrics[campaign["campaign_id"]] = {
            "campaign_id": campaign["campaign_id"],
            "template_id": campaign["template_id"],
            "cohort": campaign["cohort"],
            "emails_targeted": len(matching_users),
            "sent": 0,
            "opened": 0,
            "clicked": 0,
            "reported": 0,
            "report_times": [],
        }

    for user in users:
        user_metrics[user["user_id"]] = {
            "user_id": user["user_id"],
            "name": user["name"],
            "email": user["email"],
            "cohort": user["cohort"],
            "campaigns_received": 0,
            "sent": 0,
            "opened": 0,
            "clicked": 0,
            "reported": 0,
            "last_event_time": "",
        }

    for event in events:
        campaign = campaign_metrics.get(event["campaign_id"])
        user = user_metrics.get(event["user_id"])

        if campaign and event["event_type"] in {"sent", "opened", "clicked", "reported"}:
            campaign[event["event_type"]] = int(campaign[event["event_type"]]) + 1
        if user and event["event_type"] in {"sent", "opened", "clicked", "reported"}:
            user[event["event_type"]] = int(user[event["event_type"]]) + 1
            user["last_event_time"] = event["timestamp"]
            if event["event_type"] == "sent":
                user["campaigns_received"] = int(user["campaigns_received"]) + 1

        if campaign and event["event_type"] == "reported" and event["details"].startswith("time_to_report="):
            raw_value = event["details"].split("=", 1)[1]
            try:
                hours, minutes, seconds = raw_value.split(":")
                total_seconds = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
                campaign["report_times"].append(total_seconds)
            except ValueError:
                pass
# cohorts are basically groups of users, like "Engineering" or "Sales". This loop aggregates the campaign metrics up to the cohort level so we can see how different groups performed overall.
    for campaign_id, metrics in campaign_metrics.items():
        cohort = str(metrics["cohort"])
        if cohort not in cohort_metrics:
            cohort_metrics[cohort] = {
                "cohort": cohort,
                "campaigns": 0,
                "emails_targeted": 0,
                "sent": 0,
                "opened": 0,
                "clicked": 0,
                "reported": 0,
                "report_times": [],
            }

        cohort_metrics[cohort]["campaigns"] = int(cohort_metrics[cohort]["campaigns"]) + 1
        cohort_metrics[cohort]["emails_targeted"] = int(cohort_metrics[cohort]["emails_targeted"]) + int(metrics["emails_targeted"])
        cohort_metrics[cohort]["sent"] = int(cohort_metrics[cohort]["sent"]) + int(metrics["sent"])
        cohort_metrics[cohort]["opened"] = int(cohort_metrics[cohort]["opened"]) + int(metrics["opened"])
        cohort_metrics[cohort]["clicked"] = int(cohort_metrics[cohort]["clicked"]) + int(metrics["clicked"])
        cohort_metrics[cohort]["reported"] = int(cohort_metrics[cohort]["reported"]) + int(metrics["reported"])
        cohort_metrics[cohort]["report_times"].extend(metrics["report_times"])

    campaign_rows = []
    for metrics in campaign_metrics.values():
        sent = int(metrics["sent"])
        clicked = int(metrics["clicked"])
        reported = int(metrics["reported"])
        opened = int(metrics["opened"])
        campaign_rows.append(
            {
                "campaign_id": str(metrics["campaign_id"]),
                "template_id": str(metrics["template_id"]),
                "cohort": str(metrics["cohort"]),
                "emails_targeted": str(metrics["emails_targeted"]),
                "sent": str(sent),
                "opened": str(opened),
                "clicked": str(clicked),
                "reported": str(reported),
                "open_rate": safe_rate(opened, sent),
                "click_rate": safe_rate(clicked, sent),
                "report_rate": safe_rate(reported, sent),
                "avg_time_to_report_seconds": average_report_time(metrics["report_times"]),
            }
        )

    cohort_rows = []
    for metrics in cohort_metrics.values():
        sent = int(metrics["sent"])
        clicked = int(metrics["clicked"])
        reported = int(metrics["reported"])
        opened = int(metrics["opened"])
        cohort_rows.append(
            {
                "cohort": str(metrics["cohort"]),
                "campaigns": str(metrics["campaigns"]),
                "emails_targeted": str(metrics["emails_targeted"]),
                "sent": str(sent),
                "opened": str(opened),
                "clicked": str(clicked),
                "reported": str(reported),
                "open_rate": safe_rate(opened, sent),
                "click_rate": safe_rate(clicked, sent),
                "report_rate": safe_rate(reported, sent),
                "avg_time_to_report_seconds": average_report_time(metrics["report_times"]),
            }
        )

    user_rows = []
    for metrics in user_metrics.values():
        user_rows.append(
            {
                "user_id": str(metrics["user_id"]),
                "name": str(metrics["name"]),
                "email": str(metrics["email"]),
                "cohort": str(metrics["cohort"]),
                "campaigns_received": str(metrics["campaigns_received"]),
                "sent": str(metrics["sent"]),
                "opened": str(metrics["opened"]),
                "clicked": str(metrics["clicked"]),
                "reported": str(metrics["reported"]),
                "last_event_time": str(metrics["last_event_time"]),
            }
        )

    for row in user_rows:
        row["clicked_any"] = "yes" if int(row["clicked"]) > 0 else "no"
        row["reported_any"] = "yes" if int(row["reported"]) > 0 else "no"

    write_csv(
        EXPORTS_DIR / "campaign_summary.csv",
        [
            "campaign_id",
            "template_id",
            "cohort",
            "emails_targeted",
            "sent",
            "opened",
            "clicked",
            "reported",
            "open_rate",
            "click_rate",
            "report_rate",
            "avg_time_to_report_seconds",
        ],
        campaign_rows,
    )
    write_csv(
        EXPORTS_DIR / "cohort_summary.csv",
        [
            "cohort",
            "campaigns",
            "emails_targeted",
            "sent",
            "opened",
            "clicked",
            "reported",
            "open_rate",
            "click_rate",
            "report_rate",
            "avg_time_to_report_seconds",
        ],
        cohort_rows,
    )
    write_csv(
        EXPORTS_DIR / "user_activity.csv",
        [
            "user_id",
            "name",
            "email",
            "cohort",
            "campaigns_received",
            "sent",
            "opened",
            "clicked",
            "reported",
            "clicked_any",
            "reported_any",
            "last_event_time",
        ],
        user_rows,
    )

    print("Exports created in the exports folder.")


def write_csv(path: Path, fieldnames: List[str], rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def dashboard_table(title: str, rows: List[Dict[str, str]]) -> str:
    if not rows:
        return f"""
        <section style="margin-top: 32px;">
          <h2>{title}</h2>
          <p style="color: #6b7280;">No data available yet. Run an export first.</p>
        </section>
        """

    headers = list(rows[0].keys())
    head_html = "".join(
        f'<th style="text-align: left; padding: 12px; border-bottom: 1px solid #d1d5db; background: #f9fafb;">{header}</th>'
        for header in headers
    )
    body_html = ""
    for row in rows:
        cells = "".join(
            f'<td style="padding: 12px; border-bottom: 1px solid #e5e7eb;">{row[header]}</td>'
            for header in headers
        )
        body_html += f"<tr>{cells}</tr>"

    return f"""
    <section style="margin-top: 32px;">
      <h2 style="margin-bottom: 12px;">{title}</h2>
      <div style="overflow-x: auto; border: 1px solid #e5e7eb; border-radius: 10px;">
        <table style="width: 100%; border-collapse: collapse; font-size: 14px;">
          <thead>
            <tr>{head_html}</tr>
          </thead>
          <tbody>
            {body_html}
          </tbody>
        </table>
      </div>
    </section>
    """


@app.get("/")
def home() -> str:
    return """
    <!DOCTYPE html>
    <html lang="en">
      <head>
        <meta charset="UTF-8">
        <title>Phishing Awareness Simulation Tool!</title>
      </head>
      <body style="font-family: Arial, sans-serif; max-width: 760px; margin: 40px auto; line-height: 1.6; color: #1f2937;">
        <h1>Phishing Awareness Simulation Tool by Rafay</h1>
        <p>This demo uses MailHog for safe local email testing. Run the MailHog executable from a terminal or background process, then start the tool.</p>
        <ul style="padding-left: 20px;">
          <li>Run <code>python main.py</code> to start the app.</li>
          <li>Use <code>python main.py send CAMP001</code> to send a sample campaign.</li>
          <li>Use <code>python main.py export</code> to write export CSV reports.</li>
        </ul>
        <p>Mail is delivered locally through <a href="https://github.com/mailhog/mailhog" style="color: #2563eb;">MailHog</a> for safe testing.</p>
        <p><a href="/dashboard" style="display: inline-block; background: #2563eb; color: #ffffff; padding: 12px 18px; border-radius: 6px; text-decoration: none; font-weight: bold;">Open Dashboard</a></p>
      </body>
    </html>
    """


@app.get("/dashboard")
def dashboard() -> str:
    campaign_rows = read_csv_rows(EXPORTS_DIR / "campaign_summary.csv")
    cohort_rows = read_csv_rows(EXPORTS_DIR / "cohort_summary.csv")
    user_rows = read_csv_rows(EXPORTS_DIR / "user_activity.csv")

    total_campaigns = len(campaign_rows)
    total_sent = sum(int(row["sent"]) for row in campaign_rows) if campaign_rows else 0
    total_clicked = sum(int(row["clicked"]) for row in campaign_rows) if campaign_rows else 0
    total_reported = sum(int(row["reported"]) for row in campaign_rows) if campaign_rows else 0

    summary_cards = f"""
    <section style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-top: 24px;">
      <div style="background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 10px; padding: 16px;">
        <div style="color: #6b7280; font-size: 13px;">Campaigns in export</div>
        <div style="font-size: 28px; font-weight: bold;">{total_campaigns}</div>
      </div>
      <div style="background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 10px; padding: 16px;">
        <div style="color: #6b7280; font-size: 13px;">Emails sent</div>
        <div style="font-size: 28px; font-weight: bold;">{total_sent}</div>
      </div>
      <div style="background: #fef2f2; border: 1px solid #fecaca; border-radius: 10px; padding: 16px;">
        <div style="color: #6b7280; font-size: 13px;">Clicks</div>
        <div style="font-size: 28px; font-weight: bold;">{total_clicked}</div>
      </div>
      <div style="background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 10px; padding: 16px;">
        <div style="color: #6b7280; font-size: 13px;">Reports</div>
        <div style="font-size: 28px; font-weight: bold;">{total_reported}</div>
      </div>
    </section>
    """

    return f"""
    <html>
      <body style="font-family: Arial, sans-serif; max-width: 1200px; margin: 32px auto; line-height: 1.6; color: #1f2937; padding: 0 16px;">
        <h1>CSV Export Dashboard</h1>
        <p>This dashboard reads the exported CSV files and turns them into a quick web view for demos and review. <br> Thanks for coming all the way inside the program to learn about what I did!</p>
        <p><a href="/" style="color: #2563eb; text-decoration: none;">Back to home</a></p>
        {summary_cards}
        {dashboard_table("Campaign Summary", campaign_rows)}
        {dashboard_table("Cohort Summary", cohort_rows)}
        {dashboard_table("User Activity", user_rows)}
      </body>
    </html>
    """


@app.get("/track")
def track() -> str:
    user_id = request.args.get("user_id", "")
    campaign_id = request.args.get("campaign_id", "")
    action = request.args.get("action", "click")

    if not user_id or not campaign_id:
        return "Missing tracking details.", 400

    if action == "open":
        log_event(user_id, campaign_id, "opened")
        return Response(status=204)

    log_event(user_id, campaign_id, "clicked")
    user = get_user(user_id)
    user_name = user["name"] if user else "Learner"
    return f"""
    <html>
      <body style="font-family: Arial, sans-serif; max-width: 760px; margin: 40px auto; line-height: 1.6; color: #1f2937;">
        <h1 style="color: #b91c1c;">Phishing Awareness Training</h1>
        <p>Hello {user_name}, this email was part of a safe awareness simulation.</p>
        <p>You clicked a link that was designed to test whether the message looked suspicious. The goal is learning, not punishment.</p>

        <div style="background: #fef2f2; border: 1px solid #fecaca; padding: 16px; border-radius: 8px; margin: 20px 0;">
          <h2 style="margin-top: 0;">Why this email was suspicious</h2>
          <ul>
            <li>It created urgency to push a fast decision.</li>
            <li>It asked you to trust a link before verifying it.</li>
            <li>It looked important enough to lower your guard.</li>
            <li>A safer action would have been to report it first.</li>
          </ul>
        </div>

        <h2>Mini Lesson</h2>
        <p>Phishing emails often succeed because they pressure people into acting quickly. A message can look normal on the surface while still using common social engineering tricks.</p>
        <ul>
          <li>Check the sender and whether the request makes sense.</li>
          <li>Pause when a message feels urgent or unexpected.</li>
          <li>Hover over links before clicking to inspect where they lead.</li>
          <li>Report suspicious messages instead of interacting with them.</li>
        </ul>

        <h2>Quick Quiz</h2>
        <ol>
          <li><strong>What should you inspect before clicking a link?</strong><br>The sender and the destination URL.</li>
          <li><strong>What is a common phishing trick?</strong><br>Using urgency to pressure quick action.</li>
          <li><strong>What should you do if an email feels suspicious?</strong><br>Report it through the proper channel.</li>
        </ol>

        <div style="background: #eff6ff; border: 1px solid #bfdbfe; padding: 16px; border-radius: 8px; margin-top: 24px;">
          <h2 style="margin-top: 0;">Good security habit</h2>
          <p>If something feels off, slow down, verify, and report. That is the safest response.</p>
        </div>
      </body>
    </html>
    """


@app.get("/report")
def report() -> str:
    user_id = request.args.get("user_id", "")
    campaign_id = request.args.get("campaign_id", "")

    if not user_id or not campaign_id:
        return "Missing report details.", 400

    sent_at = event_time(user_id, campaign_id, "sent")
    reported_at = datetime.now()
    time_to_report = ""
    if sent_at:
        time_to_report = str(reported_at - sent_at)

    log_event(user_id, campaign_id, "reported", f"time_to_report={time_to_report}")
    return """
    <h1>Report Received</h1>
    <p>Great job. Your suspicious email report has been logged.</p>
    <p>You responded like a security-aware user should.</p>
    """


if __name__ == "__main__":
    import sys

    if len(sys.argv) >= 3 and sys.argv[1] == "send":
        send_campaign(sys.argv[2])
    elif len(sys.argv) >= 2 and sys.argv[1] == "export":
        export_reports()
    else:
        app.run(host=APP_HOST, port=APP_PORT, debug=True)