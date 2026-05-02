from flask import Flask, render_template, request, jsonify, session, redirect, url_for, send_file
from datetime import datetime, date
import sqlite3, os, hashlib, re, csv, io, json
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'applytrack-super-secret-2025-change-in-prod'
DB_PATH      = os.path.join(os.path.dirname(__file__), 'tracker.db')
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'static', 'uploads')
ALLOWED_EXT  = {'pdf', 'doc', 'docx', 'png', 'jpg', 'jpeg'}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ── Email config (user configures in Settings) ────────────────────
# Uses Gmail SMTP by default; user sets their own credentials via /api/settings
SMTP_HOST = 'smtp.gmail.com'
SMTP_PORT = 587

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = OFF")
    return conn

def col_exists(conn, table, col):
    return any(r[1] == col for r in conn.execute(f"PRAGMA table_info({table})").fetchall())

def table_exists(conn, table):
    return conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()[0] > 0

def init_db():
    conn = get_db()

    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL,
        smtp_email TEXT, smtp_password TEXT,
        email_reminders INTEGER DEFAULT 1,
        created_at TEXT DEFAULT (datetime('now'))
    )""")

    conn.execute("""CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL DEFAULT 0,
        company TEXT NOT NULL, role TEXT NOT NULL,
        type TEXT NOT NULL DEFAULT 'Job',
        location TEXT, salary TEXT, url TEXT,
        status TEXT NOT NULL DEFAULT 'Applied',
        priority TEXT NOT NULL DEFAULT 'Medium',
        applied_on TEXT, deadline TEXT, notes TEXT,
        tags TEXT DEFAULT '[]',
        resume_path TEXT,
        created_at TEXT, updated_at TEXT
    )""")

    conn.execute("""CREATE TABLE IF NOT EXISTS reminders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL DEFAULT 0,
        app_id INTEGER, title TEXT NOT NULL,
        remind_on TEXT NOT NULL, done INTEGER DEFAULT 0,
        email_sent INTEGER DEFAULT 0,
        created_at TEXT
    )""")

    # Migrations
    for col, defn in [
        ('user_id','INTEGER NOT NULL DEFAULT 0'), ('location','TEXT'),
        ('salary','TEXT'), ('url','TEXT'), ('deadline','TEXT'),
        ('notes','TEXT'), ('tags',"TEXT DEFAULT '[]'"), ('resume_path','TEXT'),
    ]:
        if not col_exists(conn, 'applications', col):
            conn.execute(f"ALTER TABLE applications ADD COLUMN {col} {defn}")

    for col, defn in [
        ('user_id','INTEGER NOT NULL DEFAULT 0'), ('app_id','INTEGER'),
        ('email_sent','INTEGER DEFAULT 0'),
    ]:
        if not col_exists(conn, 'reminders', col):
            conn.execute(f"ALTER TABLE reminders ADD COLUMN {col} {defn}")

    for col, defn in [
        ('smtp_email','TEXT'), ('smtp_password','TEXT'),
        ('email_reminders','INTEGER DEFAULT 1'),
    ]:
        if not col_exists(conn, 'users', col):
            conn.execute(f"ALTER TABLE users ADD COLUMN {col} {defn}")

    conn.commit()
    conn.close()
    print("[db] Database ready ✓")

init_db()

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def require_login():
    if not session.get('user_id'):
        return jsonify({'error': 'Unauthorized'}), 401
    return None

def row_to_dict(row):
    d = dict(row)
    if 'tags' in d and d['tags']:
        try: d['tags'] = json.loads(d['tags'])
        except: d['tags'] = []
    return d

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXT

# ── Pages ──────────────────────────────────────────────────────────
@app.route('/')
def index():
    if not session.get('user_id'): return redirect(url_for('login_page'))
    return render_template('index.html')

@app.route('/login')
def login_page():
    if session.get('user_id'): return redirect(url_for('index'))
    return render_template('auth.html', mode='login')

@app.route('/signup')
def signup_page():
    if session.get('user_id'): return redirect(url_for('index'))
    return render_template('auth.html', mode='signup')

# ── Auth ───────────────────────────────────────────────────────────
@app.route('/api/auth/signup', methods=['POST'])
def signup():
    data  = request.json or {}
    name  = (data.get('name') or '').strip()
    email = (data.get('email') or '').strip().lower()
    pw    = data.get('password') or ''
    if not name or not email or not pw:
        return jsonify({'error': 'All fields are required'}), 400
    if not re.match(r'^[^@]+@[^@]+\.[^@]+$', email):
        return jsonify({'error': 'Invalid email address'}), 400
    if len(pw) < 6:
        return jsonify({'error': 'Password must be at least 6 characters'}), 400
    conn = get_db()
    if conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
        conn.close(); return jsonify({'error': 'Email already registered'}), 409
    cur = conn.execute("INSERT INTO users (name,email,password) VALUES (?,?,?)", (name,email,hash_pw(pw)))
    conn.commit(); uid = cur.lastrowid; conn.close()
    session['user_id'] = uid; session['user_name'] = name; session['user_email'] = email
    return jsonify({'ok': True, 'name': name}), 201

@app.route('/api/auth/login', methods=['POST'])
def login():
    data  = request.json or {}
    email = (data.get('email') or '').strip().lower()
    pw    = data.get('password') or ''
    conn  = get_db()
    row   = conn.execute("SELECT * FROM users WHERE email=? AND password=?", (email, hash_pw(pw))).fetchone()
    conn.close()
    if not row: return jsonify({'error': 'Invalid email or password'}), 401
    session['user_id'] = row['id']; session['user_name'] = row['name']; session['user_email'] = row['email']
    return jsonify({'ok': True, 'name': row['name']})

@app.route('/api/auth/logout', methods=['POST'])
def logout():
    session.clear(); return jsonify({'ok': True})

@app.route('/api/auth/me')
def me():
    uid = session.get('user_id')
    if not uid: return jsonify({'error': 'Not logged in'}), 401
    return jsonify({'id': uid, 'name': session.get('user_name'), 'email': session.get('user_email')})

# ── Settings ───────────────────────────────────────────────────────
@app.route('/api/settings', methods=['GET'])
def get_settings():
    err = require_login()
    if err: return err
    conn = get_db()
    row  = conn.execute("SELECT name, email, smtp_email, email_reminders FROM users WHERE id=?",
                        (session['user_id'],)).fetchone()
    conn.close()
    return jsonify(row_to_dict(row))

@app.route('/api/settings', methods=['PUT'])
def update_settings():
    err = require_login()
    if err: return err
    data = request.json or {}
    conn = get_db()
    # Update name if provided
    if data.get('name'):
        conn.execute("UPDATE users SET name=? WHERE id=?", (data['name'], session['user_id']))
        session['user_name'] = data['name']
    # Update password
    if data.get('new_password'):
        if len(data['new_password']) < 6:
            conn.close(); return jsonify({'error': 'Password must be at least 6 characters'}), 400
        conn.execute("UPDATE users SET password=? WHERE id=?",
                     (hash_pw(data['new_password']), session['user_id']))
    # Update email settings
    if 'smtp_email' in data:
        conn.execute("UPDATE users SET smtp_email=?, smtp_password=?, email_reminders=? WHERE id=?",
                     (data.get('smtp_email'), data.get('smtp_password'),
                      1 if data.get('email_reminders') else 0, session['user_id']))
    conn.commit(); conn.close()
    return jsonify({'ok': True})

# ── Applications CRUD ──────────────────────────────────────────────
@app.route('/api/applications', methods=['GET'])
def get_applications():
    err = require_login()
    if err: return err
    uid = session['user_id']
    conn = get_db()
    status = request.args.get('status','')
    typ    = request.args.get('type','')
    q      = request.args.get('q','')
    tag    = request.args.get('tag','')
    query  = "SELECT * FROM applications WHERE user_id=?"
    params = [uid]
    if status: query += " AND status=?";                          params.append(status)
    if typ:    query += " AND type=?";                            params.append(typ)
    if q:      query += " AND (company LIKE ? OR role LIKE ?)";   params += [f'%{q}%',f'%{q}%']
    if tag:    query += " AND tags LIKE ?";                       params.append(f'%"{tag}"%')
    query += " ORDER BY updated_at DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return jsonify([row_to_dict(r) for r in rows])

@app.route('/api/applications', methods=['POST'])
def create_application():
    err = require_login()
    if err: return err
    uid  = session['user_id']
    data = request.json or {}
    now  = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    tags = json.dumps(data.get('tags', []))
    conn = get_db()
    try:
        cur = conn.execute("""
            INSERT INTO applications
                (user_id,company,role,type,location,salary,url,status,priority,
                 applied_on,deadline,notes,tags,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (uid, data.get('company',''), data.get('role',''), data.get('type','Job'),
              data.get('location',''), data.get('salary',''), data.get('url',''),
              data.get('status','Applied'), data.get('priority','Medium'),
              data.get('applied_on',''), data.get('deadline',''), data.get('notes',''),
              tags, now, now))
        conn.commit()
        row = conn.execute("SELECT * FROM applications WHERE id=?", (cur.lastrowid,)).fetchone()
        conn.close()
        return jsonify(row_to_dict(row)), 201
    except Exception as e:
        conn.close(); print(f"[error] {e}"); return jsonify({'error': str(e)}), 500

