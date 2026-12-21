import csv, io, os
from datetime import date, timedelta
from flask import Response, abort, flash, redirect, render_template, request, session
import ml


def register(app, q, login_required):
    def stats_for(uid):
        since = date.today() - timedelta(days=13)
        s = q("SELECT COALESCE(SUM(hours),0) h, COUNT(DISTINCT day) d FROM study_logs WHERE student_id=%s AND day BETWEEN %s AND %s", (uid, since, date.today()))[0]
        a = q("SELECT AVG(present)*100 p FROM attendance WHERE student_id=%s", (uid,))[0]["p"]
        t = q("SELECT AVG(done)*100 p FROM assignments WHERE student_id=%s", (uid,))[0]["p"]
        if not s["d"] or a is None or t is None:
            return None
        prev = q("SELECT previous_score p FROM students WHERE id=%s", (uid,))[0]["p"]
        return dict(study_hours=round(float(s["h"]) / 14, 2), attendance=round(float(a), 1),
                    assignments=round(float(t), 1), consistency=round(s["d"] * 100 / 14, 1), previous_score=prev)

    @app.route("/subjects")
    @login_required
    def subjects():
        uid = session["uid"]
        hrs = {r["subject"]: float(r["h"]) for r in q("SELECT subject, SUM(hours) h FROM study_logs WHERE student_id=%s GROUP BY subject", (uid,))}
        att = {r["subject"]: r for r in q("SELECT subject, SUM(present) p, COUNT(*) n FROM attendance WHERE student_id=%s GROUP BY subject", (uid,))}
        rows = []
        for name in sorted(set(hrs) | set(att)):
            p, n = (int(att[name]["p"]), att[name]["n"]) if name in att else (0, 0)
            # smallest number of straight classes needed to reach 75%
            rows.append(dict(name=name, hours=hrs.get(name, 0), pct=round(p * 100 / n, 1) if n else None, need=max(0, 3 * n - 4 * p)))
        return render_template("subjects.html", rows=rows)

    @app.route("/planner", methods=["GET", "POST"])
    @login_required
    def planner():
        uid = session["uid"]
        if request.method == "POST":
            f = request.form
            try:
                day, level = date.fromisoformat(f["exam_date"]), int(f["difficulty"])
                if day <= date.today() or level not in (1, 2, 3):
                    raise ValueError
                q("INSERT INTO exams(student_id,subject,exam_date,difficulty) VALUES(%s,%s,%s,%s)", (uid, f["subject"], day, level))
            except ValueError:
                flash("Choose a future exam date.")
            return redirect("/planner")
        exams = q("SELECT * FROM exams WHERE student_id=%s AND exam_date>%s ORDER BY exam_date", (uid, date.today()))
        hours = min(max(request.args.get("hours", 3, type=int), 1), 12)
        plan = []
        given = {e["id"]: 0 for e in exams}
        for i in range(7):
            day = date.today() + timedelta(i)
            open_ = [e for e in exams if e["exam_date"] > day]
            slots = {}
            for _ in range(hours if open_ else 0):
                # harder and nearer exams get more hours
                e = max(open_, key=lambda x: x["difficulty"] / (x["exam_date"] - day).days / (1 + given[x["id"]]))
                given[e["id"]] += 1
                slots[e["subject"]] = slots.get(e["subject"], 0) + 1
            plan.append((day.strftime("%a %d %b"), slots))
        return render_template("planner.html", exams=exams, plan=plan, hours=hours, today=date.today())

    @app.route("/focus")
    @login_required
    def focus():
        rows = q("SELECT subject, hours FROM study_logs WHERE student_id=%s AND day=%s", (session["uid"], date.today()))
        return render_template("focus.html", rows=rows, total=round(sum(r["hours"] for r in rows), 2), today=date.today())

    @app.route("/export")
    @login_required
    def export():
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["date", "subject", "hours"])
        for r in q("SELECT day,subject,hours FROM study_logs WHERE student_id=%s ORDER BY day", (session["uid"],)):
            sub = r["subject"] or ""
            w.writerow([r["day"], "'" + sub if sub[:1] in "=+-@" else sub, r["hours"]])
        return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=study_report.csv"})
