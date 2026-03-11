Budgetanalysis - Simple budget tracker built with Django and Python

This Django app provides:

- CSV upload of account transactions (columns: Datum;Text;Typ;Belopp;Saldo)
- Manual entry of income/expenses
- AI-powered automatic labeling using Google Gemini (requires GEMINI_API_KEY)
- Labels for categorization
- Savings goals
- Dashboard with charts (Chart.js)

Quick start (run these in the project root):

1. python -m venv .venv
2. source .venv/bin/activate
3. pip install -r requirements.txt  # if you have requirements
4. python manage.py makemigrations tracker
5. python manage.py migrate
6. export GEMINI_API_KEY="your-gemini-api-key-here"  # Get from https://ai.google.dev/
7. python manage.py runserver

Then open http://127.0.0.1:8000/ and upload your CSV at /upload/ or the homepage.

Notes:
- The CSV parser tries to handle the Swedish formatted numbers and the provided file structure.
- The app stores data in SQLite (db.sqlite3).
- I didn't add user authentication; data is global.
- AI labeling requires GEMINI_API_KEY environment variable to be set.