@app.route('/api/applications/<int:app_id>', methods=['GET'])
def get_application(app_id):
    err = require_login()
    if err: return err
    conn = get_db()
    row  = conn.execute("SELECT * FROM applications WHERE id=? AND user_id=?",
                        (app_id, session['user_id'])).fetchone()
    conn.close()
    if not row: return jsonify({'error': 'Not found'}), 404
    return jsonify(row_to_dict(row))

@app.route('/api/applications/<int:app_id>', methods=['PUT'])
def update_application(app_id):
    err = require_login()
    if err: return err
    data = request.json or {}
    now  = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    tags = json.dumps(data.get('tags', []))
    conn = get_db()
    try:
        conn.execute("""
            UPDATE applications SET
                company=?,role=?,type=?,location=?,salary=?,url=?,
                status=?,priority=?,applied_on=?,deadline=?,notes=?,tags=?,updated_at=?
            WHERE id=? AND user_id=?
        """, (data.get('company'), data.get('role'), data.get('type'),
              data.get('location'), data.get('salary'), data.get('url'),
              data.get('status'), data.get('priority'),
              data.get('applied_on'), data.get('deadline'), data.get('notes'),
              tags, now, app_id, session['user_id']))
        conn.commit()
        row = conn.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone()
        conn.close()
        return jsonify(row_to_dict(row))
    except Exception as e:
        conn.close(); return jsonify({'error': str(e)}), 500

