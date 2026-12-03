import os, sqlite3, secrets, io
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors

ROOT = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(ROOT, "police_bharti.db")
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1")

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL, phone TEXT NOT NULL,
            password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'candidate',
            created_at TEXT NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS applications(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER UNIQUE NOT NULL,
            dob TEXT NOT NULL, address TEXT NOT NULL, education TEXT NOT NULL,
            post TEXT NOT NULL, created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id))""")
        email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("ADMIN_PASSWORD", "")
        if email and password and not con.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
            con.execute("INSERT INTO users(full_name,email,phone,password_hash,role,created_at) VALUES(?,?,?,?,?,?)",
                        ("Portal Admin", email, "-", generate_password_hash(password), "admin", now()))

def now():
    return datetime.now().strftime("%d-%m-%Y %H:%M")

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("कृपया आधी Login करा.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def admin_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapped

@app.after_request
def headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return resp

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = {k: request.form.get(k, "").strip() for k in
             ["full_name", "email", "phone", "dob", "address", "education", "post"]}
        password = request.form.get("password", "")
        if not all(f.values()):
            flash("कृपया सर्व आवश्यक माहिती भरा.", "danger")
        elif len(password) < 8:
            flash("Password किमान 8 अक्षरांचा असावा.", "danger")
        elif not f["phone"].isdigit() or len(f["phone"]) != 10:
            flash("10 अंकी मोबाईल नंबर टाका.", "danger")
        else:
            try:
                with db() as con:
                    cur = con.execute("INSERT INTO users(full_name,email,phone,password_hash,role,created_at) VALUES(?,?,?,?,?,?)",
                                      (f["full_name"], f["email"].lower(), f["phone"],
                                       generate_password_hash(password), "candidate", now()))
                    con.execute("INSERT INTO applications(user_id,dob,address,education,post,created_at) VALUES(?,?,?,?,?,?)",
                                (cur.lastrowid, f["dob"], f["address"], f["education"], f["post"], now()))
                flash("नोंदणी यशस्वी! आता Login करा.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("हा ई-मेल आधीच नोंदणीकृत आहे.", "danger")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.update(user_id=user["id"], name=user["full_name"], role=user["role"])
            return redirect(url_for("admin") if user["role"] == "admin" else url_for("dashboard"))
        flash("ई-मेल किंवा Password चुकीचा आहे.", "danger")
    return render_template("login.html")

@app.route("/dashboard")
@login_required
def dashboard():
    with db() as con:
        user = con.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        application = con.execute("SELECT * FROM applications WHERE user_id=?", (session["user_id"],)).fetchone()
    return render_template("dashboard.html", user=user, application=application)

@app.route("/receipt.pdf")
@login_required
def receipt_pdf():
    with db() as con:
        user = con.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        a = con.execute("SELECT * FROM applications WHERE user_id=?", (session["user_id"],)).fetchone()
    if not a:
        abort(404)
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    w, h = A4
    pdf.setFillColor(colors.HexColor("#183bce"))
    pdf.rect(0, h-125, w, 125, fill=1, stroke=0)
    pdf.setFillColor(colors.white)
    pdf.setFont("Helvetica-Bold", 19)
    pdf.drawString(48, h-58, "POLICE BHARTI - DEMO PORTAL")
    pdf.setFont("Helvetica", 10)
    pdf.drawString(48, h-80, "CANDIDATE REGISTRATION RECEIPT")
    pdf.setFillColor(colors.HexColor("#17243b"))
    pdf.setFont("Helvetica-Bold", 17)
    pdf.drawString(48, h-170, "Registration Acknowledgement")
    pdf.setFont("Helvetica", 11)
    pdf.drawString(48, h-200, "Registration ID: PB-%05d" % user["id"])
    fields = [
        ("Full Name", user["full_name"]), ("Email", user["email"]),
        ("Mobile", user["phone"]), ("Date of Birth", a["dob"]),
        ("Education", a["education"]), ("Post Preference", a["post"]),
        ("Address", a["address"]), ("Registration Date", a["created_at"])
    ]
    y = h-245
    for label, value in fields:
        pdf.setFillColor(colors.HexColor("#6b778c"))
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(52, y, label.upper())
        pdf.setFillColor(colors.HexColor("#17243b"))
        pdf.setFont("Helvetica", 11)
        # Keep each value on one line and truncate very long fields for a simple demo receipt.
        pdf.drawString(52, y-17, str(value)[:95])
        y -= 52
        if y < 115:
            pdf.showPage()
            y = h-70
    pdf.setFillColor(colors.HexColor("#fff3d7"))
    pdf.roundRect(45, 42, w-90, 58, 8, fill=1, stroke=0)
    pdf.setFillColor(colors.HexColor("#6e5316"))
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawString(56, 82, "IMPORTANT: DEMO RECEIPT ONLY")
    pdf.setFont("Helvetica", 8)
    pdf.drawString(56, 66, "Not an official Maharashtra Government / Police receipt, admit card, or eligibility certificate.")
    pdf.save()
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name=f"PB-{user['id']:05d}-receipt.pdf",
                     mimetype="application/pdf")

@app.route("/admin")
@admin_required
def admin():
    with db() as con:
        rows = con.execute("""SELECT u.id,u.full_name,u.email,u.phone,u.created_at,
            a.education,a.post FROM users u JOIN applications a ON a.user_id=u.id
            ORDER BY u.id DESC""").fetchall()
    return render_template("admin.html", rows=rows)

@app.route("/logout")
def logout():
    session.clear()
    flash("तुम्ही Logout झाला आहात.", "success")
    return redirect(url_for("home"))

@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, message="या पेजसाठी Admin अधिकार आवश्यक आहेत."), 403

@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="मागितलेले पेज सापडले नाही."), 404

init_db()
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
