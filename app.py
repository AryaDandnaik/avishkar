from flask import Flask, render_template, request, jsonify, redirect, url_for
import razorpay
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import json
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

# ─── Razorpay Configuration ───────────────────────────────────────────────────
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "YOUR_RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "YOUR_RAZORPAY_KEY_SECRET")

razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

# ─── Google Sheets Configuration ──────────────────────────────────────────────
SHEET_NAME = "Avishkar 2k26"
CREDENTIALS_FILE = "credentials.json"

def get_sheet():
    """Connect to Google Sheets and return the worksheet."""
    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive"
    ]
    try:
        creds = ServiceAccountCredentials.from_json_keyfile_name(CREDENTIALS_FILE, scope)
        client = gspread.authorize(creds)
        sheet = client.open(SHEET_NAME).sheet1
        return sheet
    except Exception as e:
        print(f"Google Sheets connection error: {e}")
        return None

# ─── Topics Data ──────────────────────────────────────────────────────────────
TOPICS = [
    {"id": 1, "title": "AI Healthcare", "category": "Software"},
    {"id": 2, "title": "Smart Cities", "category": "Software"},
    {"id": 3, "title": "Water Management", "category": "General"},
    {"id": 4, "title": "Cybersecurity", "category": "Software"},
    {"id": 5, "title": "Renewable Energy Solutions", "category": "General"},
    {"id": 6, "title": "EdTech Innovation", "category": "Software"},
    {"id": 7, "title": "Waste Management System", "category": "General"},
    {"id": 8, "title": "FinTech & Digital Payments", "category": "Software"},
    {"id": 9, "title": "Disaster Management", "category": "General"},
    {"id": 10, "title": "Blockchain for Governance", "category": "Software"},
]

MAX_TEAMS_PER_TOPIC = 10
REGISTRATION_FEE = 500  # in INR

def get_registered_count(topic_title):
    """Get the count of registered teams for a specific topic from Google Sheets."""
    sheet = get_sheet()
    if sheet is None:
        return 0
    try:
        all_records = sheet.get_all_records()
        count = sum(1 for record in all_records if record.get("Topic") == topic_title)
        return count
    except Exception as e:
        print(f"Error getting count: {e}")
        return 0

def get_topics_with_slots():
    """Return topics list with remaining slot counts."""
    topics_data = []
    for topic in TOPICS:
        registered = get_registered_count(topic["title"])
        remaining = MAX_TEAMS_PER_TOPIC - registered
        topics_data.append({
            "id": topic["id"],
            "title": topic["title"],
            "category": topic["category"],
            "registered": registered,
            "remaining": max(0, remaining),
            "is_full": remaining <= 0
        })
    return topics_data


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    """Homepage with topic listing table."""
    topics = get_topics_with_slots()
    total_topics = len(topics)
    return render_template(
        "index.html",
        topics=topics,
        total_topics=total_topics,
        registration_fee=REGISTRATION_FEE,
        max_teams=MAX_TEAMS_PER_TOPIC
    )


@app.route("/register/<topic>")
def register(topic):
    """Registration form page for a specific topic."""
    # Check if the topic exists
    topic_exists = any(t["title"] == topic for t in TOPICS)
    if not topic_exists:
        return redirect(url_for("index"))

    # Check if topic is full
    registered = get_registered_count(topic)
    if registered >= MAX_TEAMS_PER_TOPIC:
        return redirect(url_for("index"))

    remaining = MAX_TEAMS_PER_TOPIC - registered
    return render_template(
        "register.html",
        topic=topic,
        remaining=remaining,
        fee=REGISTRATION_FEE,
        razorpay_key=RAZORPAY_KEY_ID
    )


@app.route("/create_order", methods=["POST"])
def create_order():
    """Create a Razorpay order."""
    try:
        amount = REGISTRATION_FEE * 100  # Convert to paise
        order_data = {
            "amount": amount,
            "currency": "INR",
            "payment_capture": 1,
            "notes": {
                "purpose": "Avishkar 2k26 Hackathon Registration"
            }
        }
        order = razorpay_client.order.create(data=order_data)
        return jsonify({
            "success": True,
            "order_id": order["id"],
            "amount": amount,
            "currency": "INR",
            "key": RAZORPAY_KEY_ID
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/payment_success", methods=["POST"])
def payment_success():
    """Handle successful payment and save registration data."""
    try:
        data = request.get_json()

        # Verify payment signature
        params_dict = {
            "razorpay_order_id": data.get("razorpay_order_id"),
            "razorpay_payment_id": data.get("razorpay_payment_id"),
            "razorpay_signature": data.get("razorpay_signature")
        }

        try:
            razorpay_client.utility.verify_payment_signature(params_dict)
        except Exception as e:
            return jsonify({"success": False, "error": "Payment verification failed"}), 400

        # Extract form data
        topic = data.get("topic", "")
        team_name = data.get("team_name", "")
        college = data.get("college", "")
        leader = data.get("leader", "")
        email = data.get("email", "")
        phone = data.get("phone", "")
        member2 = data.get("member2", "")
        member3 = data.get("member3", "")
        member4 = data.get("member4", "")
        payment_id = data.get("razorpay_payment_id", "")

        # Check if topic is full before saving
        registered = get_registered_count(topic)
        if registered >= MAX_TEAMS_PER_TOPIC:
            return jsonify({
                "success": False,
                "error": "This topic is already full. Registration cannot be completed."
            }), 400

        # Save to Google Sheets
        sheet = get_sheet()
        if sheet is not None:
            members = ", ".join(filter(None, [member2, member3, member4]))
            row = [topic, team_name, college, leader, email, phone, members, payment_id]
            sheet.append_row(row)

        return jsonify({"success": True, "message": "Registration successful!"})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/success")
def success():
    """Registration success page."""
    return render_template("success.html")


# ─── API endpoint for dynamic slot data ──────────────────────────────────────
@app.route("/api/topics")
def api_topics():
    """Return topics data as JSON for dynamic updates."""
    topics = get_topics_with_slots()
    return jsonify(topics)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