@app.route('/api/applications/<int:app_id>', methods=['DELETE'])
def delete_application(app_id):
    err = require_login()
    if err: return err
    conn = get_db()
    # Delete resume file if exists
    row = conn.execute("SELECT resume_path FROM applications WHERE id=? AND user_id=?",
                       (app_id, session['user_id'])).fetchone()
    if row and row['resume_path']:
        try: os.remove(os.path.join(UPLOAD_FOLDER, row['resume_path']))
        except: pass
    conn.execute("DELETE FROM applications WHERE id=? AND user_id=?", (app_id, session['user_id']))
    conn.commit(); conn.close()
    return jsonify({'deleted': True})

# ── Resume Upload ──────────────────────────────────────────────────
@app.route('/api/applications/<int:app_id>/resume', methods=['POST'])
def upload_resume(app_id):
    err = require_login()
    if err: return err
    if 'resume' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    file = request.files['resume']
    if not file or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file type. Allowed: PDF, DOC, DOCX, PNG, JPG'}), 400
    # Delete old resume
    conn = get_db()
    old = conn.execute("SELECT resume_path FROM applications WHERE id=? AND user_id=?",
                       (app_id, session['user_id'])).fetchone()
    if old and old['resume_path']:
        try: os.remove(os.path.join(UPLOAD_FOLDER, old['resume_path']))
        except: pass
    ext      = file.filename.rsplit('.', 1)[1].lower()
    filename = f"user{session['user_id']}_app{app_id}_{int(datetime.now().timestamp())}.{ext}"
    file.save(os.path.join(UPLOAD_FOLDER, filename))
    conn.execute("UPDATE applications SET resume_path=? WHERE id=? AND user_id=?",
                 (filename, app_id, session['user_id']))
    conn.commit(); conn.close()
    return jsonify({'ok': True, 'filename': filename, 'url': f'/static/uploads/{filename}'})

