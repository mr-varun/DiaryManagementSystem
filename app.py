"""
Diary Management System - Flask + SQLite
Run:  pip install flask   then   python app.py   ->  http://127.0.0.1:2005
Default admin:  username = admin   password = admin123
"""
import math
import os
import platform
import re
import secrets
import sqlite3
import uuid
from datetime import date, datetime, timedelta
from functools import wraps
from importlib.metadata import version

from flask import (Flask, Response, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_secret_key():
    """Random key made once per PC and kept in .secret_key (never in git).
    A key that is known to others would let them fake a login cookie."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(BASE_DIR, ".secret_key")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(secrets.token_hex(32))
    with open(path, encoding="utf-8") as fh:
        return fh.read().strip()


app.secret_key = load_secret_key()
app.config.update(
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,      # photo upload limit: 5 MB
    SESSION_COOKIE_HTTPONLY=True,            # JavaScript cannot read the login cookie
    SESSION_COOKIE_SAMESITE="Lax",           # other sites cannot send the cookie with POST
)
DB_PATH = os.path.join(BASE_DIR, "diary.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "images", "uploads")
ALLOWED_IMAGES = {"png", "jpg", "jpeg", "gif", "webp"}
PER_PAGE = 9
PORT = 2005                                   # website: http://127.0.0.1:2005

MOODS = {"Happy": "😊", "Excited": "🤩", "Calm": "😌", "Sad": "😢",
         "Angry": "😠", "Anxious": "😟", "Tired": "😴"}


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    rows = get_db().execute(sql, args).fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    cur = get_db().execute(sql, args)
    get_db().commit()
    return cur.lastrowid


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL,
        security_answer TEXT NOT NULL,
        bio TEXT DEFAULT '',
        status TEXT DEFAULT 'active',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS admins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE);
    CREATE TABLE IF NOT EXISTS diaries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        mood TEXT,
        category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
        entry_date TEXT NOT NULL,
        is_favourite INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS reminders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        description TEXT DEFAULT '',
        event_date TEXT NOT NULL,
        event_time TEXT DEFAULT '',
        is_done INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS activity_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor TEXT NOT NULL,
        action TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    # New columns (added later). ALTER also upgrades an old diary.db without losing data.
    user_cols = {row[1] for row in db.execute("PRAGMA table_info(users)")}
    if "theme" not in user_cols:
        db.execute("ALTER TABLE users ADD COLUMN theme TEXT DEFAULT 'light'")
    diary_cols = {row[1] for row in db.execute("PRAGMA table_info(diaries)")}
    if "image" not in diary_cols:
        db.execute("ALTER TABLE diaries ADD COLUMN image TEXT DEFAULT ''")
    fresh = not db.execute("SELECT 1 FROM admins").fetchone()
    if fresh:
        db.execute("INSERT INTO admins (username, password) VALUES (?, ?)",
                   ("admin", generate_password_hash("admin123")))
    if not db.execute("SELECT 1 FROM categories").fetchone():
        for name in ["Personal", "Work", "Travel", "Study", "Health", "Family"]:
            db.execute("INSERT INTO categories (name) VALUES (?)", (name,))
    if fresh:
        seed_demo_user(db)
    db.commit()
    db.close()


DEMO_EMAIL = "prajwal@demo.com"


def seed_demo_user(db):
    """Demo user Prajwal (password prajwal123) with sample entries. Made only once."""
    if db.execute("SELECT 1 FROM users WHERE email=?", (DEMO_EMAIL,)).fetchone():
        return
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    uid = db.execute("""INSERT INTO users (name, email, password, security_answer, bio, created_at)
                        VALUES (?,?,?,?,?,?)""",
                     ("Prajwal", DEMO_EMAIL, generate_password_hash("prajwal123"),
                      generate_password_hash("dosa"), "Demo account for the project show.",
                      stamp)).lastrowid
    cat = {r[1]: r[0] for r in db.execute("SELECT id, name FROM categories")}
    today = date.today()
    samples = [  # (days ago, title, mood, category, favourite, text)
        (0, "Project demo day", "Excited", "Study", 1,
         "Today I showed my Diary Management System in college. Everyone liked the mood tracker!"),
        (1, "Evening walk", "Calm", "Health", 0,
         "Went for a 30 minute walk after dinner. The weather was cool and quiet."),
        (2, "Lab exam practice", "Anxious", "Study", 0,
         "Practised Flask routes and SQL queries for the lab exam. Still need to revise joins."),
        (4, "Family dinner", "Happy", "Family", 1,
         "Had dinner with the whole family. Mom made my favourite dosa."),
        (6, "Long day", "Tired", "Work", 0,
         "Too many assignments today. Going to sleep early."),
    ]
    for days_ago, title, mood, category, fav, text in samples:
        db.execute("""INSERT INTO diaries (user_id, title, content, mood, category_id, entry_date,
                      is_favourite, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                   (uid, title, text, mood, cat.get(category),
                    (today - timedelta(days=days_ago)).isoformat(), fav, stamp, stamp))
    for days_ahead, title, when in [(0, "Submit project report", "17:00"),
                                     (3, "Lab exam", "10:00"),
                                     (10, "Friend's birthday", "")]:
        db.execute("""INSERT INTO reminders (user_id, title, event_date, event_time)
                      VALUES (?,?,?,?)""",
                   (uid, title, (today + timedelta(days=days_ahead)).isoformat(), when))


def log(actor, action):
    execute("INSERT INTO activity_logs (actor, action, created_at) VALUES (?, ?, ?)",
            (actor, action, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))


# ---------------------------------------------------------------- helpers
def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first.", "warning")
            return redirect(url_for("login"))
        user = query("SELECT status FROM users WHERE id = ?", (session["user_id"],), one=True)
        if not user or user["status"] != "active":
            session.clear()
            flash("Your account is blocked or deleted. Contact admin.", "danger")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "admin_id" not in session:
            flash("Admin login required.", "warning")
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapper


def get_entry(entry_id):
    """Return a diary entry only if it belongs to the logged-in user."""
    entry = query("""SELECT d.*, c.name AS category FROM diaries d
                     LEFT JOIN categories c ON c.id = d.category_id
                     WHERE d.id = ? AND d.user_id = ?""",
                  (entry_id, session["user_id"]), one=True)
    if entry is None:
        abort(404)
    return entry


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def who():
    """Name used in activity logs: the user's email (unique)."""
    return session.get("user_email") or session.get("user_name", "user")


def safe_back(default="index"):
    """Go back to the previous page, but only if it is on this website."""
    ref = request.referrer or ""
    return ref if ref.startswith(request.host_url) else url_for(default)


# ----- checks for values that come from forms
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def valid_email(email):
    return bool(EMAIL_RE.fullmatch(email))


def clean_date(value, default=None):
    """Return the date as YYYY-MM-DD, or default if it is not a real date."""
    try:
        return date.fromisoformat(value or "").isoformat()
    except ValueError:
        return default


def clean_time(value):
    return value if value and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value) else ""


