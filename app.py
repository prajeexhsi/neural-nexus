from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from pathlib import Path
from datetime import datetime, timedelta
import json
import secrets
import base64
import hmac
import hashlib
import os

# --------------------------------------------------
# APP CONFIG
# --------------------------------------------------

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATA_FILE = DATA_DIR / "store.json"

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
CORS(app)

SECRET = os.environ.get(
    "SESSION_SECRET",
    "change-this-session-secret-before-production"
)

ADMIN_EMAIL = os.environ.get(
    "ADMIN_EMAIL",
    "admin@gmail.com"
)

ADMIN_PASSWORD = os.environ.get(
    "ADMIN_PASSWORD",
    "Neural@123"
)

STAGES = [
    "Quote requested",
    "Planning",
    "In progress",
    "Testing",
    "Completed"
]

# Temporary in-memory sessions
sessions = {}


# --------------------------------------------------
# DATABASE
# --------------------------------------------------

def ensure_store():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if not DATA_FILE.exists():
        admin = {
            "id": "admin",
            "username": ADMIN_EMAIL,
            "name": "Neural Nexus Admin",
            "email": ADMIN_EMAIL,
            "passwordHash": generate_password_hash(ADMIN_PASSWORD),
            "role": "admin",
            "createdAt": datetime.utcnow().isoformat()
        }

        db = {
            "users": [admin],
            "leads": [],
            "payments": []
        }

        write_db(db)


def read_db():
    ensure_store()

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def write_db(db):
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    temp_file = DATA_FILE.with_suffix(".tmp")

    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2)

    temp_file.replace(DATA_FILE)


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def public_user(user):
    return {
        "id": user["id"],
        "name": user.get("name"),
        "email": user.get("email"),
        "role": user.get("role"),
        "createdAt": user.get("createdAt")
    }


def normalize_project(lead):
    stage_index = STAGES.index(lead.get("stage", STAGES[0])) \
        if lead.get("stage", STAGES[0]) in STAGES else 0

    if not isinstance(lead.get("progress"), (int, float)):
        lead["progress"] = round(
            (stage_index / (len(STAGES) - 1)) * 100
        )

    if not isinstance(lead.get("statusHistory"), list):
        lead["statusHistory"] = [{
            "stage": lead.get("stage", STAGES[0]),
            "progress": lead.get("progress", 0),
            "note": lead.get(
                "statusNote",
                "Project request received."
            ),
            "updatedAt": lead.get(
                "stageUpdatedAt",
                lead.get("submittedAt")
            )
        }]

    return lead


def create_token(user):
    token = secrets.token_urlsafe(48)

    sessions[token] = {
        "user_id": user["id"],
        "role": user["role"],
        "expires": datetime.utcnow() + timedelta(days=7)
    }

    return token


def get_current_user():
    auth = request.headers.get("Authorization", "")

    if not auth.lower().startswith("bearer "):
        return None

    token = auth[7:].strip()

    session = sessions.get(token)

    if not session:
        return None

    if session["expires"] < datetime.utcnow():
        sessions.pop(token, None)
        return None

    db = read_db()

    for user in db["users"]:
        if (
            user["id"] == session["user_id"]
            and user["role"] == session["role"]
        ):
            return user

    return None


def require_user():
    user = get_current_user()

    if not user:
        return None, jsonify({
            "error": "Please sign in first."
        }), 401

    return user, None, None


def require_admin():
    user = get_current_user()

    if not user:
        return None, jsonify({
            "error": "Please sign in first."
        }), 401

    if user.get("role") != "admin":
        return None, jsonify({
            "error": "Admin access required."
        }), 403

    return user, None, None


# --------------------------------------------------
# AUTH - REGISTER
# --------------------------------------------------

@app.post("/api/auth/register")
def register():

    body = request.get_json(silent=True) or {}

    name = str(body.get("name", "")).strip()
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))

    if (
        not name
        or "@" not in email
        or "." not in email
        or len(password) < 6
    ):
        return jsonify({
            "error": "Enter a name, valid email, and password of at least 6 characters."
        }), 400

    db = read_db()

    if any(
        account.get("email", "").lower() == email
        for account in db["users"]
    ):
        return jsonify({
            "error": "An account already uses this email."
        }), 409

    account = {
        "id": f"user-{int(datetime.utcnow().timestamp() * 1000)}",
        "name": name,
        "email": email,
        "passwordHash": generate_password_hash(password),
        "role": "user",
        "createdAt": datetime.utcnow().isoformat()
    }

    db["users"].append(account)

    write_db(db)

    return jsonify({
        "user": public_user(account),
        "token": create_token(account)
    }), 201