@app.route('/api/applications/<int:app_id>/resume', methods=['DELETE'])
def delete_resume(app_id):
    err = require_login()
    if err: return err
    conn = get_db()
    row = conn.execute("SELECT resume_path FROM applications WHERE id=? AND user_id=?",
                       (app_id, session['user_id'])).fetchone()
    if row and row['resume_path']:
        try: os.remove(os.path.join(UPLOAD_FOLDER, row['resume_path']))
        except: pass
        conn.execute("UPDATE applications SET resume_path=NULL WHERE id=? AND user_id=?",
                     (app_id, session['user_id']))
        conn.commit()
    conn.close()
    return jsonify({'ok': True})

# ── Stats ──────────────────────────────────────────────────────────
@app.route('/api/stats')
def stats():
    err = require_login()
    if err: return err
    uid = session['user_id']
    conn = get_db()
    try:
        total     = conn.execute("SELECT COUNT(*) FROM applications WHERE user_id=?", (uid,)).fetchone()[0]
        by_status = conn.execute("SELECT status, COUNT(*) as cnt FROM applications WHERE user_id=? GROUP BY status", (uid,)).fetchall()
        by_type   = conn.execute("SELECT type, COUNT(*) as cnt FROM applications WHERE user_id=? GROUP BY type", (uid,)).fetchall()
        recent    = conn.execute("SELECT COUNT(*) FROM applications WHERE user_id=? AND date(created_at)>=date('now','-7 days')", (uid,)).fetchone()[0]
        active    = conn.execute("SELECT COUNT(*) FROM applications WHERE user_id=? AND status NOT IN ('Rejected','Withdrawn','Accepted')", (uid,)).fetchone()[0]
        # All tags
        tag_rows  = conn.execute("SELECT tags FROM applications WHERE user_id=? AND tags IS NOT NULL AND tags != '[]'", (uid,)).fetchall()
        tag_counts = {}
        for r in tag_rows:
            try:
                for t in json.loads(r['tags']):
                    tag_counts[t] = tag_counts.get(t, 0) + 1
            except: pass
        conn.close()
        return jsonify({'total':total,'active':active,'recent':recent,
                        'by_status':[row_to_dict(r) for r in by_status],
                        'by_type':[row_to_dict(r) for r in by_type],
                        'top_tags': sorted(tag_counts.items(), key=lambda x:-x[1])[:8]})
    except Exception as e:
        conn.close(); return jsonify({'error': str(e)}), 500

# ── Reminders ──────────────────────────────────────────────────────
@app.route('/api/reminders', methods=['GET'])
def get_reminders():
    err = require_login()
    if err: return err
    uid = session['user_id']
    today = date.today().isoformat()
    conn  = get_db()
    rows  = conn.execute("""
        SELECT r.*, a.company, a.role FROM reminders r
        LEFT JOIN applications a ON r.app_id = a.id
        WHERE r.user_id=? AND r.done=0 AND r.remind_on <= ?
        ORDER BY r.remind_on
    """, (uid, today)).fetchall()
    conn.close()
    return jsonify([row_to_dict(r) for r in rows])

@app.route('/api/reminders/all', methods=['GET'])
def get_all_reminders():
    err = require_login()
    if err: return err
    uid = session['user_id']
    conn = get_db()
    rows = conn.execute("""
        SELECT r.*, a.company, a.role FROM reminders r
        LEFT JOIN applications a ON r.app_id = a.id
        WHERE r.user_id=? ORDER BY r.remind_on DESC
    """, (uid,)).fetchall()
    conn.close()
    return jsonify([row_to_dict(r) for r in rows])