def clean_mood(value):
    return value if value in MOODS else None


def clean_category(value):
    """Return the category id only if that category really exists."""
    if value and str(value).isdigit() and \
            query("SELECT 1 FROM categories WHERE id=?", (int(value),), one=True):
        return int(value)
    return None


# ----- CSRF protection: every POST form must send the token of this session
def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf_token", "")):
            flash("The form expired. Please try again.", "warning")
            return redirect(safe_back())
    return None


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"   # never guess file types
    response.headers["X-Frame-Options"] = "SAMEORIGIN"       # no hiding the site in frames
    return response


IMAGE_SIGNATURES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a")


def save_image(file):
    """Save an uploaded photo in static/images/uploads and return its file name ('' if none)."""
    if not file or not file.filename:
        return ""
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    head = file.stream.read(12)
    file.stream.seek(0)
    real_image = head.startswith(IMAGE_SIGNATURES) or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
    if ext not in ALLOWED_IMAGES or not real_image:
        flash("Photo not saved: only real png, jpg, jpeg, gif or webp images are allowed.", "warning")
        return ""
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    file.save(os.path.join(UPLOAD_DIR, name))
    return name


def remove_image(name):
    if name:
        path = os.path.join(UPLOAD_DIR, os.path.basename(name))
        if os.path.exists(path):
            os.remove(path)


