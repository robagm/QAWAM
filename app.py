"""
Qawam (قوام) - AI personal trainer web app.
Flask backend: auth, profile, personalized plan, workout sessions, history, dashboard,
weight progress, water, nutrition (with barcode lookup), AI chatbot and Qawam Mirror (digital twin).
Pose estimation runs in the browser with MediaPipe (see static/js/).
"""
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime, date, timedelta
from functools import wraps

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import coach_ai
import fitness
import foods
from database import connect_db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_env_file(path):
    """Reads KEY=value lines from a .env file (no extra library needed). Real environment variables win."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and value and key not in os.environ:
                os.environ[key] = value


load_env_file(os.path.join(BASE_DIR, ".env"))
DB_PATH = os.environ.get("QAWAM_DB", os.path.join(BASE_DIR, "qawam.db"))

app = Flask(__name__)
PRODUCTION = os.environ.get("QAWAM_ENV") == "production" or os.environ.get("RENDER") == "true"
if PRODUCTION and (not os.environ.get("SECRET_KEY") or not os.environ.get("DATABASE_URL")):
    raise RuntimeError("Production requires SECRET_KEY and DATABASE_URL")
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "qawam-dev-secret-change-me")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=PRODUCTION)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    age INTEGER,
    gender TEXT,
    height_cm REAL,
    weight_kg REAL,
    fitness_level TEXT,
    goal TEXT,
    target_weight_kg REAL,
    created_at TEXT NOT NULL,
    email_verified INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    plan_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS workout_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    exercise TEXT NOT NULL,
    total_reps INTEGER NOT NULL,
    correct_reps INTEGER NOT NULL,
    sets_done INTEGER NOT NULL DEFAULT 1,
    duration_sec INTEGER NOT NULL,
    calories REAL NOT NULL,
    form_score REAL NOT NULL,
    errors_json TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS weight_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    log_date TEXT NOT NULL,
    weight_kg REAL NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (user_id, log_date)
);
CREATE TABLE IF NOT EXISTS water_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    log_date TEXT NOT NULL,
    amount_ml INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS food_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    log_date TEXT NOT NULL,
    meal TEXT NOT NULL,
    name TEXT NOT NULL,
    quantity TEXT,
    calories REAL NOT NULL,
    protein REAL NOT NULL DEFAULT 0,
    carbs REAL NOT NULL DEFAULT 0,
    fat REAL NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'manual',
    barcode TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS barcode_cache (
    barcode TEXT PRIMARY KEY,
    data_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    source TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS foods (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id),      -- NULL = built-in food, else the owner's custom food / meal
    kind TEXT NOT NULL,                        -- local | usda | custom | meal
    name TEXT NOT NULL,
    name_ar TEXT,
    category TEXT,
    serving TEXT NOT NULL,                     -- e.g. "1 plate" or "100 g"
    grams REAL,
    unit TEXT NOT NULL DEFAULT 'serving',      -- 'serving': values per serving | 'g': values per 100 g
    kcal REAL NOT NULL,
    protein REAL NOT NULL DEFAULT 0,
    carbs REAL NOT NULL DEFAULT 0,
    fat REAL NOT NULL DEFAULT 0,
    items_json TEXT,                           -- ingredients of a custom meal
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS otp_codes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    purpose TEXT NOT NULL,                     -- verify | reset
    code_hash TEXT NOT NULL,                   -- HMAC-SHA256 of the code, never the code itself
    expires_at INTEGER NOT NULL,               -- unix time
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_otp_user ON otp_codes (user_id, purpose);
CREATE INDEX IF NOT EXISTS idx_foods_user ON foods (user_id, kind);
CREATE INDEX IF NOT EXISTS idx_water_user_date ON water_logs (user_id, log_date);
CREATE INDEX IF NOT EXISTS idx_food_user_date ON food_logs (user_id, log_date);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON workout_sessions (user_id, created_at);
"""

MEALS = {"breakfast": "Breakfast", "lunch": "Lunch", "dinner": "Dinner", "snack": "Snacks"}
WATER_QUICK = [150, 250, 330, 500]


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = connect_db(DB_PATH)
    return g.db


