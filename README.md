# Student Study Pattern & Academic Performance Analyzer

## Run (Python 3.10+, MySQL 8 running)
    python -m venv venv
    venv\Scripts\activate          (Linux/Mac: source venv/bin/activate)
    pip install -r requirements.txt
    set DB_PASSWORD=yourpassword   (PowerShell: $env:DB_PASSWORD="nikith123" ; Linux/Mac: export)
    python app.py
Open http://127.0.0.1:5000. The database and tables are created automatically.

## Real data
Put a CSV at data/students.csv with columns:
study_hours, attendance, assignments, consistency, previous_score, final_score
Without it the model uses synthetic data, so its accuracy figures do NOT reflect real students.

## Structure
app.py (routes), ml.py (model and recommendations), schema.sql, templates/, static/
