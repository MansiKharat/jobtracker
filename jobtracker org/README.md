# ApplyTrack — Job & Internship Tracker

A full-stack web app for students and freshers to track job/internship applications.

## Stack
- **Frontend**: HTML5, CSS3, Vanilla JS
- **Backend**: Python 3 + Flask
- **Database**: SQLite (auto-created on first run)

## Setup & Run

```bash
# 1. Create a virtual environment (recommended)
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run the app
python app.py
```

Then open your browser at: **http://localhost:5000**

## Features
- ✅ Add / Edit / Delete applications
- ✅ Track status: Applied → Screening → Interview → Offer → Accepted
- ✅ Filter by status and type (Job / Internship / Freelance)
- ✅ Search by company or role
- ✅ Priority flags (High / Medium / Low)
- ✅ Dashboard with pipeline visualization
- ✅ Reminders — set due-date alerts per application
- ✅ Grid and List view toggle
- ✅ Persistent SQLite database
- ✅ Responsive mobile-friendly UI

## Project Structure
```
jobtracker/
├── app.py              ← Flask backend + REST API
├── requirements.txt
├── tracker.db          ← auto-created SQLite DB
├── templates/
│   └── index.html      ← Single-page HTML
└── static/
    ├── css/style.css
    └── js/app.js
```