@app.teardown_appcontext
def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    con = connect_db(DB_PATH)
    if os.environ.get("DATABASE_URL"):
        con.execute("SELECT pg_advisory_xact_lock(73149320)")
        con.executescript(SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY").replace(" REAL", " DOUBLE PRECISION").replace("expires_at INTEGER", "expires_at BIGINT").replace("created_at INTEGER", "created_at BIGINT"))
        cols = [r[0] for r in con.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='users'").fetchall()]
    else:
        con.executescript(SCHEMA)
        cols = [r[1] for r in con.execute("PRAGMA table_info(users)")]
    if "email_verified" not in cols:  # upgrade an older database: existing accounts stay usable
        con.execute("ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 0")
        con.execute("UPDATE users SET email_verified = 1")
    foods.load_builtin(con)  # built-in food database (Saudi/common list + USDA), reloaded when the version changes
    con.commit()
    con.close()


init_db()


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_str():
    return date.today().isoformat()


def parse_day(value, default=None):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return default or date.today()


def session_date(row):
    return datetime.strptime(row["created_at"], "%Y-%m-%d %H:%M:%S").date()


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


def profile_complete(user):
    return user is not None and user["age"] is not None


def latest_plan(user_id):
    row = get_db().execute(
        "SELECT plan_json FROM plans WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user_id,)
    ).fetchone()
    return json.loads(row["plan_json"]) if row else None


def get_plan(user):
    """Latest plan; plans made by an older version of the generator are rebuilt and saved automatically."""
    p = latest_plan(user["id"])
    if p is None or p.get("version", 1) < fitness.PLAN_VERSION:
        p = fitness.generate_plan(dict(user))
        db = get_db()
        db.execute("INSERT INTO plans (user_id, plan_json, created_at) VALUES (?, ?, ?)",
                   (user["id"], json.dumps(p), now_str()))
        db.commit()
    return p


def safe_next(default_endpoint):
    nxt = request.form.get("next") or request.args.get("next") or ""
    return nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for(default_endpoint)


# ---------------------------------------------------------------- decorators
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            session.clear()
            if request.path.startswith("/api/"):
                return jsonify({"error": "Not logged in"}), 401
            return redirect(url_for("login", next=request.path))
        g.user = user
        return view(*args, **kwargs)
    return wrapped


def profile_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not profile_complete(g.user):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Complete your profile first"}), 400
            flash("Complete your profile first so we can personalize your plan.", "info")
            return redirect(url_for("profile"))
        return view(*args, **kwargs)
    return wrapped


@app.context_processor
def inject_globals():
    return {"current_user": current_user(), "exercises": fitness.EXERCISES}


# ---------------------------------------------------------------- shared data helpers
def food_totals(user_id, day_str):
    row = get_db().execute(
        """SELECT COALESCE(SUM(calories),0) c, COALESCE(SUM(protein),0) p, COALESCE(SUM(carbs),0) cb,
           COALESCE(SUM(fat),0) f FROM food_logs WHERE user_id=? AND log_date=?""", (user_id, day_str)).fetchone()
    return {"calories": row["c"], "protein": row["p"], "carbs": row["cb"], "fat": row["f"]}


def water_total(user_id, day_str):
    return get_db().execute("SELECT COALESCE(SUM(amount_ml),0) FROM water_logs WHERE user_id=? AND log_date=?",
                            (user_id, day_str)).fetchone()[0]


def burned_on(user_id, day_str):
    return get_db().execute(
        "SELECT COALESCE(SUM(calories),0) FROM workout_sessions WHERE user_id=? AND substr(created_at,1,10)=?",
        (user_id, day_str)).fetchone()[0]


def weight_logs(user_id):
    rows = get_db().execute("SELECT * FROM weight_logs WHERE user_id=? ORDER BY log_date", (user_id,)).fetchall()
    return rows


def upsert_weight(user_id, day_str, kg):
    db = get_db()
    db.execute("""INSERT INTO weight_logs (user_id, log_date, weight_kg, created_at) VALUES (?,?,?,?)
                  ON CONFLICT(user_id, log_date) DO UPDATE SET weight_kg=excluded.weight_kg""",
               (user_id, day_str, kg, now_str()))
    latest = db.execute("SELECT weight_kg FROM weight_logs WHERE user_id=? ORDER BY log_date DESC LIMIT 1",
                        (user_id,)).fetchone()
    if latest:
        db.execute("UPDATE users SET weight_kg=? WHERE id=?", (latest["weight_kg"], user_id))


def progress_summary(user):
    logs = weight_logs(user["id"])
    points = [(date.fromisoformat(r["log_date"]), r["weight_kg"]) for r in logs]
    start = points[0][1] if points else user["weight_kg"]
    current = user["weight_kg"]
    target = user["target_weight_kg"]
    if abs(start - target) < 0.05:
        pct = 100 if abs(current - target) < 0.5 else 0
    else:
        pct = (start - current) / (start - target) * 100
    recent = [p for p in points if p[0] >= date.today() - timedelta(days=42)]
    trend = fitness.weight_trend(recent)
    goal_date = fitness.projected_goal_date(current, target, trend, date.today()) if trend else None
    return {"logs": logs, "points": points, "start": round(start, 1), "current": round(current, 1),
            "target": round(target, 1), "change": round(current - start, 1),
            "pct": max(0, min(100, round(pct))), "trend": trend, "goal_date": goal_date}


def trend_text(p):
    if p["trend"] is None:
        return "not enough weight logs yet (need 2+ entries over a week)"
    direction = "losing" if p["trend"] < 0 else "gaining" if p["trend"] > 0 else "stable at"
    t = f"{direction} {abs(p['trend'])} kg/week"
    if p["goal_date"]:
        t += f", projected to reach target around {p['goal_date'].strftime('%d %b %Y')}"
    return t


def top_errors(user_id, n=3):
    totals = {}
    for r in get_db().execute("SELECT errors_json FROM workout_sessions WHERE user_id=?", (user_id,)):
        for k, v in json.loads(r["errors_json"] or "{}").items():
            totals[k] = totals.get(k, 0) + v
    return [k for k, _ in sorted(totals.items(), key=lambda kv: -kv[1])[:n]]


def training_weekdays(plan):
    return {d["weekday"] for d in plan["week"] if d["type"] == "training"}


def workout_streak(user_id, plan):
    rows = get_db().execute("SELECT created_at FROM workout_sessions WHERE user_id=?", (user_id,)).fetchall()
    dates = {session_date(r) for r in rows}
    return fitness.compute_streak(dates, training_weekdays(plan), date.today())


# ---------------------------------------------------------------- auth
@app.route("/")
def index():
    if session.get("user_id") and current_user():
        return redirect(url_for("dashboard"))
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        error = None
        if not name or not email or not password:
            error = "All fields are required."
        elif "@" not in email or "." not in email.split("@")[-1]:
            error = "Enter a valid email."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        elif password != confirm:
            error = "Passwords do not match."
        elif get_db().execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            error = "An account with this email already exists. Log in (unverified accounts get a new code)."
        if error:
            flash(error, "error")
            return render_template("register.html", name=name, email=email)
        db = get_db()
        cur = db.execute(
            "INSERT INTO users (name, email, password_hash, created_at, email_verified) VALUES (?, ?, ?, ?, 0)",
            (name, email, generate_password_hash(password), now_str()),
        )
        db.commit()
        user = db.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        session.clear()
        session["verify_uid"] = user["id"]
        ok, msg = issue_otp(user, "verify")
        flash(msg, "success" if ok else "error")
        return redirect(url_for("verify_email"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Incorrect email or password.", "error")
            return render_template("login.html", email=email)
        if not user["email_verified"]:
            # login is blocked until the email is confirmed with the OTP code
            session.clear()
            session["verify_uid"] = user["id"]
            if otp_resend_wait(user["id"], "verify") == 0 or not active_otp(user["id"], "verify"):
                ok, msg = issue_otp(user, "verify")
                flash("Please verify your email before logging in. " + msg, "info" if ok else "error")
            else:
                flash("Please verify your email before logging in. Enter the code we sent you.", "info")
            return redirect(url_for("verify_email"))
        session.clear()
        session["user_id"] = user["id"]
        nxt = request.args.get("next", "")
        return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("dashboard"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# ---------------------------------------------------------------- email (Brevo HTTPS API) + one-time codes (OTP)
OTP_TTL = 10 * 60          # a code is valid for 10 minutes
OTP_MAX_ATTEMPTS = 5       # wrong tries before the code is cancelled
OTP_RESEND_WAIT = 60       # seconds before a new code can be requested
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def mail_configured():
    return bool(os.environ.get("BREVO_API_KEY") and os.environ.get("BREVO_SENDER_EMAIL"))


def send_email(to, subject, text, html=None):
    payload = {
        "sender": {"name": os.environ.get("BREVO_SENDER_NAME", "Qawam"),
                   "email": os.environ["BREVO_SENDER_EMAIL"]},
        "to": [{"email": to}], "subject": subject, "textContent": text,
    }
    if html:
        payload["htmlContent"] = html
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"api-key": os.environ["BREVO_API_KEY"], "Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        if not 200 <= response.status < 300:
            raise OSError("Email provider rejected the request")


def otp_hash(user_id, purpose, code):
    key = app.config["SECRET_KEY"].encode()
    return hmac.new(key, f"{user_id}:{purpose}:{code}".encode(), hashlib.sha256).hexdigest()


def active_otp(user_id, purpose):
    return get_db().execute(
        "SELECT * FROM otp_codes WHERE user_id=? AND purpose=? AND expires_at>? ORDER BY id DESC LIMIT 1",
        (user_id, purpose, int(time.time()))).fetchone()


def otp_resend_wait(user_id, purpose):
    """Seconds left before another code may be sent (0 = allowed now)."""
    row = get_db().execute("SELECT created_at FROM otp_codes WHERE user_id=? AND purpose=? ORDER BY id DESC LIMIT 1",
                           (user_id, purpose)).fetchone()
    return max(0, OTP_RESEND_WAIT - (int(time.time()) - row["created_at"])) if row else 0


def issue_otp(user, purpose):
    """Create a new 6-digit code (cancelling any previous one) and email it. Returns (ok, message)."""
    wait = otp_resend_wait(user["id"], purpose)
    if wait:
        return False, f"Please wait {wait} seconds before requesting a new code."
    code = f"{secrets.randbelow(10 ** 6):06d}"
    now = int(time.time())
    db = get_db()
    db.execute("DELETE FROM otp_codes WHERE user_id=? AND purpose=?", (user["id"], purpose))  # old code no longer valid
    db.execute("INSERT INTO otp_codes (user_id, purpose, code_hash, expires_at, created_at) VALUES (?,?,?,?,?)",
               (user["id"], purpose, otp_hash(user["id"], purpose, code), now + OTP_TTL, now))
    db.commit()
    subject = "Your Qawam verification code" if purpose == "verify" else "Your Qawam password reset code"
    action = "verify your email" if purpose == "verify" else "reset your password"
    action_ar = "تأكيد بريدك الإلكتروني" if purpose == "verify" else "إعادة تعيين كلمة المرور"
    text = (f"Hi {user['name']},\n\nYour Qawam code to {action} is: {code}\n\n"
            f"It expires in {OTP_TTL // 60} minutes. If you didn't request it, ignore this email.\n\n"
            f"رمز قوام لـ{action_ar}: {code}\nصالح لمدة {OTP_TTL // 60} دقائق.")
    html = render_template("email_code.html", name=user["name"], code=code, action=action, action_ar=action_ar,
                           minutes=OTP_TTL // 60)
    try:
        if not mail_configured():
            raise OSError("Brevo configuration missing")
        send_email(user["email"], subject, text, html)
    except (OSError, ValueError) as e:
        app.logger.error("Email delivery request failed: %s (HTTP status: %s)", type(e).__name__, getattr(e, "code", "n/a"))
        db.execute("DELETE FROM otp_codes WHERE user_id=? AND purpose=? AND code_hash=?", (user["id"], purpose, otp_hash(user["id"], purpose, code)))
        db.commit()
        return False, "We couldn't send the email right now. Check the email address or try again shortly."
    return True, f"We sent a 6-digit code to {mask_email(user['email'])}. Check your inbox (and spam folder)."


def check_otp(user_id, purpose, code):
    """Returns (ok, error_message). Enforces expiry and the attempt limit."""
    code = (code or "").translate(ARABIC_DIGITS).strip().replace(" ", "")
    db = get_db()
    row = db.execute("SELECT * FROM otp_codes WHERE user_id=? AND purpose=? ORDER BY id DESC LIMIT 1",
                     (user_id, purpose)).fetchone()
    if row is None:
        return False, "No active code. Request a new code."
    if row["expires_at"] <= int(time.time()):
        db.execute("DELETE FROM otp_codes WHERE id=?", (row["id"],)); db.commit()
        return False, "This code has expired. Request a new code."
    if row["attempts"] >= OTP_MAX_ATTEMPTS:
        return False, "Too many wrong attempts. Request a new code."
    if not (len(code) == 6 and code.isdigit()
            and hmac.compare_digest(row["code_hash"], otp_hash(user_id, purpose, code))):
        attempts = row["attempts"] + 1
        db.execute("UPDATE otp_codes SET attempts=? WHERE id=?", (attempts, row["id"])); db.commit()
        left = OTP_MAX_ATTEMPTS - attempts
        return False, (f"Incorrect code. {left} attempt{'s' if left != 1 else ''} left." if left
                       else "Too many wrong attempts. Request a new code.")
    db.execute("DELETE FROM otp_codes WHERE user_id=? AND purpose=?", (user_id, purpose)); db.commit()
    return True, None


def mask_email(email):
    name, _, domain = email.partition("@")
    shown = name[:2] if len(name) > 3 else name[:1]
    return f"{shown}{'•' * max(2, len(name) - len(shown))}@{domain}"


# ---------------------------------------------------------------- verify email (sign-up)
@app.route("/verify", methods=["GET", "POST"])
def verify_email():
    uid = session.get("verify_uid")
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone() if uid else None
    if user is None:
        return redirect(url_for("login"))
    if user["email_verified"]:
        session.clear(); session["user_id"] = user["id"]
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        ok, err = check_otp(user["id"], "verify", request.form.get("code"))
        if ok:
            db = get_db()
            db.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (user["id"],)); db.commit()
            session.clear(); session["user_id"] = user["id"]
            flash("Email verified! Tell us about yourself to build your plan." if not profile_complete(user)
                  else "Email verified. Welcome back!", "success")
            return redirect(url_for("profile") if not profile_complete(user) else url_for("dashboard"))
        flash(err, "error")
    return render_template("verify.html", email=mask_email(user["email"]),
                           wait=otp_resend_wait(user["id"], "verify"), minutes=OTP_TTL // 60)


@app.route("/verify/resend", methods=["POST"])
def verify_resend():
    uid = session.get("verify_uid")
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone() if uid else None
    if user is None:
        return redirect(url_for("login"))
    ok, msg = issue_otp(user, "verify")
    flash(msg, "success" if ok else "error")
    return redirect(url_for("verify_email"))


# ---------------------------------------------------------------- forgot password (code by email)
@app.route("/forgot", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        if "@" not in email:
            flash("Enter a valid email.", "error")
            return render_template("forgot.html", email=email)
        user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        session.pop("reset_email", None)
        session["reset_email"] = email
        if user:
            ok, msg = issue_otp(user, "reset")
            if not ok:
                flash(msg, "error")
            elif not mail_configured():
                flash(msg, "info")
        # same message whether or not the account exists (doesn't reveal who is registered)
        flash("If an account exists for that email, we sent a 6-digit code to it. Enter it below with your new password.",
              "success")
        return redirect(url_for("reset_password"))
    return render_template("forgot.html")


@app.route("/reset", methods=["GET", "POST"])
def reset_password():
    email = session.get("reset_email")
    if not email:
        return redirect(url_for("forgot_password"))
    user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if request.method == "POST":
        password = request.form.get("password", "")
        if len(password) < 6:
            flash("Password must be at least 6 characters.", "error")
        elif password != request.form.get("confirm", ""):
            flash("Passwords do not match.", "error")
        elif user is None:
            flash("Incorrect code.", "error")
        else:
            ok, err = check_otp(user["id"], "reset", request.form.get("code"))
            if ok:
                db = get_db()
                # the code proves the person owns the email, so the email also counts as verified
                db.execute("UPDATE users SET password_hash=?, email_verified=1 WHERE id=?",
                           (generate_password_hash(password), user["id"]))
                db.commit()
                session.clear()
                flash("Password changed. You can log in with your new password now.", "success")
                return redirect(url_for("login"))
            flash(err, "error")
    wait = otp_resend_wait(user["id"], "reset") if user else 0
    return render_template("reset.html", email=mask_email(email), wait=wait, minutes=OTP_TTL // 60)


@app.route("/reset/resend", methods=["POST"])
def reset_resend():
    email = session.get("reset_email")
    if not email:
        return redirect(url_for("forgot_password"))
    user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user:
        ok, msg = issue_otp(user, "reset")
        flash(msg, "success" if ok else "error")
    else:
        flash("If an account exists for that email, we sent a new code.", "success")
    return redirect(url_for("reset_password"))


# ---------------------------------------------------------------- delete account
USER_TABLES = ("workout_sessions", "plans", "weight_logs", "water_logs", "food_logs", "chat_messages", "foods", "otp_codes")


@app.route("/account/delete", methods=["POST"])
@login_required
def delete_account():
    user = g.user
    if not check_password_hash(user["password_hash"], request.form.get("password", "")):
        flash("Incorrect password. Your account was not deleted.", "error")
        return redirect(url_for("profile") + "#danger")
    if request.form.get("confirm") != "yes":
        flash("Tick the confirmation box to delete your account.", "error")
        return redirect(url_for("profile") + "#danger")
    db = get_db()
    for t in USER_TABLES:
        db.execute(f"DELETE FROM {t} WHERE user_id = ?", (user["id"],))
    db.execute("DELETE FROM users WHERE id = ?", (user["id"],))
    db.commit()
    session.clear()
    flash("Your account and all its data have been permanently deleted.", "success")
    return redirect(url_for("index"))


# ---------------------------------------------------------------- profile
def _parse_profile(form):
    errors = []

    def num(field, lo, hi, cast=float):
        try:
            v = cast(form.get(field, ""))
        except ValueError:
            errors.append(f"{field.replace('_', ' ').title()} is required.")
            return None
        if not lo <= v <= hi:
            errors.append(f"{field.replace('_', ' ').title()} must be between {lo} and {hi}.")
        return v

    data = {
        "name": form.get("name", "").strip(),
        "age": num("age", 13, 90, int),
        "height_cm": num("height_cm", 120, 230),
        "weight_kg": num("weight_kg", 30, 250),
        "target_weight_kg": num("target_weight_kg", 30, 250),
        "gender": form.get("gender"),
        "fitness_level": form.get("fitness_level"),
        "goal": form.get("goal"),
    }
    if not data["name"]:
        errors.append("Name is required.")
    if data["gender"] not in fitness.GENDERS:
        errors.append("Select a gender.")
    if data["fitness_level"] not in fitness.LEVELS:
        errors.append("Select a fitness level.")
    if data["goal"] not in fitness.GOALS:
        errors.append("Select a goal.")
    return data, errors


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = g.user
    if request.method == "POST":
        data, errors = _parse_profile(request.form)
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("profile.html", form=data, levels=fitness.LEVELS,
                                   goals=fitness.GOALS, genders=fitness.GENDERS)
        db = get_db()
        db.execute(
            """UPDATE users SET name=?, age=?, gender=?, height_cm=?, weight_kg=?,
               fitness_level=?, goal=?, target_weight_kg=? WHERE id=?""",
            (data["name"], data["age"], data["gender"], data["height_cm"], data["weight_kg"],
             data["fitness_level"], data["goal"], data["target_weight_kg"], user["id"]),
        )
        if user["weight_kg"] is None or abs((user["weight_kg"] or 0) - data["weight_kg"]) > 0.001:
            upsert_weight(user["id"], today_str(), data["weight_kg"])  # weight change feeds Progress
        plan = fitness.generate_plan(data)
        db.execute("INSERT INTO plans (user_id, plan_json, created_at) VALUES (?, ?, ?)",
                   (user["id"], json.dumps(plan), now_str()))
        db.commit()
        flash("Profile saved. Your personalized plan is ready.", "success")
        return redirect(url_for("plan"))
    return render_template("profile.html", form=dict(user), levels=fitness.LEVELS,
                           goals=fitness.GOALS, genders=fitness.GENDERS)


# ---------------------------------------------------------------- plan
@app.route("/plan")
@profile_required
def plan():
    p = get_plan(g.user)
    sessions = get_db().execute("SELECT exercise, total_reps, form_score FROM workout_sessions WHERE user_id=? ORDER BY id",
                                (g.user["id"],)).fetchall()
    return render_template("plan.html", plan=p, today_wd=date.today().weekday(),
                           tips=fitness.progression_tips(p, sessions))


# ---------------------------------------------------------------- workout
@app.route("/workout")
@profile_required
def workout():
    p = get_plan(g.user)
    today = next((d for d in p["week"] if d["weekday"] == date.today().weekday()), None)
    return render_template("workout.html", today=today, plan=p)


@app.route("/workout/<exercise>")
@profile_required
def workout_session(exercise):
    if exercise not in fitness.EXERCISES:
        abort(404)
    p = get_plan(g.user)
    default = {"sets": 3, "reps": fitness.DEFAULT_REPS[exercise]}
    found = False
    for day in p["week"]:
        for ex in day["exercises"]:
            if ex["key"] == exercise and not found:
                default = {"sets": ex["sets"], "reps": ex["reps"]}
                found = True
    sets = request.args.get("sets", default["sets"], type=int)
    reps = request.args.get("reps", default["reps"], type=int)
    sets = min(max(sets, 1), 10)
    reps = min(max(reps, 1), 100)
    return render_template("session.html", ex=fitness.EXERCISES[exercise], sets=sets, reps=reps,
                           rest_seconds=p["rest_seconds"])


@app.route("/api/sessions", methods=["POST"])
@profile_required
def save_session():
    data = request.get_json(silent=True) or {}
    exercise = data.get("exercise")
    if exercise not in fitness.EXERCISES:
        return jsonify({"error": "Unknown exercise"}), 400
    try:
        total = int(data.get("total_reps", 0))
        correct = int(data.get("correct_reps", 0))
        duration = int(data.get("duration_sec", 0))
        sets_done = int(data.get("sets_done", 1))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid numbers"}), 400
    if total <= 0:
        return jsonify({"error": "No reps recorded"}), 400
    correct = max(0, min(correct, total))
    duration = max(1, min(duration, 4 * 3600))
    errors = data.get("errors") or {}
    if not isinstance(errors, dict):
        errors = {}
    errors = {str(k)[:120]: int(v) for k, v in errors.items() if isinstance(v, (int, float))}

    kcal = fitness.calories_burned(exercise, g.user["weight_kg"], duration)
    score = round(correct / total * 100, 1)
    db = get_db()
    cur = db.execute(
        """INSERT INTO workout_sessions (user_id, exercise, total_reps, correct_reps, sets_done,
           duration_sec, calories, form_score, errors_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (g.user["id"], exercise, total, correct, max(1, sets_done), duration, kcal, score,
         json.dumps(errors), now_str()),
    )
    db.commit()
    return jsonify({"id": cur.lastrowid, "calories": kcal, "form_score": score})


# ---------------------------------------------------------------- history
@app.route("/history")
@profile_required
def history():
    rows = get_db().execute(
        "SELECT * FROM workout_sessions WHERE user_id = ? ORDER BY id DESC", (g.user["id"],)
    ).fetchall()
    sessions = []
    for r in rows:
        s = dict(r)
        errs = json.loads(r["errors_json"] or "{}")
        s["top_errors"] = sorted(errs.items(), key=lambda kv: -kv[1])[:3]
        s["exercise_name"] = fitness.EXERCISES.get(r["exercise"], {"name": r["exercise"]})["name"]
        sessions.append(s)
    return render_template("history.html", sessions=sessions)


@app.route("/history/<int:session_id>/delete", methods=["POST"])
@profile_required
def delete_session(session_id):
    db = get_db()
    db.execute("DELETE FROM workout_sessions WHERE id = ? AND user_id = ?", (session_id, g.user["id"]))
    db.commit()
    flash("Session deleted.", "success")
    return redirect(url_for("history"))


# ---------------------------------------------------------------- progress (weight) - feature 7
@app.route("/progress", methods=["GET", "POST"])
@profile_required
def progress():
    user = g.user
    if request.method == "POST":
        try:
            kg = float(request.form.get("weight_kg", ""))
        except ValueError:
            kg = None
        day = parse_day(request.form.get("log_date"))
        if kg is None or not 30 <= kg <= 250:
            flash("Enter a weight between 30 and 250 kg.", "error")
        elif day > date.today():
            flash("You can't log a weight in the future.", "error")
        else:
            upsert_weight(user["id"], day.isoformat(), round(kg, 1))
            get_db().commit()
            flash(f"Weight {kg:.1f} kg saved for {day.strftime('%d %b')}.", "success")
        return redirect(url_for("progress"))

    p = progress_summary(user)
    health = fitness.health_summary(dict(user))
    chart = {"dates": [d.isoformat() for d, _ in p["points"]], "weights": [w for _, w in p["points"]],
             "target": p["target"]}
    return render_template("progress.html", p=p, health=health, chart=chart, today=today_str(),
                           trend_text=trend_text(p), logs=list(reversed(p["logs"])))


@app.route("/progress/<int:log_id>/delete", methods=["POST"])
@profile_required
def delete_weight(log_id):
    db = get_db()
    db.execute("DELETE FROM weight_logs WHERE id=? AND user_id=?", (log_id, g.user["id"]))
    latest = db.execute("SELECT weight_kg FROM weight_logs WHERE user_id=? ORDER BY log_date DESC LIMIT 1",
                        (g.user["id"],)).fetchone()
    if latest:
        db.execute("UPDATE users SET weight_kg=? WHERE id=?", (latest["weight_kg"], g.user["id"]))
    db.commit()
    flash("Entry deleted.", "success")
    return redirect(url_for("progress"))


# ---------------------------------------------------------------- water - feature 10
@app.route("/water")
@profile_required
def water():
    uid = g.user["id"]
    goal = fitness.daily_water_ml(g.user["weight_kg"])
    today = date.today()
    entries = get_db().execute("SELECT * FROM water_logs WHERE user_id=? AND log_date=? ORDER BY id DESC",
                               (uid, today.isoformat())).fetchall()
    total = sum(e["amount_ml"] for e in entries)
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    rows = get_db().execute(
        "SELECT log_date, SUM(amount_ml) s FROM water_logs WHERE user_id=? AND log_date>=? GROUP BY log_date",
        (uid, (today - timedelta(days=60)).isoformat())).fetchall()
    per_day = {r["log_date"]: r["s"] for r in rows}
    met = {date.fromisoformat(d) for d, s in per_day.items() if s >= goal}
    chart = {"labels": [d.strftime("%a %d") for d in days], "values": [per_day.get(d.isoformat(), 0) for d in days],
             "goal": goal}
    week_avg = round(sum(chart["values"]) / 7)
    return render_template("water.html", goal=goal, total=total, entries=entries, chart=chart, quick=WATER_QUICK,
                           pct=min(100, round(total / goal * 100)) if goal else 0,
                           streak=fitness.goal_streak(met, today), week_avg=week_avg)


@app.route("/water/add", methods=["POST"])
@profile_required
def water_add():
    try:
        amount = int(float(request.form.get("amount_ml", "0")))
    except ValueError:
        amount = 0
    if not 10 <= amount <= 3000:
        flash("Enter an amount between 10 and 3000 ml.", "error")
    else:
        db = get_db()
        db.execute("INSERT INTO water_logs (user_id, log_date, amount_ml, created_at) VALUES (?,?,?,?)",
                   (g.user["id"], today_str(), amount, now_str()))
        db.commit()
        total = water_total(g.user["id"], today_str())
        goal = fitness.daily_water_ml(g.user["weight_kg"])
        flash(f"+{amount} ml added. {total} / {goal} ml today" + (" 🎉 Goal reached!" if total >= goal else "."), "success")
    return redirect(safe_next("water"))


@app.route("/water/<int:entry_id>/delete", methods=["POST"])
@profile_required
def water_delete(entry_id):
    db = get_db()
    db.execute("DELETE FROM water_logs WHERE id=? AND user_id=?", (entry_id, g.user["id"]))
    db.commit()
    return redirect(url_for("water"))


# ---------------------------------------------------------------- nutrition - feature 11
@app.route("/nutrition")
@profile_required
def nutrition():
    uid = g.user["id"]
    day = parse_day(request.args.get("date"))
    if day > date.today():
        day = date.today()
    day_s = day.isoformat()
    entries = get_db().execute("SELECT * FROM food_logs WHERE user_id=? AND log_date=? ORDER BY id",
                               (uid, day_s)).fetchall()
    meals = {k: {"label": v, "items": [], "kcal": 0} for k, v in MEALS.items()}
    for e in entries:
        m = meals.get(e["meal"], meals["snack"])
        m["items"].append(e)
        m["kcal"] += e["calories"]
    totals = food_totals(uid, day_s)
    targets = fitness.macro_targets(dict(g.user))
    burned = burned_on(uid, day_s)
    remaining = targets["calories"] - totals["calories"] + burned
    days = [day - timedelta(days=i) for i in range(6, -1, -1)]
    rows = get_db().execute(
        "SELECT log_date, SUM(calories) s FROM food_logs WHERE user_id=? AND log_date BETWEEN ? AND ? GROUP BY log_date",
        (uid, days[0].isoformat(), day_s)).fetchall()
    per_day = {r["log_date"]: round(r["s"]) for r in rows}
    chart = {"labels": [d.strftime("%a %d") for d in days], "values": [per_day.get(d.isoformat(), 0) for d in days],
             "target": targets["calories"]}
    hour = datetime.now().hour
    default_meal = "breakfast" if hour < 11 else "lunch" if hour < 16 else "dinner" if hour < 22 else "snack"
    my_foods = get_db().execute("SELECT * FROM foods WHERE user_id=? ORDER BY kind DESC, name", (uid,)).fetchall()
    food_count = get_db().execute("SELECT COUNT(*) FROM foods WHERE user_id IS NULL").fetchone()[0]
    return render_template("nutrition.html", day=day, day_s=day_s, meals=meals, totals=totals, targets=targets,
                           my_foods=my_foods, food_count=food_count,
                           burned=round(burned), remaining=round(remaining), chart=chart, meal_names=MEALS,
                           is_today=day == date.today(), prev_day=(day - timedelta(days=1)).isoformat(),
                           next_day=(day + timedelta(days=1)).isoformat(), default_meal=default_meal)


@app.route("/nutrition/add", methods=["POST"])
@profile_required
def nutrition_add():
    f = request.form
    day = parse_day(f.get("log_date"))
    meal = f.get("meal") if f.get("meal") in MEALS else "snack"
    name = (f.get("name") or "").strip()[:120]
    source = f.get("source") if f.get("source") in ("database", "barcode", "manual", "custom", "meal") else "manual"

    def num(field, hi):
        try:
            v = float(f.get(field) or 0)
        except ValueError:
            return None
        return round(v, 1) if 0 <= v <= hi else None

    kcal, p, c, fat = num("calories", 5000), num("protein", 500), num("carbs", 1000), num("fat", 500)
    back = url_for("nutrition", date=day.isoformat())
    if not name or kcal is None or None in (p, c, fat):
        flash("Enter a food name and valid calories / macros.", "error")
        return redirect(back)
    if day > date.today():
        flash("You can't log food in the future.", "error")
        return redirect(url_for("nutrition"))
    db = get_db()
    if source == "manual" and f.get("save_food") == "1":
        foods.save_custom(db, g.user["id"], "custom", name, (f.get("quantity") or "").strip()[:60] or "1 serving",
                          {"kcal": kcal, "protein": p, "carbs": c, "fat": fat}, now=now_str())
    db.execute("""INSERT INTO food_logs (user_id, log_date, meal, name, quantity, calories, protein, carbs, fat,
                  source, barcode, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
               (g.user["id"], day.isoformat(), meal, name, (f.get("quantity") or "")[:60], kcal, p, c, fat,
                source, (f.get("barcode") or "")[:32] or None, now_str()))
    db.commit()
    flash(f"Added {name} ({round(kcal)} kcal) to {MEALS[meal]}.", "success")
    return redirect(back)


@app.route("/nutrition/<int:entry_id>/delete", methods=["POST"])
@profile_required
def nutrition_delete(entry_id):
    db = get_db()
    row = db.execute("SELECT log_date FROM food_logs WHERE id=? AND user_id=?", (entry_id, g.user["id"])).fetchone()
    db.execute("DELETE FROM food_logs WHERE id=? AND user_id=?", (entry_id, g.user["id"]))
    db.commit()
    return redirect(url_for("nutrition", date=row["log_date"] if row else None))


@app.route("/api/foods/search")
@profile_required
def food_search():
    return jsonify(foods.search_db(get_db(), g.user["id"], request.args.get("q", "")))


@app.route("/foods/meal", methods=["POST"])
@profile_required
def create_meal():
    """Create-a-meal: several foods combined into one reusable item (like health apps)."""
    f = request.form
    name = (f.get("name") or "").strip()[:120]
    day = parse_day(f.get("log_date"))
    meal = f.get("meal") if f.get("meal") in MEALS else "snack"
    back = url_for("nutrition", date=day.isoformat())
    try:
        items = json.loads(f.get("items_json") or "[]")
    except ValueError:
        items = []
    clean = []
    for it in items[:40] if isinstance(items, list) else []:
        try:
            clean.append({"name": str(it["name"])[:120], "qty": str(it.get("qty", ""))[:40],
                          **{k: max(0.0, min(5000.0, float(it[k]))) for k in ("kcal", "protein", "carbs", "fat")}})
        except (KeyError, TypeError, ValueError):
            continue
    if not name or not clean:
        flash("Give the meal a name and add at least one food.", "error")
        return redirect(back)
    tot = {k: round(sum(i[k] for i in clean), 1) for k in ("kcal", "protein", "carbs", "fat")}
    food_id = foods.save_custom(get_db(), g.user["id"], "meal", name, f"1 meal ({len(clean)} items)", tot,
                                items=clean, now=now_str())
    msg = f"Meal \"{name}\" saved to My foods ({round(tot['kcal'])} kcal)."
    if f.get("log") == "1" and day <= date.today():
        get_db().execute("""INSERT INTO food_logs (user_id, log_date, meal, name, quantity, calories, protein, carbs, fat,
                            source, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                         (g.user["id"], day.isoformat(), meal, name, "1 meal", tot["kcal"], tot["protein"], tot["carbs"],
                          tot["fat"], "meal", now_str()))
        msg += f" Added to {MEALS[meal]}."
    get_db().commit()
    flash(msg, "success")
    return redirect(back)


@app.route("/foods/<int:food_id>/delete", methods=["POST"])
@profile_required
def delete_food(food_id):
    db = get_db()
    db.execute("DELETE FROM foods WHERE id=? AND user_id=?", (food_id, g.user["id"]))
    db.commit()
    flash("Removed from My foods.", "success")
    return redirect(url_for("nutrition", date=request.form.get("date")) + "#myfoods")


def fetch_open_food_facts(code):
    """Look up a product barcode on Open Food Facts (free, no API key). Returns dict or None."""
    url = (f"https://world.openfoodfacts.org/api/v2/product/{code}.json"
           "?fields=product_name,product_name_en,product_name_ar,brands,nutriments,serving_size,serving_quantity,image_front_small_url")
    req = urllib.request.Request(url, headers={"User-Agent": "Qawam/1.0 (graduation project fitness app)"})
    with urllib.request.urlopen(req, timeout=10) as r:
        data = json.loads(r.read().decode())
    if data.get("status") != 1 or "product" not in data:
        return None
    pr = data["product"]
    n = pr.get("nutriments", {})

    def val(key):
        v = n.get(key)
        try:
            return round(float(v), 1)
        except (TypeError, ValueError):
            return None

    kcal = val("energy-kcal_100g")
    if kcal is None and val("energy_100g") is not None:
        kcal = round(val("energy_100g") / 4.184, 1)  # kJ -> kcal
    name = pr.get("product_name") or pr.get("product_name_en") or pr.get("product_name_ar") or "Unknown product"
    try:
        serving_g = float(pr.get("serving_quantity")) if pr.get("serving_quantity") else None
    except (TypeError, ValueError):
        serving_g = None
    return {
        "barcode": code, "name": name.strip(), "brand": (pr.get("brands") or "").split(",")[0].strip(),
        "per100": {"kcal": kcal, "protein": val("proteins_100g") or 0, "carbs": val("carbohydrates_100g") or 0,
                   "fat": val("fat_100g") or 0},
        "serving_g": serving_g, "serving_label": pr.get("serving_size"), "image": pr.get("image_front_small_url"),
    }


@app.route("/api/foods/barcode/<code>")
@profile_required
def food_barcode(code):
    if not code.isdigit() or not 6 <= len(code) <= 14:
        return jsonify({"found": False, "error": "Invalid barcode"}), 400
    db = get_db()
    cached = db.execute("SELECT data_json FROM barcode_cache WHERE barcode=?", (code,)).fetchone()
    if cached:
        return jsonify({"found": True, **json.loads(cached["data_json"])})
    try:
        product = fetch_open_food_facts(code)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        return jsonify({"found": False, "error": f"Could not reach the food database ({type(e).__name__}). "
                                                 "Check your internet or enter the food manually."}), 502
    if not product:
        return jsonify({"found": False, "error": "Product not found. Enter it manually."}), 404
    if product["per100"]["kcal"] is None:
        return jsonify({"found": False, "error": "Product found but it has no calorie data. Enter it manually.",
                        "name": product["name"]}), 404
    db.execute("INSERT INTO barcode_cache (barcode, data_json, fetched_at) VALUES (?,?,?) ON CONFLICT(barcode) DO UPDATE SET data_json=excluded.data_json, fetched_at=excluded.fetched_at",
               (code, json.dumps(product), now_str()))
    db.commit()
    return jsonify({"found": True, **product})


# ---------------------------------------------------------------- Qawam Mirror (digital twin) - feature 14
def twin_model(user):
    """Builds the inputs for the digital twin: current state, goal state and a rate of change
    derived from the user's real data (nutrition logs > weight trend > safe default)."""
    uid = user["id"]
    today = date.today()
    tdee = fitness.tdee(user)
    since = (today - timedelta(days=7)).isoformat()
    rows = get_db().execute(
        "SELECT log_date, SUM(calories) s FROM food_logs WHERE user_id=? AND log_date>=? AND log_date<? GROUP BY log_date",
        (uid, since, today.isoformat())).fetchall()
    logged_days = [r["s"] for r in rows if r["s"] >= 500]  # ignore clearly incomplete days
    p = progress_summary(user)
    avg_intake = round(sum(logged_days) / len(logged_days)) if logged_days else None
    burned_7 = get_db().execute(
        "SELECT COALESCE(SUM(calories),0) FROM workout_sessions WHERE user_id=? AND created_at>=?",
        (uid, since)).fetchone()[0]

    if avg_intake is not None and len(logged_days) >= 3:
        balance = avg_intake - tdee
        rate = balance * 7 / fitness.KCAL_PER_KG
        source = f"your average intake of {avg_intake} kcal/day over {len(logged_days)} logged days vs. ~{round(tdee)} kcal/day burned"
    elif p["trend"] is not None:
        rate = p["trend"]
        source = "your weight log trend over the last 6 weeks"
    else:
        rate = fitness.goal_rate(user)
        source = "a safe default pace for your goal (log meals or weight to personalize this)"
    rate = round(max(-1.0, min(1.0, rate)), 2)

    sessions_4w = get_db().execute(
        "SELECT COUNT(DISTINCT substr(created_at,1,10)), COALESCE(AVG(form_score),0) FROM workout_sessions WHERE user_id=? AND created_at>=?",
        (uid, (today - timedelta(days=28)).isoformat())).fetchone()
    target = user["target_weight_kg"]
    diff = target - user["weight_kg"]
    toward = rate != 0 and (diff > 0) == (rate > 0) and abs(diff) >= 0.3
    weeks_to_goal = round(abs(diff / rate)) if toward else None
    return {
        "user": {"height_cm": user["height_cm"], "age": user["age"], "gender": user["gender"]},
        "current": fitness.body_state(user["weight_kg"], user),
        "goal": fitness.body_state(target, user),
        "target": target, "rate": rate, "source": source, "toward": toward,
        "weeks_to_goal": weeks_to_goal, "horizon": min(104, max(12, (weeks_to_goal or 12))),
        "avg_intake": avg_intake, "tdee": round(tdee), "burned_7": round(burned_7),
        "workouts_per_week": round(sessions_4w[0] / 4, 1), "avg_form": round(sessions_4w[1]),
    }


@app.route("/mirror")
@profile_required
def mirror():
    return render_template("mirror.html", m=twin_model(dict(g.user)))


@app.route("/twin")
def twin_redirect():  # old URL
    return redirect(url_for("mirror"))


# ---------------------------------------------------------------- AI chatbot - feature 12
def chat_context(user):
    uid = user["id"]
    today = today_str()
    p = get_plan(user)
    tp = next((d for d in p["week"] if d["weekday"] == date.today().weekday()), None)
    if tp and tp["type"] == "training":
        tp_text = f"{tp['focus']}: " + ", ".join(f"{e['name']} {e['sets']}x{e['reps']}" for e in tp["exercises"])
    else:
        tp_text = "rest day"
    if tp and tp.get("cardio"):
        tp_text += f"; cardio: {tp['cardio']['type']} {tp['cardio']['minutes']} min"
    prog = progress_summary(user)
    foods_today = [r["name"] for r in get_db().execute(
        "SELECT name FROM food_logs WHERE user_id=? AND log_date=?", (uid, today))]
    sessions_7d = get_db().execute("SELECT COUNT(*) FROM workout_sessions WHERE user_id=? AND created_at>=?",
                                   (uid, (date.today() - timedelta(days=7)).isoformat())).fetchone()[0]
    return {
        "user": user, "health": fitness.health_summary(user), "macros": fitness.macro_targets(user),
        "food_today": food_totals(uid, today), "foods_today": foods_today,
        "water_today": water_total(uid, today), "water_goal": fitness.daily_water_ml(user["weight_kg"]),
        "burned_today": burned_on(uid, today), "today_plan_text": tp_text,
        "streak": workout_streak(uid, p), "sessions_7d": sessions_7d,
        "trend_text": trend_text(prog), "top_errors": top_errors(uid),
    }


@app.route("/chat")
@profile_required
def chat():
    msgs = get_db().execute("SELECT * FROM chat_messages WHERE user_id=? ORDER BY id DESC LIMIT 60",
                            (g.user["id"],)).fetchall()
    return render_template("chat.html", messages=list(reversed(msgs)),
                           ai_enabled=bool(os.environ.get("GEMINI_API_KEY")))


@app.route("/api/chat", methods=["POST"])
@profile_required
def chat_send():
    data = request.get_json(silent=True) or {}
    text = (data.get("message") or "").strip()[:1000]
    if not text:
        return jsonify({"error": "Empty message"}), 400
    uid = g.user["id"]
    db = get_db()
    db.execute("INSERT INTO chat_messages (user_id, role, content, created_at) VALUES (?,?,?,?)",
               (uid, "user", text, now_str()))
    db.commit()
    ctx = chat_context(dict(g.user))
    key = os.environ.get("GEMINI_API_KEY")
    source = "offline"
    note = None
    if key:
        hist = db.execute("SELECT role, content FROM chat_messages WHERE user_id=? ORDER BY id DESC LIMIT 12",
                          (uid,)).fetchall()
        history = [{"role": r["role"], "content": r["content"]} for r in reversed(hist)]
        while history and history[0]["role"] != "user":  # Gemini expects the conversation to start with the user
            history.pop(0)
        try:
            reply = coach_ai.guard_reply(coach_ai.gemini_reply(history, coach_ai.context_text(ctx), key), text)
            source = "gemini"
        except RuntimeError as e:
            app.logger.warning("Gemini failed, using offline coach: %s", e)
            reply = coach_ai.offline_reply(text, ctx)
            note = "AI service unavailable, answered by the offline coach."
    else:
        reply = coach_ai.offline_reply(text, ctx)
    db.execute("INSERT INTO chat_messages (user_id, role, content, source, created_at) VALUES (?,?,?,?,?)",
               (uid, "assistant", reply, source, now_str()))
    db.commit()
    return jsonify({"reply": reply, "source": source, "note": note})


@app.route("/chat/clear", methods=["POST"])
@profile_required
def chat_clear():
    db = get_db()
    db.execute("DELETE FROM chat_messages WHERE user_id=?", (g.user["id"],))
    db.commit()
    return redirect(url_for("chat"))


# ---------------------------------------------------------------- dashboard
@app.route("/dashboard")
@profile_required
def dashboard():
    user = dict(g.user)
    uid = user["id"]
    rows = get_db().execute(
        "SELECT * FROM workout_sessions WHERE user_id = ? ORDER BY created_at", (uid,)
    ).fetchall()
    p = get_plan(user)
    today = date.today()
    training_wd = training_weekdays(p)
    session_dates = {session_date(r) for r in rows}

    total_reps = sum(r["total_reps"] for r in rows)
    correct_reps = sum(r["correct_reps"] for r in rows)
    stats = {
        "sessions": len(rows),
        "total_reps": total_reps,
        "avg_form": round(correct_reps / total_reps * 100) if total_reps else 0,
        "calories": round(sum(r["calories"] for r in rows)),
        "minutes": round(sum(r["duration_sec"] for r in rows) / 60),
        "streak": fitness.compute_streak(session_dates, training_wd, today),
    }

    # Weekly adherence: planned training days this week (Sun-Sat) vs days trained
    week_start = today - timedelta(days=(today.weekday() + 1) % 7)
    week_days = [week_start + timedelta(days=i) for i in range(7)]
    planned = [d for d in week_days if d.weekday() in training_wd]
    done = [d for d in planned if d in session_dates]
    stats["week_planned"] = len(planned)
    stats["week_done"] = len(done)

    # Chart data: last 14 days reps per exercise (only exercises that have data, max 7)
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    per_day = {k: {d: 0 for d in days} for k in fitness.EXERCISES}
    for r in rows:
        d = session_date(r)
        if r["exercise"] in per_day and d in per_day[r["exercise"]]:
            per_day[r["exercise"]][d] += r["total_reps"]
    last = rows[-12:]
    error_totals = {}
    for r in rows:
        for k, v in json.loads(r["errors_json"] or "{}").items():
            error_totals[k] = error_totals.get(k, 0) + v
    split = {fitness.EXERCISES[k]["name"]: sum(r["total_reps"] for r in rows if r["exercise"] == k)
             for k in fitness.EXERCISES}
    charts = {
        "days": [d.strftime("%b %d") for d in days],
        "reps": {fitness.EXERCISES[k]["name"]: list(v.values()) for k, v in per_day.items() if any(v.values())},
        "form_labels": [datetime.strptime(r["created_at"], "%Y-%m-%d %H:%M:%S").strftime("%b %d %H:%M") for r in last],
        "form_scores": [r["form_score"] for r in last],
        "form_ex": [fitness.EXERCISES.get(r["exercise"], {"name": r["exercise"]})["name"] for r in last],
        "split": {k: v for k, v in split.items() if v > 0},
        "errors": sorted(error_totals.items(), key=lambda kv: -kv[1])[:5],
        "exercise_names": [e["name"] for e in fitness.EXERCISES.values()],
    }

    # Daily habits: nutrition, water, weight
    t = today.isoformat()
    macros = fitness.macro_targets(user)
    food = food_totals(uid, t)
    water_goal = fitness.daily_water_ml(user["weight_kg"])
    habits = {
        "kcal": round(food["calories"]), "kcal_target": macros["calories"], "protein": round(food["protein"]),
        "protein_target": macros["protein"], "burned": round(burned_on(uid, t)),
        "water": water_total(uid, t), "water_goal": water_goal,
    }
    prog = progress_summary(g.user)

    today_plan = next((d for d in p["week"] if d["weekday"] == today.weekday()), None)
    return render_template("dashboard.html", user=user, health=fitness.health_summary(user),
                           stats=stats, charts=charts, today_plan=today_plan, habits=habits, prog=prog,
                           week=[{"label": d.strftime("%a")[0], "date": d.day,
                                  "planned": d.weekday() in training_wd,
                                  "done": d in session_dates, "today": d == today} for d in week_days],
                           goals=fitness.GOALS, levels=fitness.LEVELS)


@app.errorhandler(404)
def not_found(_e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=False, host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))