# --------------------------------------------------
# AUTH - LOGIN
# --------------------------------------------------

@app.post("/api/auth/login")
def login():

    body = request.get_json(silent=True) or {}

    login_value = str(
        body.get("email") or body.get("username") or ""
    ).strip().lower()

    password = str(body.get("password", ""))

    db = read_db()

    account = None

    for item in db["users"]:

        email = str(item.get("email", "")).strip().lower()
        username = str(item.get("username", "")).strip().lower()

        matches_login = (
            email == login_value
            or username == login_value
            or email.split("@")[0] == login_value
        )

        password_hash = item.get("passwordHash", "")

        if matches_login and password_hash:

            try:
                valid = check_password_hash(
                    password_hash,
                    password
                )
            except Exception:
                valid = False

            if valid:
                account = item
                break

    if not account:
        return jsonify({
            "error": "Invalid username/email or password."
        }), 401

    return jsonify({
        "user": public_user(account),
        "token": create_token(account)
    })


# --------------------------------------------------
# SESSION
# --------------------------------------------------

@app.get("/api/session")
def session():

    user, error, status = require_user()

    if error:
        return error, status

    return jsonify({
        "user": public_user(user)
    })


# --------------------------------------------------
# CREATE LEAD / PROJECT ENQUIRY
# --------------------------------------------------

@app.post("/api/leads")
def create_lead():

    body = request.get_json(silent=True) or {}

    user = get_current_user()

    name = str(body.get("name", "")).strip()
    email = str(body.get("email", "")).strip().lower()
    message = str(body.get("message", "")).strip()
    attachment = body.get("attachment")

    if (
        not name
        or "@" not in email
        or "." not in email
        or not message
    ):
        return jsonify({
            "error": "Name, email, and message are required."
        }), 400

    submitted_at = datetime.utcnow().isoformat()

    if attachment is not None:
        if not isinstance(attachment, dict) or not isinstance(attachment.get("name"), str) or not isinstance(attachment.get("data"), str) or not attachment["data"].startswith("data:") or ";base64," not in attachment["data"]:
            return jsonify({"error": "The attached design file is invalid."}), 400
        if len(attachment["data"]) > 14 * 1024 * 1024:
            return jsonify({"error": "The attached design file is too large."}), 413

    lead = {
        "id": int(datetime.utcnow().timestamp() * 1000),
        "userId": user["id"] if user and user.get("role") == "user" else None,
        "name": name,
        "email": email,
        "requestType": str(
            body.get("requestType", "Consultation")
        ),
        "timeline": str(
            body.get("timeline", "Not specified")
        ),
        "message": message,
        **({"attachment": {"name": attachment["name"][:255], "type": str(attachment.get("type", "application/octet-stream"))[:120], "data": attachment["data"]}} if attachment else {}),
        "status": "New",
        "stage": "Quote requested",
        "progress": 0,
        "statusNote": "Project request received. We will review it shortly.",
        "statusHistory": [{
            "stage": "Quote requested",
            "progress": 0,
            "note": "Project request received. We will review it shortly.",
            "updatedAt": submitted_at
        }],
        "stageUpdatedAt": submitted_at,
        "submittedAt": submitted_at
    }

    db = read_db()

    db["leads"].insert(0, lead)

    write_db(db)

    return jsonify({
        "lead": lead
    }), 201


# --------------------------------------------------
# GET LEADS
# --------------------------------------------------

@app.get("/api/leads")
def get_leads():

    user, error, status = require_user()

    if error:
        return error, status

    db = read_db()

    if user["role"] == "admin":
        leads = db["leads"]
    else:
        leads = [
            lead for lead in db["leads"]
            if (
                lead.get("userId") == user["id"]
                or lead.get("email") == user.get("email")
            )
        ]

    leads = [
        normalize_project(lead)
        for lead in leads
    ]

    write_db(db)

    return jsonify({
        "leads": leads
    })


# --------------------------------------------------
# UPDATE PROJECT
# --------------------------------------------------