@app.route('/api/reminders', methods=['POST'])
def create_reminder():
    err = require_login()
    if err: return err
    data = request.json or {}
    uid  = session['user_id']
    now  = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn = get_db()
    cur  = conn.execute(
        "INSERT INTO reminders (user_id,app_id,title,remind_on,created_at) VALUES (?,?,?,?,?)",
        (uid, data.get('app_id'), data.get('title'), data.get('remind_on'), now))
    conn.commit()
    row  = conn.execute("SELECT * FROM reminders WHERE id=?", (cur.lastrowid,)).fetchone()
    conn.close()
    return jsonify(row_to_dict(row)), 201

@app.route('/api/reminders/<int:rid>/done', methods=['PUT'])
def mark_reminder_done(rid):
    err = require_login()
    if err: return err
    conn = get_db()
    conn.execute("UPDATE reminders SET done=1 WHERE id=? AND user_id=?", (rid, session['user_id']))
    conn.commit(); conn.close()
    return jsonify({'done': True})

@app.route('/api/reminders/<int:rid>', methods=['DELETE'])
def delete_reminder(rid):
    err = require_login()
    if err: return err
    conn = get_db()
    conn.execute("DELETE FROM reminders WHERE id=? AND user_id=?", (rid, session['user_id']))
    conn.commit(); conn.close()
    return jsonify({'deleted': True})

# ── Export CSV ─────────────────────────────────────────────────────
@app.route('/api/export/csv')
def export_csv():
    err = require_login()
    if err: return err
    uid = session['user_id']
    conn = get_db()
    rows = conn.execute("SELECT * FROM applications WHERE user_id=? ORDER BY created_at DESC", (uid,)).fetchall()
    conn.close()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Company','Role','Type','Location','Salary','URL','Status','Priority',
                     'Applied On','Deadline','Tags','Notes','Created At'])
    for r in rows:
        d = row_to_dict(r)
        writer.writerow([d.get('company',''), d.get('role',''), d.get('type',''),
                         d.get('location',''), d.get('salary',''), d.get('url',''),
                         d.get('status',''), d.get('priority',''),
                         d.get('applied_on',''), d.get('deadline',''),
                         ', '.join(d.get('tags') or []),
                         d.get('notes',''), d.get('created_at','')])
    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8-sig')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'applytrack_export_{date.today()}.csv'
    )

