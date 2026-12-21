import os, secrets
from datetime import date, timedelta
from functools import wraps
import pymysql
from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
import features
import ml

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
DB = dict(host=os.getenv("DB_HOST", "localhost"), user=os.getenv("DB_USER", "root"),
          password=os.getenv("DB_PASSWORD", ""), autocommit=True, cursorclass=pymysql.cursors.DictCursor)
NAME = "study_analyzer"


def q(sql, args=(), db=NAME):
    con = pymysql.connect(database=db, **DB)
    try:
        with con.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall()
    finally:
        con.close()


def init_db():
    q(f"CREATE DATABASE IF NOT EXISTS {NAME}", db=None)
    with open("schema.sql") as f:
        for stmt in f.read().split(";"):
            if stmt.strip():
                q(stmt)


@app.before_request
def csrf():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)


def login_required(view):
    @wraps(view)
    def wrapped(*a, **k):
        return view(*a, **k) if "uid" in session else redirect(url_for("login"))
    return wrapped


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        try:
            prev = float(f["previous_score"])
            if not 0 <= prev <= 100 or len(f["password"]) < 6:
                raise ValueError
            q("INSERT INTO students(name,roll_no,password,previous_score) VALUES(%s,%s,%s,%s)",
              (f["name"], f["roll_no"], generate_password_hash(f["password"]), prev))
            flash("Account created. Log in.")
            return redirect(url_for("login"))
        except ValueError:
            flash("Use a score from 0 to 100 and a password of 6+ characters.")
        except pymysql.err.IntegrityError:
            flash("That roll number is already registered.")
    return render_template("auth.html", register=True)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        rows = q("SELECT * FROM students WHERE roll_no=%s", (request.form["roll_no"],))
        if rows and check_password_hash(rows[0]["password"], request.form["password"]):
            session.clear()
            session["uid"] = rows[0]["id"]
            return redirect(url_for("dashboard"))
        flash("Wrong roll number or password.")
    return render_template("auth.html", register=False)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    uid = session["uid"]
    user = q("SELECT * FROM students WHERE id=%s", (uid,))[0]
    since = date.today() - timedelta(days=13)
    logs = q("SELECT day, SUM(hours) h FROM study_logs WHERE student_id=%s AND day BETWEEN %s AND %s GROUP BY day",
             (uid, since, date.today()))
    by_day = {r["day"]: float(r["h"]) for r in logs}
    days = [since + timedelta(i) for i in range(14)]
    hours = [by_day.get(d, 0) for d in days]
    att = q("SELECT subject, ROUND(AVG(present)*100,1) pct, COUNT(*) n, SUM(present) p FROM attendance WHERE student_id=%s GROUP BY subject", (uid,))
    tasks = q("SELECT * FROM assignments WHERE student_id=%s ORDER BY done, due", (uid,))
    stats = score = None
    tips = []
    if logs and att and tasks:
        stats = dict(study_hours=round(sum(hours) / 14, 2),
                     attendance=round(float(sum(a["p"] for a in att)) * 100 / sum(a["n"] for a in att), 1),
                     assignments=round(sum(t["done"] for t in tasks) * 100 / len(tasks), 1),
                     consistency=round(len(by_day) * 100 / 14, 1),
                     previous_score=user["previous_score"])
        score, tips = ml.predict(stats), ml.recommend(stats)
    return render_template("dashboard.html", user=user, stats=stats, score=score, tips=tips, att=att,
                           tasks=tasks, labels=[d.strftime("%d %b") for d in days], hours=hours,
                           today=date.today(), metrics=ml.METRICS)


@app.post("/add/<kind>")
@login_required
def add(kind):
    f, uid = request.form, session["uid"]
    try:
        if kind == "study":
            h, day = float(f["hours"]), date.fromisoformat(f["day"])
            if not 0 < h <= 16 or day > date.today():
                raise ValueError
            q("INSERT INTO study_logs(student_id,day,subject,hours) VALUES(%s,%s,%s,%s)", (uid, day, f["subject"], h))
        elif kind == "attendance":
            q("REPLACE INTO attendance(student_id,day,subject,present) VALUES(%s,%s,%s,%s)",
              (uid, date.fromisoformat(f["day"]), f["subject"].strip(), f["present"] == "1"))
        elif kind == "assignment":
            q("INSERT INTO assignments(student_id,title,due) VALUES(%s,%s,%s)", (uid, f["title"], date.fromisoformat(f["due"])))
        else:
            abort(404)
    except ValueError:
        flash("Check the date and hours. Hours must be above 0 and at most 16.")
    return redirect(url_for("dashboard"))


@app.post("/toggle/<int:tid>")
@login_required
def toggle(tid):
    q("UPDATE assignments SET done=1-done WHERE id=%s AND student_id=%s", (tid, session["uid"]))
    return redirect(url_for("dashboard"))


features.register(app, q, login_required)


if __name__ == "__main__":
    init_db()
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