@app.patch("/api/leads/<int:lead_id>")
def update_lead(lead_id):

    user, error, status = require_admin()

    if error:
        return error, status

    body = request.get_json(silent=True) or {}

    db = read_db()

    lead = next(
        (item for item in db["leads"]
         if item.get("id") == lead_id),
        None
    )

    if not lead:
        return jsonify({
            "error": "Project not found."
        }), 404

    normalize_project(lead)

    if body.get("status"):
        lead["status"] = str(body["status"])

    next_stage = (
        body.get("stage")
        if body.get("stage") in STAGES
        else lead.get("stage")
    )

    try:
        next_progress = int(
            round(float(body.get(
                "progress",
                lead.get("progress", 0)
            )))
        )
        next_progress = max(
            0,
            min(100, next_progress)
        )
    except Exception:
        next_progress = lead.get("progress", 0)

    next_note = (
        str(body.get("statusNote", "")).strip()[:500]
        if "statusNote" in body
        else lead.get("statusNote", "")
    )

    if (
        next_stage != lead.get("stage")
        or next_progress != lead.get("progress")
        or next_note != lead.get("statusNote")
    ):

        updated_at = datetime.utcnow().isoformat()

        lead["stage"] = next_stage
        lead["progress"] = next_progress
        lead["statusNote"] = next_note
        lead["stageUpdatedAt"] = updated_at

        lead.setdefault("statusHistory", [])

        lead["statusHistory"].insert(0, {
            "stage": next_stage,
            "progress": next_progress,
            "note": next_note or "Project status updated.",
            "updatedAt": updated_at
        })

        lead["statusHistory"] = lead["statusHistory"][:10]

    write_db(db)

    return jsonify({
        "lead": lead
    })


# --------------------------------------------------
# DELETE PROJECT
# --------------------------------------------------

@app.delete("/api/leads/<int:lead_id>")
def delete_lead(lead_id):

    user, error, status = require_admin()

    if error:
        return error, status

    db = read_db()

    db["leads"] = [
        lead for lead in db["leads"]
        if lead.get("id") != lead_id
    ]

    write_db(db)

    return "", 204


# --------------------------------------------------
# GET USERS
# --------------------------------------------------

@app.get("/api/users")
def get_users():

    user, error, status = require_admin()

    if error:
        return error, status

    db = read_db()

    users = [
        public_user(account)
        for account in db["users"]
        if account.get("role") == "user"
    ]

    return jsonify({
        "users": users
    })


# --------------------------------------------------
# PAYMENT PROOF
# --------------------------------------------------

@app.post("/api/payments")
def create_payment():

    user, error, status = require_user()

    if error:
        return error, status

    if user.get("role") != "user":
        return jsonify({
            "error": "Only user accounts can submit payments."
        }), 403

    body = request.get_json(silent=True) or {}

    try:
        amount = float(body.get("amount"))
    except Exception:
        amount = 0

    proof_data = str(body.get("proofData", ""))

    if (
        amount <= 0
        or not proof_data.lower().startswith(
            ("data:image/png;base64,",
             "data:image/jpeg;base64,",
             "data:image/webp;base64,")
        )
    ):
        return jsonify({
            "error": "Enter the paid amount and upload a valid image."
        }), 400

    payment = {
        "id": f"UPI-{int(datetime.utcnow().timestamp() * 1000)}",
        "userId": user["id"],
        "name": user["name"],
        "email": user["email"],
        "amount": amount,
        "proofName": str(
            body.get("proofName", "payment-proof")
        ),
        "proofData": proof_data,
        "submittedAt": datetime.utcnow().isoformat()
    }

    db = read_db()

    db["payments"].insert(0, payment)

    write_db(db)

    response_payment = payment.copy()
    response_payment.pop("proofData", None)

    return jsonify({
        "payment": response_payment
    }), 201


# --------------------------------------------------
# GET PAYMENTS - ADMIN
# --------------------------------------------------

@app.get("/api/payments")
def get_payments():

    user, error, status = require_admin()

    if error:
        return error, status

    db = read_db()

    return jsonify({
        "payments": db["payments"]
    })


# --------------------------------------------------
# STATIC WEBSITE
# --------------------------------------------------

@app.route("/")
def home():
    return send_from_directory(ROOT, "index.html")


@app.route("/<path:filename>")
def static_files(filename):

    requested = ROOT / filename

    try:
        requested.resolve().relative_to(ROOT.resolve())
    except ValueError:
        return "Not found", 404

    if requested.is_file():
        return send_from_directory(
            requested.parent,
            requested.name
        )

    return "Not found", 404


# --------------------------------------------------
# START
# --------------------------------------------------

ensure_store()

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