def remove_user_images(uid):
    for row in query("SELECT image FROM diaries WHERE user_id=? AND image<>''", (uid,)):
        remove_image(row["image"])


def writing_streak(uid):
    """Number of days in a row (up to today or yesterday) with at least one entry."""
    days = {r["entry_date"] for r in
            query("SELECT DISTINCT entry_date FROM diaries WHERE user_id=?", (uid,))}
    day = date.today()
    if day.isoformat() not in days:
        day -= timedelta(days=1)
    streak = 0
    while day.isoformat() in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


@app.context_processor
def inject_globals():
    return {"MOODS": MOODS, "today": date.today().isoformat(),
            "user_name": session.get("user_name"), "admin_name": session.get("admin_name"),
            "theme": session.get("theme", "light"), "csrf_token": csrf_token}


# ---------------------------------------------------------------- module 1: register / login
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        confirm = request.form["confirm_password"]
        answer = request.form["security_answer"].strip().lower()
        if not name or not email or not answer or len(password) < 6:
            flash("Fill all fields. Password must be at least 6 characters.", "danger")
        elif not valid_email(email):
            flash("Enter a valid email address.", "danger")
        elif password != confirm:
            flash("Passwords do not match.", "danger")
        elif query("SELECT 1 FROM users WHERE email = ?", (email,), one=True):
            flash("This email is already registered.", "danger")
        else:
            execute("""INSERT INTO users (name, email, password, security_answer, created_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (name, email, generate_password_hash(password),
                     generate_password_hash(answer), now()))
            log(email, "Registered a new account")
            flash("Registration successful. Please login.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        user = query("SELECT * FROM users WHERE email = ?", (email,), one=True)
        if not user or not check_password_hash(user["password"], request.form["password"]):
            flash("Wrong email or password.", "danger")
        elif user["status"] != "active":
            flash("Your account is blocked. Contact admin.", "danger")
        else:
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_email"] = user["email"]
            session["theme"] = user["theme"] or "light"
            log(email, "Logged in")
            flash(f"Welcome back, {user['name']}!", "success")
            todays = query("SELECT title FROM reminders WHERE user_id=? AND event_date=? AND is_done=0",
                           (user["id"], date.today().isoformat()))
            if todays:
                flash("⏰ Today: " + ", ".join(r["title"] for r in todays), "info")
            return redirect(url_for("dashboard"))
    return render_template("login.html", forgot=False)


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        answer = request.form["security_answer"].strip().lower()
        password = request.form["new_password"]
        user = query("SELECT * FROM users WHERE email = ?", (email,), one=True)
        if not user or not check_password_hash(user["security_answer"], answer):
            flash("Email or security answer is wrong.", "danger")
        elif len(password) < 6:
            flash("New password must be at least 6 characters.", "danger")
        else:
            execute("UPDATE users SET password = ? WHERE id = ?",
                    (generate_password_hash(password), user["id"]))
            log(email, "Reset password")
            flash("Password changed. Please login.", "success")
            return redirect(url_for("login"))
    return render_template("login.html", forgot=True)


@app.route("/logout")
def logout():
    if "user_id" in session:
        log(who(), "Logged out")
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------- module 2: dashboard
@app.route("/dashboard")
@login_required
def dashboard():
    uid = session["user_id"]
    month = date.today().strftime("%Y-%m")
    stats = {
        "total": query("SELECT COUNT(*) c FROM diaries WHERE user_id=?", (uid,), one=True)["c"],
        "favourites": query("SELECT COUNT(*) c FROM diaries WHERE user_id=? AND is_favourite=1",
                            (uid,), one=True)["c"],
        "month": query("SELECT COUNT(*) c FROM diaries WHERE user_id=? AND entry_date LIKE ?",
                       (uid, month + "%"), one=True)["c"],
        "reminders": query("SELECT COUNT(*) c FROM reminders WHERE user_id=? AND is_done=0",
                           (uid,), one=True)["c"],
        "streak": writing_streak(uid),
    }
    recent = query("""SELECT d.*, c.name AS category FROM diaries d
                      LEFT JOIN categories c ON c.id = d.category_id
                      WHERE d.user_id=? ORDER BY d.entry_date DESC, d.id DESC LIMIT 4""", (uid,))
    upcoming = query("""SELECT * FROM reminders WHERE user_id=? AND is_done=0 AND event_date>=?
                        ORDER BY event_date, event_time LIMIT 5""", (uid, date.today().isoformat()))
    last_mood = query("SELECT mood FROM diaries WHERE user_id=? AND mood IS NOT NULL AND mood<>'' "
                      "ORDER BY entry_date DESC, id DESC LIMIT 1", (uid,), one=True)
    return render_template("user/dashboard.html", stats=stats, recent=recent,
                           upcoming=upcoming, last_mood=last_mood["mood"] if last_mood else None)


# ---------------------------------------------------------------- module 3: create entry
@app.route("/diary/add", methods=["GET", "POST"])
@login_required
def add_diary():
    if request.method == "POST":
        title = request.form["title"].strip()
        content = request.form["content"].strip()
        if not title or not content:
            flash("Title and content are required.", "danger")
        else:
            execute("""INSERT INTO diaries (user_id, title, content, mood, category_id, entry_date,
                       is_favourite, image, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (session["user_id"], title, content, clean_mood(request.form.get("mood")),
                     clean_category(request.form.get("category_id")),
                     clean_date(request.form.get("entry_date"), date.today().isoformat()),
                     1 if request.form.get("is_favourite") else 0,
                     save_image(request.files.get("image")), now(), now()))
            log(who(), f"Added diary entry '{title}'")
            flash("Diary entry saved.", "success")
            return redirect(url_for("view_diary"))
    categories = query("SELECT * FROM categories ORDER BY name")
    return render_template("user/add_diary.html", categories=categories)


# ---------------------------------------------------------------- module 4 + 6: view, search, filter
@app.route("/diary")
@login_required
def view_diary():
    f = {k: request.args.get(k, "").strip() for k in ("q", "mood", "category", "start", "end", "sort")}
    sql = """SELECT d.*, c.name AS category FROM diaries d
             LEFT JOIN categories c ON c.id = d.category_id WHERE d.user_id = ?"""
    args = [session["user_id"]]
    if f["q"]:
        sql += " AND (d.title LIKE ? OR d.content LIKE ?)"
        args += [f"%{f['q']}%"] * 2
    if f["mood"]:
        sql += " AND d.mood = ?"
        args.append(f["mood"])
    if f["category"]:
        sql += " AND d.category_id = ?"
        args.append(f["category"])
    if f["start"]:
        sql += " AND d.entry_date >= ?"
        args.append(f["start"])
    if f["end"]:
        sql += " AND d.entry_date <= ?"
        args.append(f["end"])
    sql += " ORDER BY d.entry_date ASC, d.id ASC" if f["sort"] == "oldest" \
        else " ORDER BY d.entry_date DESC, d.id DESC"
    all_entries = query(sql, args)
    total = len(all_entries)
    pages = max(1, math.ceil(total / PER_PAGE))
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    entries = all_entries[(page - 1) * PER_PAGE: page * PER_PAGE]
    categories = query("SELECT * FROM categories ORDER BY name")
    filters = {k: v for k, v in f.items() if v}          # keep filters in page links
    return render_template("user/view_diary.html", entries=entries, categories=categories, f=f,
                           total=total, page=page, pages=pages, filters=filters)


@app.route("/diary/<int:entry_id>")
@login_required
def diary_details(entry_id):
    return render_template("user/diary_details.html", entry=get_entry(entry_id))


# ---------------------------------------------------------------- module 5: edit / delete
@app.route("/diary/<int:entry_id>/edit", methods=["GET", "POST"])
@login_required
def edit_diary(entry_id):
    entry = get_entry(entry_id)
    if request.method == "POST":
        title = request.form["title"].strip()
        content = request.form["content"].strip()
        if not title or not content:
            flash("Title and content are required.", "danger")
        else:
            image = entry["image"]
            new_image = save_image(request.files.get("image"))
            if new_image or request.form.get("remove_image"):
                remove_image(image)
                image = new_image
            execute("""UPDATE diaries SET title=?, content=?, mood=?, category_id=?, entry_date=?,
                       is_favourite=?, image=?, updated_at=? WHERE id=? AND user_id=?""",
                    (title, content, clean_mood(request.form.get("mood")),
                     clean_category(request.form.get("category_id")),
                     clean_date(request.form.get("entry_date"), entry["entry_date"]),
                     1 if request.form.get("is_favourite") else 0, image, now(),
                     entry_id, session["user_id"]))
            log(who(), f"Edited diary entry '{title}'")
            flash("Diary entry updated.", "success")
            return redirect(url_for("diary_details", entry_id=entry_id))
    categories = query("SELECT * FROM categories ORDER BY name")
    return render_template("user/edit_diary.html", entry=entry, categories=categories)


@app.route("/diary/<int:entry_id>/delete", methods=["POST"])
@login_required
def delete_diary(entry_id):
    entry = get_entry(entry_id)
    remove_image(entry["image"])
    execute("DELETE FROM diaries WHERE id=? AND user_id=?", (entry_id, session["user_id"]))
    log(who(), f"Deleted diary entry '{entry['title']}'")
    flash("Diary entry deleted.", "success")
    return redirect(url_for("view_diary"))


# ---------------------------------------------------------------- module 8: favourites
@app.route("/diary/<int:entry_id>/favourite", methods=["POST"])
@login_required
def toggle_favourite(entry_id):
    entry = get_entry(entry_id)
    execute("UPDATE diaries SET is_favourite=? WHERE id=? AND user_id=?",
            (0 if entry["is_favourite"] else 1, entry_id, session["user_id"]))
    flash("Removed from favourites." if entry["is_favourite"] else "Added to favourites.", "success")
    return redirect(safe_back("favourites"))


@app.route("/favourites")
@login_required
def favourites():
    entries = query("""SELECT d.*, c.name AS category FROM diaries d
                       LEFT JOIN categories c ON c.id = d.category_id
                       WHERE d.user_id=? AND d.is_favourite=1
                       ORDER BY d.entry_date DESC, d.id DESC""", (session["user_id"],))
    return render_template("user/favourites.html", entries=entries)


# ---------------------------------------------------------------- module 7: mood tracker
@app.route("/mood-tracker")
@login_required
def mood_tracker():
    uid = session["user_id"]
    rows = query("""SELECT mood, COUNT(*) c FROM diaries WHERE user_id=? AND mood IS NOT NULL
                    AND mood<>'' GROUP BY mood""", (uid,))
    counts = {r["mood"]: r["c"] for r in rows}
    total = sum(counts.values())
    stats = [{"mood": m, "emoji": e, "count": counts.get(m, 0),
              "percent": round(counts.get(m, 0) * 100 / total) if total else 0}
             for m, e in MOODS.items()]
    top = max(stats, key=lambda s: s["count"]) if total else None
    history = query("""SELECT id, title, mood, entry_date FROM diaries WHERE user_id=?
                       AND mood IS NOT NULL AND mood<>'' ORDER BY entry_date DESC, id DESC LIMIT 30""",
                    (uid,))
    # Entries per month for the last 6 months
    months, day = [], date.today().replace(day=1)
    for _ in range(6):
        months.insert(0, day.strftime("%Y-%m"))
        day = (day - timedelta(days=1)).replace(day=1)
    rows = query("""SELECT substr(entry_date, 1, 7) AS m, COUNT(*) c FROM diaries
                    WHERE user_id=? GROUP BY m""", (uid,))
    per_month = {r["m"]: r["c"] for r in rows}
    biggest = max([per_month.get(m, 0) for m in months] + [1])
    monthly = [{"month": datetime.strptime(m, "%Y-%m").strftime("%b %Y"),
                "count": per_month.get(m, 0),
                "percent": round(per_month.get(m, 0) * 100 / biggest)} for m in months]
    return render_template("user/mood_tracker.html", stats=stats, total=total, top=top,
                           history=history, monthly=monthly)


# ---------------------------------------------------------------- module 10: events & reminders
@app.route("/reminders", methods=["GET", "POST"])
@login_required
def reminders():
    uid = session["user_id"]
    if request.method == "POST":
        title = request.form["title"].strip()
        event_date = clean_date(request.form.get("event_date"))
        if not title or not event_date:
            flash("Title and a valid date are required.", "danger")
        else:
            execute("""INSERT INTO reminders (user_id, title, description, event_date, event_time)
                       VALUES (?,?,?,?,?)""",
                    (uid, title, request.form.get("description", "").strip(), event_date,
                     clean_time(request.form.get("event_time"))))
            log(who(), f"Added reminder '{title}'")
            flash("Reminder added.", "success")
        return redirect(url_for("reminders"))
    today = date.today().isoformat()
    items = query("""SELECT * FROM reminders WHERE user_id=?
                     ORDER BY is_done, event_date, event_time""", (uid,))
    return render_template("user/reminders.html", items=items, today=today)


@app.route("/reminders/<int:rid>/done", methods=["POST"])
@login_required
def reminder_done(rid):
    execute("UPDATE reminders SET is_done = 1 - is_done WHERE id=? AND user_id=?",
            (rid, session["user_id"]))
    return redirect(url_for("reminders"))


@app.route("/reminders/<int:rid>/delete", methods=["POST"])
@login_required
def reminder_delete(rid):
    execute("DELETE FROM reminders WHERE id=? AND user_id=?", (rid, session["user_id"]))
    flash("Reminder deleted.", "success")
    return redirect(url_for("reminders"))


# ---------------------------------------------------------------- module 9: profile & settings
@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    uid = session["user_id"]
    user = query("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if request.method == "POST":
        action = request.form.get("action")
        if action == "update":
            name = request.form["name"].strip()
            email = request.form["email"].strip().lower()
            other = query("SELECT 1 FROM users WHERE email=? AND id<>?", (email, uid), one=True)
            if not name or not email:
                flash("Name and email are required.", "danger")
            elif not valid_email(email):
                flash("Enter a valid email address.", "danger")
            elif other:
                flash("This email is used by another account.", "danger")
            else:
                execute("UPDATE users SET name=?, email=?, bio=? WHERE id=?",
                        (name, email, request.form.get("bio", "").strip(), uid))
                session["user_name"] = name
                session["user_email"] = email
                flash("Profile updated.", "success")
        elif action == "password":
            new = request.form["new_password"]
            if not check_password_hash(user["password"], request.form["current_password"]):
                flash("Current password is wrong.", "danger")
            elif len(new) < 6 or new != request.form["confirm_password"]:
                flash("New passwords must match and be at least 6 characters.", "danger")
            else:
                execute("UPDATE users SET password=? WHERE id=?", (generate_password_hash(new), uid))
                log(user["email"], "Changed password")
                flash("Password changed.", "success")
        elif action == "settings":
            theme = "dark" if request.form.get("theme") == "dark" else "light"
            execute("UPDATE users SET theme=? WHERE id=?", (theme, uid))
            session["theme"] = theme
            flash("Settings saved.", "success")
        elif action == "delete":
            if check_password_hash(user["password"], request.form["password"]):
                remove_user_images(uid)
                execute("DELETE FROM users WHERE id=?", (uid,))
                log(user["email"], "Deleted own account")
                session.clear()
                flash("Your account has been deleted.", "info")
                return redirect(url_for("index"))
            flash("Password is wrong. Account not deleted.", "danger")
        return redirect(url_for("profile"))
    count = query("SELECT COUNT(*) c FROM diaries WHERE user_id=?", (uid,), one=True)["c"]
    return render_template("user/profile.html", user=user, count=count)


@app.route("/diary/export")
@login_required
def export_diary():
    """Download all of the user's entries as one text file."""
    entries = query("""SELECT d.*, c.name AS category FROM diaries d
                       LEFT JOIN categories c ON c.id = d.category_id
                       WHERE d.user_id=? ORDER BY d.entry_date, d.id""", (session["user_id"],))
    lines = [f"MY DIARY - {session['user_name']}", f"Exported on {now()}", "=" * 50, ""]
    for e in entries:
        lines += [f"Date: {e['entry_date']}   Mood: {e['mood'] or '-'}   "
                  f"Category: {e['category'] or '-'}{'   [Favourite]' if e['is_favourite'] else ''}",
                  f"Title: {e['title']}", "", e["content"], "", "-" * 50, ""]
    log(who(), "Exported diary")
    return Response("\n".join(lines), mimetype="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=my_diary_{date.today()}.txt"})


# ---------------------------------------------------------------- admin role
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        admin = query("SELECT * FROM admins WHERE username=?",
                      (request.form["username"].strip(),), one=True)
        if admin and check_password_hash(admin["password"], request.form["password"]):
            session.clear()
            session["admin_id"] = admin["id"]
            session["admin_name"] = admin["username"]
            log("admin:" + admin["username"], "Admin logged in")
            return redirect(url_for("admin_dashboard"))
        flash("Wrong admin username or password.", "danger")
    return render_template("admin/admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    flash("Admin logged out.", "info")
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    def count(sql):
        return query(sql, one=True)["c"]
    stats = {
        "users": count("SELECT COUNT(*) c FROM users"),
        "active": count("SELECT COUNT(*) c FROM users WHERE status='active'"),
        "blocked": count("SELECT COUNT(*) c FROM users WHERE status='blocked'"),
        "entries": count("SELECT COUNT(*) c FROM diaries"),
        "categories": count("SELECT COUNT(*) c FROM categories"),
        "reminders": count("SELECT COUNT(*) c FROM reminders"),
    }
    new_users = query("SELECT * FROM users ORDER BY id DESC LIMIT 5")
    logs = query("SELECT * FROM activity_logs ORDER BY id DESC LIMIT 8")
    moods = query("""SELECT mood, COUNT(*) c FROM diaries WHERE mood IS NOT NULL AND mood<>''
                     GROUP BY mood ORDER BY c DESC""")
    return render_template("admin/admin_dashboard.html", stats=stats, new_users=new_users,
                           logs=logs, moods=moods)


@app.route("/admin/password", methods=["POST"])
@admin_required
def admin_password():
    admin = query("SELECT * FROM admins WHERE id=?", (session["admin_id"],), one=True)
    new = request.form.get("new_password", "")
    if not admin or not check_password_hash(admin["password"], request.form.get("current_password", "")):
        flash("Current admin password is wrong.", "danger")
    elif len(new) < 6 or new != request.form.get("confirm_password"):
        flash("New passwords must match and be at least 6 characters.", "danger")
    else:
        execute("UPDATE admins SET password=? WHERE id=?", (generate_password_hash(new), admin["id"]))
        log("admin:" + admin["username"], "Changed admin password")
        flash("Admin password changed.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/users")
@admin_required
def manage_users():
    q = request.args.get("q", "").strip()
    users = query("""SELECT u.*, (SELECT COUNT(*) FROM diaries d WHERE d.user_id = u.id) AS entries
                     FROM users u WHERE u.name LIKE ? OR u.email LIKE ? ORDER BY u.id DESC""",
                  (f"%{q}%", f"%{q}%"))
    selected = None
    sel_id = request.args.get("id", type=int)
    if sel_id:
        selected = query("SELECT * FROM users WHERE id=?", (sel_id,), one=True)
        if selected:
            selected = dict(selected)
            for key, sql in {"entries": "SELECT COUNT(*) c FROM diaries WHERE user_id=?",
                             "favourites": "SELECT COUNT(*) c FROM diaries WHERE user_id=? AND is_favourite=1",
                             "reminders": "SELECT COUNT(*) c FROM reminders WHERE user_id=?"}.items():
                selected[key] = query(sql, (sel_id,), one=True)["c"]
            last = query("SELECT entry_date FROM diaries WHERE user_id=? ORDER BY entry_date DESC LIMIT 1",
                         (sel_id,), one=True)
            selected["last_entry"] = last["entry_date"] if last else "-"
    return render_template("admin/manage_users.html", users=users, selected=selected, q=q)


@app.route("/admin/users/<int:uid>/<action>", methods=["POST"])
@admin_required
def user_action(uid, action):
    user = query("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if user is None:
        abort(404)
    if action == "block":
        execute("UPDATE users SET status='blocked' WHERE id=?", (uid,))
        flash(f"{user['name']} is blocked.", "warning")
    elif action == "activate":
        execute("UPDATE users SET status='active' WHERE id=?", (uid,))
        flash(f"{user['name']} is active again.", "success")
    elif action == "delete":
        remove_user_images(uid)
        execute("DELETE FROM users WHERE id=?", (uid,))
        flash(f"{user['name']} and all their data are deleted.", "success")
    else:
        abort(400)
    log("admin:" + session["admin_name"], f"{action.title()} user {user['email']}")
    return redirect(url_for("manage_users"))


@app.route("/admin/categories", methods=["GET", "POST"])
@admin_required
def manage_categories():
    if request.method == "POST":
        name = request.form["name"].strip()
        cid = request.form.get("id")
        if not name:
            flash("Category name is required.", "danger")
        elif query("SELECT 1 FROM categories WHERE name=? AND id<>?", (name, cid or 0), one=True):
            flash("This category already exists.", "danger")
        elif cid:
            execute("UPDATE categories SET name=? WHERE id=?", (name, cid))
            log("admin:" + session["admin_name"], f"Renamed category to '{name}'")
            flash("Category updated.", "success")
        else:
            execute("INSERT INTO categories (name) VALUES (?)", (name,))
            log("admin:" + session["admin_name"], f"Added category '{name}'")
            flash("Category added.", "success")
        return redirect(url_for("manage_categories"))
    categories = query("""SELECT c.*, (SELECT COUNT(*) FROM diaries d WHERE d.category_id=c.id) AS used
                          FROM categories c ORDER BY c.name""")
    return render_template("admin/manage_categories.html", categories=categories)


@app.route("/admin/categories/<int:cid>/delete", methods=["POST"])
@admin_required
def delete_category(cid):
    cat = query("SELECT * FROM categories WHERE id=?", (cid,), one=True)
    if cat:
        execute("DELETE FROM categories WHERE id=?", (cid,))
        log("admin:" + session["admin_name"], f"Deleted category '{cat['name']}'")
        flash("Category deleted. Its entries now have no category.", "success")
    return redirect(url_for("manage_categories"))


@app.route("/admin/logs")
@admin_required
def activity_logs():
    q = request.args.get("q", "").strip()
    logs = query("""SELECT * FROM activity_logs WHERE actor LIKE ? OR action LIKE ?
                    ORDER BY id DESC LIMIT 300""", (f"%{q}%", f"%{q}%"))
    photos = os.listdir(UPLOAD_DIR) if os.path.isdir(UPLOAD_DIR) else []
    info = {
        "Database size": f"{os.path.getsize(DB_PATH) / 1024:.1f} KB",
        "Uploaded photos": f"{len(photos)} files, "
                           f"{sum(os.path.getsize(os.path.join(UPLOAD_DIR, p)) for p in photos) / 1024:.1f} KB",
        "Total log records": query("SELECT COUNT(*) c FROM activity_logs", one=True)["c"],
        "Logins today": query("SELECT COUNT(*) c FROM activity_logs WHERE action='Logged in' "
                              "AND created_at LIKE ?", (date.today().isoformat() + "%",), one=True)["c"],
        "Python / Flask": f"{platform.python_version()} / {version('flask')}",
        "Server time": now(),
    }
    return render_template("admin/activity_logs.html", logs=logs, q=q, info=info)


@app.route("/admin/logs/clear", methods=["POST"])
@admin_required
def clear_logs():
    execute("DELETE FROM activity_logs")
    log("admin:" + session["admin_name"], "Cleared activity logs")
    flash("Activity logs cleared.", "success")
    return redirect(url_for("activity_logs"))


@app.route("/favicon.ico")
def favicon():
    # Browsers ask for /favicon.ico on their own; answer with the SVG icon
    # (otherwise the 404 handler would show "Page not found" on the next page).
    return app.send_static_file("images/favicon.svg")


@app.errorhandler(413)
def too_large(_e):
    flash("Photo is too big. Maximum size is 5 MB.", "danger")
    return redirect(safe_back("dashboard"))


@app.errorhandler(404)
def not_found(_e):
    if request.path.startswith("/static/"):      # missing image/css: no message on the next page
        return "Not found", 404
    flash("Page not found.", "warning")
    return redirect(url_for("index"))


init_db()

if __name__ == "__main__":
    app.run(port=PORT, debug=True)