# ── Export Excel ───────────────────────────────────────────────────
@app.route('/api/export/excel')
def export_excel():
    err = require_login()
    if err: return err
    uid = session['user_id']
    conn = get_db()
    rows = conn.execute("SELECT * FROM applications WHERE user_id=? ORDER BY created_at DESC", (uid,)).fetchall()
    conn.close()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Applications'

    headers = ['Company','Role','Type','Location','Salary','URL','Status','Priority',
               'Applied On','Deadline','Tags','Notes','Created At']
    hdr_fill = PatternFill('solid', fgColor='1a1e2e')
    hdr_font = Font(bold=True, color='4f8ef7', size=11)

    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=ci, value=h)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal='center')

    status_colors = {
        'Applied':'dbeafe','Screening':'fef9c3','Interview':'ede9fe',
        'Assessment':'ffedd5','Offer':'dcfce7','Accepted':'bbf7d0',
        'Rejected':'fee2e2','Withdrawn':'f1f5f9'
    }
    for ri, r in enumerate(rows, 2):
        d = row_to_dict(r)
        vals = [d.get('company',''), d.get('role',''), d.get('type',''),
                d.get('location',''), d.get('salary',''), d.get('url',''),
                d.get('status',''), d.get('priority',''),
                d.get('applied_on',''), d.get('deadline',''),
                ', '.join(d.get('tags') or []),
                d.get('notes',''), d.get('created_at','')]
        for ci, val in enumerate(vals, 1):
            cell = ws.cell(row=ri, column=ci, value=val)
        status = d.get('status','')
        if status in status_colors:
            fill = PatternFill('solid', fgColor=status_colors[status])
            for ci in range(1, len(headers)+1):
                ws.cell(row=ri, column=ci).fill = fill

    # Auto-width
    for col in ws.columns:
        max_len = max((len(str(c.value or '')) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 40)

    buf = io.BytesIO()
    wb.save(buf); buf.seek(0)
    return send_file(buf, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                     as_attachment=True, download_name=f'applytrack_export_{date.today()}.xlsx')

# ── Send Email Reminder ────────────────────────────────────────────
def send_email_reminder(to_email, to_name, reminder_title, app_company, app_role, remind_date):
    conn = get_db()
    user = conn.execute("SELECT smtp_email, smtp_password, email_reminders FROM users WHERE email=?",
                        (to_email,)).fetchone()
    conn.close()
    if not user or not user['smtp_email'] or not user['smtp_password'] or not user['email_reminders']:
        return False
    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = f'⏰ ApplyTrack Reminder: {reminder_title}'
        msg['From']    = user['smtp_email']
        msg['To']      = to_email

        html = f"""
        <div style="font-family:sans-serif;max-width:520px;margin:auto;background:#0f1117;color:#f0f2f8;border-radius:12px;overflow:hidden">
          <div style="background:linear-gradient(135deg,#4f8ef7,#6c63ff);padding:24px 32px">
            <h2 style="margin:0;color:#fff">⏰ Reminder Due</h2>
          </div>
          <div style="padding:28px 32px">
            <p style="font-size:1.1rem;font-weight:600;color:#f0f2f8">{reminder_title}</p>
            {"<p style='color:#8891aa'>For: <strong style='color:#4f8ef7'>"+app_company+" — "+app_role+"</strong></p>" if app_company else ""}
            <p style="color:#8891aa">Due: <strong style='color:#f0f2f8'>{remind_date}</strong></p>
            <a href="http://127.0.0.1:5000" style="display:inline-block;margin-top:16px;background:#4f8ef7;color:#fff;padding:10px 22px;border-radius:8px;text-decoration:none;font-weight:600">Open ApplyTrack →</a>
          </div>
          <div style="padding:16px 32px;border-top:1px solid #1e2130;color:#545d78;font-size:.8rem">
            ApplyTrack — Your Career Hub
          </div>
        </div>"""

        msg.attach(MIMEText(html, 'html'))
        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT)
        server.starttls()
        server.login(user['smtp_email'], user['smtp_password'])
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print(f"[email error] {e}")
        return False

@app.route('/api/send-reminders', methods=['POST'])
def trigger_reminders():
    """Call this to send due email reminders for the logged-in user."""
    err = require_login()
    if err: return err
    uid   = session['user_id']
    today = date.today().isoformat()
    conn  = get_db()
    due   = conn.execute("""
        SELECT r.*, a.company, a.role, u.email as user_email, u.name as user_name
        FROM reminders r
        LEFT JOIN applications a ON r.app_id = a.id
        JOIN users u ON r.user_id = u.id
        WHERE r.user_id=? AND r.done=0 AND r.email_sent=0 AND r.remind_on<=?
    """, (uid, today)).fetchall()

    sent = 0
    for r in due:
        d = dict(r)
        ok = send_email_reminder(
            d['user_email'], d['user_name'],
            d['title'], d.get('company',''), d.get('role',''), d['remind_on']
        )
        if ok:
            conn.execute("UPDATE reminders SET email_sent=1 WHERE id=?", (d['id'],))
            sent += 1
    conn.commit(); conn.close()
    return jsonify({'sent': sent, 'total_due': len(due)})

@app.route('/api/email/test', methods=['POST'])
def test_email():
    err = require_login()
    if err: return err
    ok = send_email_reminder(
        session['user_email'], session['user_name'],
        'Test Reminder — ApplyTrack is set up!', 'Google', 'SWE Intern',
        date.today().isoformat()
    )
    return jsonify({'ok': ok, 'error': None if ok else 'Check your SMTP credentials in Settings'})

if __name__ == '__main__':
    app.run(debug=True, port=5000)
