# server.py - Server Only Version
import requests
import json
import os
import sys
from datetime import datetime, timedelta
import base64
import webbrowser
import socket
import threading
import time
import pandas as pd
import io
import hashlib
import secrets
from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
import pystray
from PIL import Image, ImageDraw
import schedule
import matplotlib.pyplot as plt
from dateutil import parser
import numpy as np
from collections import defaultdict
import os
# Add this with your other imports
from io import BytesIO
import base64

def initialize_sentence_transformers():
    """Optimized sentence transformers initialization with better path handling"""
    try:
        import os
        import sys
        from pathlib import Path
        
        # Add potential model paths
        possible_paths = [
            # Current directory
            os.path.join(os.getcwd(), 'models'),
            # User's home directory
            os.path.join(Path.home(), '.cache', 'torch', 'sentence_transformers'),
            # Hugging Face cache
            os.path.join(Path.home(), '.cache', 'huggingface', 'transformers'),
            # System-wide location
            'C:\\ProgramData\\sentence_transformers',
            # PyInstaller temp folder
            getattr(sys, '_MEIPASS', ''),
        ]
        
        # Add all paths to Python path
        for path in possible_paths:
            if path and os.path.exists(path) and path not in sys.path:
                sys.path.insert(0, path)
                print(f"[INFO] Added model path: {path}")
        
        # Try to import and load model
        try:
            from sentence_transformers import SentenceTransformer
            
            # Try loading with explicit cache folder
            cache_folder = os.path.join(os.getcwd(), 'models')
            os.makedirs(cache_folder, exist_ok=True)
            
            print("[INFO] Loading sentence transformer model...")
            model = SentenceTransformer(
                'sentence-transformers/all-MiniLM-L6-v2',
                cache_folder=cache_folder
            )
            print("[INFO] ✓ Sentence transformer model loaded successfully")
            return model
            
        except Exception as e:
            print(f"[WARNING] Could not load sentence transformers: {e}")
            print("[INFO] QA features will be disabled")
            return None
            
    except Exception as e:
        print(f"[ERROR] Sentence transformers initialization failed: {e}")
        return None
    
# ==================== SERVER CODE ====================

app = Flask(__name__)
CORS(app)
server_thread = None
running = True


# inside server.py near top where app is defined
from product_scanner import init_db as init_products_db, bp as product_bp

PORT = int(os.environ.get("PORT", "8000"))

# call once during server startup
init_products_db()

# register blueprint
app.register_blueprint(product_bp)

# Database setup
def init_db():
    try:
        
        conn = sqlite3.connect('attendance.db')
        cursor = conn.cursor()
        pass
    except Exception as e:
        print(f"Database initialization failed: {e}")
        # Try to restore from backup if available
        import glob, shutil
        backups = glob.glob("attendance_backup_*.db")
        if backups:
            latest_backup = max(backups, key=os.path.getctime)
            shutil.copy2(latest_backup, 'attendance.db')
            print(f"Restored from backup: {latest_backup}")
    # Create staff table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS staff (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        staff_code TEXT UNIQUE NOT NULL,
        arabic_code TEXT UNIQUE,  -- Optional Arabic code
        name TEXT NOT NULL,
        hourly_rate REAL DEFAULT 0.0,
        overtime_multiplier REAL DEFAULT 1.0,
        shift_id INTEGER,
        phone TEXT,
        residence TEXT,
        email TEXT,
        notes TEXT,
        FOREIGN KEY (shift_id) REFERENCES shifts (id)
    )
    ''')
    
    # Migrate existing database to add overtime_multiplier column
    try:
        cursor.execute('PRAGMA table_info(staff)')
        columns = [col[1] for col in cursor.fetchall()]
        if 'overtime_multiplier' not in columns:
            cursor.execute('ALTER TABLE staff ADD COLUMN overtime_multiplier REAL DEFAULT 1.0')
            print("Added overtime_multiplier column to staff table")
    except Exception as e:
        print(f"Migration error: {e}")
    # Create attendance table (updated)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        staff_code TEXT NOT NULL,
        clock_in TIMESTAMP NOT NULL,
        clock_out TIMESTAMP,
        notes TEXT,
        session_type TEXT DEFAULT 'work',
        FOREIGN KEY (staff_code) REFERENCES staff (staff_code)
    )
    ''')
    
    # Create admin settings table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS admin_settings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        setting_key TEXT UNIQUE NOT NULL,
        setting_value TEXT
    )
    ''')
    
    # Create audit_log table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        admin_password TEXT NOT NULL,
        action_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        action_details TEXT NOT NULL
    )
    ''')

    # Create shifts table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS shifts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL
    )
    ''')

    # --- Add this inside init_db() in server.py ---
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        staff_code TEXT,
        priority INTEGER DEFAULT 10, -- Lower number = Higher power (like Discord)
        permissions_json TEXT,       -- Stores visible tabs
        FOREIGN KEY (staff_code) REFERENCES staff (staff_code)
    )
    ''')

    # Check for default admin
    cursor.execute('SELECT * FROM users WHERE username = "admin"')
    if not cursor.fetchone():
        admin_pw = hashlib.sha256("admin123".encode()).hexdigest()
        # Default admin has priority 0 (highest) and access to everything
        perms = json.dumps({
            "tabs": ["attendance", "scanner", "qa", "product_manager"],
            "admin_tabs": ["attendance_data", "staff", "shifts", "holidays", "leave", "dashboard", "settings", "audit", "payroll", "notes", "barcodes", "categories", "users"]
        })
        cursor.execute('INSERT INTO users (username, password, priority, permissions_json) VALUES (?, ?, ?, ?)',
                      ("admin", admin_pw, 0, perms))
    

    # Create holidays table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS holidays (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL,
        name TEXT NOT NULL,
        paid BOOLEAN DEFAULT 1
    )
    ''')

    # Create leave_requests table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS leave_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        staff_code TEXT NOT NULL,
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL,
        reason TEXT,
        status TEXT DEFAULT 'pending',
        approved_by TEXT,
        approval_date TEXT,
        FOREIGN KEY (staff_code) REFERENCES staff (staff_code)
    )
    ''')

    # === REPLACE THE 'questions' TABLE BLOCK WITH THIS ===
    # Create questions table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        parent_id INTEGER,
        question_text TEXT NOT NULL,
        na_value TEXT NOT NULL DEFAULT 'NA',
        question_type TEXT NOT NULL DEFAULT 'dropdown',
        options_json TEXT NOT NULL DEFAULT '[]',
        sort_order INTEGER DEFAULT 0,
        FOREIGN KEY (parent_id) REFERENCES questions (id) ON DELETE CASCADE
    )
    ''')
    # === END REPLACE ===
    # Check if admin password exists, if not create default
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    if not cursor.fetchone():
        default_password = hashlib.sha256("admin123".encode()).hexdigest()
        cursor.execute('INSERT INTO admin_settings (setting_key, setting_value) VALUES (?, ?)', 
                      ("admin_password", default_password))
    
    # Check if default shift exists, if not create one
    cursor.execute('SELECT * FROM shifts')
    if not cursor.fetchone():
        cursor.execute('INSERT INTO shifts (name, start_time, end_time) VALUES (?, ?, ?)', 
                      ("Default Shift", "09:00", "17:00"))
    
    # CRM credentials table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS crm_credentials (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT,
        db TEXT,
        username TEXT,
        password TEXT
    )
    ''')

        # CRM Leads
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS crm_leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        phone TEXT,
        status TEXT DEFAULT 'New',
        target TEXT,
        assigned_to TEXT,           -- staff_code
        notes TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # CRM Targets (master list)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS crm_targets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    )
    ''')

    # Insert a few default targets (run once)
    cursor.execute('''
    INSERT OR IGNORE INTO crm_targets (name) VALUES 
    ('Sales'), ('Marketing'), ('Support'), ('Technical'), ('VIP')
    ''')

    try:
        cursor.execute('PRAGMA table_info(staff)')
        columns = [col[1] for col in cursor.fetchall()]
        if 'arabic_code' not in columns:
            cursor.execute('ALTER TABLE staff ADD COLUMN arabic_code TEXT')
            print("Added arabic_code column to staff table")
    except Exception as e:
        print(f"Migration error: {e}")

    conn.commit()
    conn.close()

# Helper function to log admin actions
def log_admin_action(password, details):
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('INSERT INTO audit_log (admin_password, action_details) VALUES (?, ?)', 
                  (hashed_password, f"{datetime.now()}: {details}"))
    conn.commit()
    conn.close()

# ================================
# CRM ADMIN ENDPOINTS
# ================================

def generate_detailed_report(self):
    """Generate detailed payroll and attendance report"""
    try:
        # Get selected staff - if "All Staff" is selected, use None
        staff_selection = self.payroll_staff_var.get()
        staff_code = None
        if staff_selection != "All Staff":
            staff_code = staff_selection.split(' - ')[0]  # Extract staff code from "CODE - NAME" format
        
        # Get date range
        start_date = self.payroll_start_date_var.get()
        end_date = self.payroll_end_date_var.get()
        
        # Validate dates
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d')
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
            if start_date_obj > end_date_obj:
                self.payroll_status.config(text="Start date cannot be after end date", foreground="red")
                return
        except ValueError:
            self.payroll_status.config(text="Invalid date format. Use YYYY-MM-DD", foreground="red")
            return
        
        # Get admin password
        password = self.password_entry.get().strip()
        if not password:
            self.payroll_status.config(text="Admin password required", foreground="red")
            return
        
        # Request data from server
        payload = {
            "password": password,
            "start_date": start_date,
            "end_date": end_date
        }
        
        # Only include staff_code if a specific staff is selected
        if staff_code:
            payload["staff_code"] = staff_code
        
        # Try the correct endpoint - might be different than what we're using
        try:
            response = requests.post(f"{self.server_url}/api/get_detailed_attendance", 
                                  json=payload, timeout=10)
        except:
            # Fallback to another possible endpoint
            response = requests.post(f"{self.server_url}/api/generate_report", 
                                  json=payload, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            if data.get('success'):
                # Clear existing data
                for item in self.payroll_tree.get_children():
                    self.payroll_tree.delete(item)
                
                # Add new data
                for record in data.get('data', []):
                    self.payroll_tree.insert('', 'end', values=(
                        record.get('id', ''),
                        record.get('staff_code', ''),
                        record.get('staff_name', ''),
                        record.get('date', ''),
                        record.get('clock_in', ''),
                        record.get('clock_out', ''),
                        record.get('hours_worked', ''),
                        record.get('break_hours', ''),
                        record.get('net_hours', '')
                    ))
                
                # Update status
                staff_text = f" for {staff_selection}" if staff_selection != "All Staff" else ""
                self.payroll_status.config(
                    text=f"Loaded {len(data.get('data', []))} records{staff_text}", 
                    foreground="green"
                )
            else:
                self.payroll_status.config(text=f"Error: {data.get('message', 'Unknown error')}", foreground="red")
        else:
            self.payroll_status.config(text=f"Server error: {response.status_code}", foreground="red")
            
    except Exception as e:
        self.payroll_status.config(text=f"Error generating report: {str(e)}", foreground="red")
      


@app.route('/api/generate_detailed_report', methods=['POST'])
def generate_detailed_report():
    data = request.get_json() or {}
    password = data.get('password')
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    staff_code = data.get('staff_code')

    if not password:
        return jsonify({"success": False, "message": "Password required"}), 401

    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT setting_value FROM admin_settings WHERE setting_key = "admin_password"')
    admin_hash = cursor.fetchone()

    if not admin_hash or admin_hash[0] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"}), 401

    try:
        start = datetime.strptime(start_date, '%Y-%m-%d')
        end = datetime.strptime(end_date, '%Y-%m-%d')
    except ValueError:
        conn.close()
        return jsonify({"success": False, "message": "Invalid date format. Use YYYY-MM-DD"}), 400

    query = '''
    SELECT a.id, a.staff_code, s.name, a.clock_in, a.clock_out, a.session_type
    FROM attendance a
    JOIN staff s ON a.staff_code = s.staff_code
    WHERE date(a.clock_in) BETWEEN ? AND ?
    '''
    params = [start_date, end_date]

    if staff_code:
        query += ' AND a.staff_code = ?'
        params.append(staff_code)

    query += ' ORDER BY a.staff_code, a.clock_in'

    cursor.execute(query, params)
    records = cursor.fetchall()
    conn.close()

    daily_data = defaultdict(lambda: {'work_hours': 0, 'break_hours': 0, 'records': []})

    for record in records:
        clock_in = parser.parse(record[3])
        clock_out = parser.parse(record[4]) if record[4] else datetime.now()
        hours = (clock_out - clock_in).total_seconds() / 3600
        date_str = clock_in.date().isoformat()
        key = f"{record[1]}_{date_str}"
        if record[5] == 'work':
            daily_data[key]['work_hours'] += hours
        elif record[5] == 'break':
            daily_data[key]['break_hours'] += hours
        daily_data[key]['records'].append(record)

    formatted_data = []
    for key, d in daily_data.items():
        staff_code, date = key.split('_')
        records = d['records']
        clock_ins = [parser.parse(r[3]) for r in records]
        clock_outs = [parser.parse(r[4]) if r[4] else datetime.now() for r in records]
        min_clock_in = min(clock_ins).isoformat()
        max_clock_out = max(clock_outs).isoformat()
        staff_name = records[0][2]
        formatted_data.append({
            'id': records[0][0],
            'staff_code': staff_code,
            'staff_name': staff_name,
            'date': date,
            'clock_in': min_clock_in,
            'clock_out': max_clock_out,
            'hours_worked': round(d['work_hours'], 2),
            'break_hours': round(d['break_hours'], 2),
            'net_hours': round(d['work_hours'], 2)  # Net = work hours (adjust logic if breaks should subtract from something else)
        })

    return jsonify({"success": True, "data": formatted_data})

def crm_get_leads():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT l.*, s.name as staff_name 
        FROM crm_leads l 
        LEFT JOIN staff s ON l.assigned_to = s.staff_code 
        ORDER BY l.created_at DESC
    """)
    leads = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify(success=True, leads=leads)


@app.route('/api/crm_get_lead', methods=['POST'])
def crm_get_lead():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    lead_id = data.get('lead_id')
    if not lead_id:
        return jsonify(success=False, message="lead_id required"), 400

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM crm_leads WHERE id = ?", (lead_id,))
    lead = c.fetchone()
    conn.close()
    if not lead:
        return jsonify(success=False, message="Lead not found"), 404
    return jsonify(success=True, lead=dict(lead))

@app.route('/api/create_backup', methods=['POST'])
def create_backup():
    """Create database backup"""
    data = request.json
    backup_path = data.get('path')
    
    try:
        import shutil
        shutil.copy2('attendance.db', backup_path)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})
    
@app.route('/api/crm_add_lead', methods=['POST'])
def crm_add_lead():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    required = ['name']
    if not all(k in data for k in required):
        return jsonify(success=False, message="Missing fields"), 400

    conn = get_db()
    c = conn.cursor()
    c.execute("""
        INSERT INTO crm_leads 
        (name, phone, status, target, assigned_to, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        data['name'],
        data.get('phone'),
        data.get('status', 'New'),
        data.get('target'),
        data.get('assigned_to'),
        data.get('notes')
    ))
    conn.commit()
    conn.close()
    return jsonify(success=True, message="Lead added")

# DB helper (row_factory = dict)
def get_db():
    """Get database connection with fallback"""
    try:
        conn = sqlite3.connect('attendance.db')
        # Test if database is readable
        conn.execute("SELECT 1")
        conn.row_factory = sqlite3.Row
        return conn
    except:
        # Try to find and use latest backup
        import glob, os
        backups = glob.glob("attendance_backup_*.db")
        if backups:
            latest_backup = max(backups, key=os.path.getctime)
            conn = sqlite3.connect(latest_backup)
            conn.row_factory = sqlite3.Row
            return conn
        else:
            raise Exception("Database not accessible and no backup found")

# Central admin-password check (used by every CRM route)
# Central admin-password check (used by every CRM route and Questions API)
def _verify_admin(pw):
    if not pw:
        return False
    
    hashed = hashlib.sha256(pw.encode()).hexdigest()
    
    try:
        # Use get_db() to ensure we rely on the same fallback logic as the rest of the app
        conn = get_db()
        cur = conn.cursor()
        
        # get_db() sets row_factory to sqlite3.Row, so we can access columns by name
        cur.execute("SELECT setting_value FROM admin_settings WHERE setting_key = 'admin_password'")
        row = cur.fetchone()
        conn.close()
        
        if not row:
            return False
            
        # Check the password hash
        # 'setting_value' is the column name defined in init_db
        return row['setting_value'] == hashed
        
    except Exception as e:
        print(f"Admin verification error: {e}")
        return False

@app.route('/api/admin_verify', methods=['POST'])
def admin_verify():
    try:
        data = request.get_json()
        password = data.get('password', '').strip()

        # CHANGE THIS TO YOUR REAL ADMIN PASSWORD
        ADMIN_PASSWORD = "admin123"  # ← Set your password here

        if password == ADMIN_PASSWORD:
            return jsonify({"success": True})
        else:
            return jsonify({"success": False, "message": "Invalid password"}), 401
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/api/get_users_detailed', methods=['GET'])
def get_users_detailed():
    conn = sqlite3.connect('attendance.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('''
        SELECT u.id, u.username, u.priority, u.permissions_json, s.name as staff_name 
        FROM users u LEFT JOIN staff s ON u.staff_code = s.staff_code
        ORDER BY u.priority ASC
    ''')
    users = []
    for row in cursor.fetchall():
        d = dict(row)
        d['permissions'] = json.loads(d['permissions_json'])
        users.append(d)
    conn.close()
    return jsonify({"success": True, "users": users})

@app.route('/api/update_user_perms', methods=['POST'])
def update_user_perms():
    data = request.json
    uid = data.get('user_id')
    perms = json.dumps(data.get('permissions'))
    
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET permissions_json = ? WHERE id = ?', (perms, uid))
    conn.commit()
    conn.close()
    return jsonify({"success": True})

@app.route('/api/crm_update_lead', methods=['POST'])
def crm_update_lead():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    lead_id = data.get('lead_id')
    if not lead_id:
        return jsonify(success=False, message="lead_id required"), 400

    conn = get_db()
    c = conn.cursor()
    c.execute("""
        UPDATE crm_leads SET
        name = ?, phone = ?, status = ?, target = ?, assigned_to = ?, notes = ?
        WHERE id = ?
    """, (
        data.get('name'),
        data.get('phone'),
        data.get('status'),
        data.get('target'),
        data.get('assigned_to'),
        data.get('notes'),
        lead_id
    ))
    conn.commit()
    conn.close()
    return jsonify(success=True, message="Lead updated")


@app.route('/api/crm_delete_lead', methods=['POST'])
def crm_delete_lead():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    lead_id = data.get('lead_id')
    if not lead_id:
        return jsonify(success=False, message="lead_id required"), 400

    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM crm_leads WHERE id = ?", (lead_id,))
    conn.commit()
    conn.close()
    return jsonify(success=True, message="Lead deleted")


@app.route('/api/crm_update_target', methods=['POST'])
def crm_update_target():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    lead_id = data.get('lead_id')
    target = data.get('target')
    if not lead_id or not target:
        return jsonify(success=False, message="lead_id and target required"), 400

    conn = get_db()
    c = conn.cursor()
    # Auto-add new target if it does not exist
    c.execute("INSERT OR IGNORE INTO crm_targets (name) VALUES (?)", (target,))
    c.execute("UPDATE crm_leads SET target = ? WHERE id = ?", (target, lead_id))
    conn.commit()
    conn.close()
    return jsonify(success=True, message="Target updated")


@app.route('/api/crm_get_targets', methods=['POST'])
def crm_get_targets():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT name FROM crm_targets ORDER BY name")
    targets = [row[0] for row in c.fetchall()]
    conn.close()
    return jsonify(success=True, targets=targets)

# ================================
# QUESTION TREE API ENDPOINTS
# ================================

# ================================
# QUESTION TREE API ENDPOINTS
# ================================

@app.route('/api/questions_get_tree', methods=['GET'])
def questions_get_tree_public():
    """
    Public endpoint to fetch the question tree.
    No auth required, as clients need this to clock out.
    """
    try:
        conn = get_db()
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        
        # Fetch all questions, ordered for tree building
        c.execute("SELECT * FROM questions ORDER BY parent_id ASC, sort_order ASC, id ASC")
        all_questions = [dict(row) for row in c.fetchall()]
        conn.close()
        
        # Convert JSON options
        for q in all_questions:
            try:
                q['options_json'] = json.loads(q['options_json'])
            except:
                q['options_json'] = []

        # Build tree structure
        nodes = {q['id']: q for q in all_questions}
        tree = []
        for q_id, q_node in nodes.items():
            q_node['children'] = []
            parent_id = q_node['parent_id']
            if parent_id:
                if parent_id in nodes:
                    # Append child to parent, maintaining sort order
                    nodes[parent_id]['children'].append(q_node)
            else:
                # This is a root node
                tree.append(q_node)
                
        return jsonify(success=True, tree=tree)
        
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@app.route('/api/questions_get_all', methods=['POST'])
def questions_get_all():
    """
    Admin endpoint to get a flat list of all questions for the editor.
    """
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401
        
    conn = get_db()
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM questions ORDER BY sort_order ASC, id ASC")
    all_questions = [dict(row) for row in c.fetchall()]
    conn.close()
    
    return jsonify(success=True, questions=all_questions)

@app.route('/api/save_setting', methods=['POST'])
def save_setting():
    try:
        data = request.get_json()
        password = data.get('password')
        key = data.get('key')
        value = data.get('value')
        
        if not password:
            return jsonify({"success": False, "message": "Password required"}), 401
        
        if not _verify_admin(password):
            return jsonify({"success": False, "message": "Unauthorized"}), 401

        conn = sqlite3.connect('attendance.db')
        cursor = conn.cursor()
        cursor.execute('INSERT OR REPLACE INTO admin_settings (setting_key, setting_value) VALUES (?, ?)', (key, value))
        conn.commit()
        conn.close()
        
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/api/get_wa_group', methods=['GET'])
def get_wa_group():
    # Allow fetching the group name publicly so clients can send to it without admin login every time
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT setting_value FROM admin_settings WHERE setting_key = "whatsapp_group_name"')
    row = cursor.fetchone()
    conn.close()
    return jsonify({"success": True, "group_name": row[0] if row else ""})

@app.route('/api/questions_add', methods=['POST'])
def questions_add():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    try:
        conn = get_db()
        c = conn.cursor()
        c.execute("""
            INSERT INTO questions (parent_id, question_text, na_value, question_type, options_json, sort_order)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            data.get('parent_id'),
            data.get('question_text'),
            data.get('na_value', 'NA'),
            data.get('question_type', 'dropdown'),
            data.get('options_json', '[]'),
            data.get('sort_order', 0)
        ))
        conn.commit()
        new_id = c.lastrowid
        conn.close()
        log_admin_action(data.get('password'), f"Added question ID: {new_id}")
        return jsonify(success=True, new_id=new_id)
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@app.route('/api/questions_update', methods=['POST'])
def questions_update():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    q_id = data.get('id')
    if not q_id:
        return jsonify(success=False, message="ID required"), 400

    try:
        conn = get_db()
        c = conn.cursor()
        c.execute("""
            UPDATE questions SET
            question_text = ?, na_value = ?, question_type = ?, options_json = ?
            WHERE id = ?
        """, (
            data.get('question_text'),
            data.get('na_value'),
            data.get('question_type'),
            data.get('options_json'),
            q_id
        ))
        conn.commit()
        conn.close()
        log_admin_action(data.get('password'), f"Updated question ID: {q_id}")
        return jsonify(success=True)
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500

@app.route('/api/questions_delete', methods=['POST'])
def questions_delete():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    q_id = data.get('id')
    if not q_id:
        return jsonify(success=False, message="ID required"), 400

    try:
        conn = get_db()
        c = conn.cursor()
        # ON DELETE CASCADE in the schema will handle deleting children
        c.execute("DELETE FROM questions WHERE id = ?", (q_id,))
        conn.commit()
        conn.close()
        log_admin_action(data.get('password'), f"Deleted question ID: {q_id} (and descendants)")
        return jsonify(success=True)
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500


@app.route('/api/change_username', methods=['POST'])
def change_username():
    data = request.json
    user_id = data.get('user_id')
    new_username = data.get('new_username')
    
    if not user_id or not new_username:
        return jsonify({"success": False, "message": "Missing data"}), 400
    
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    
    # Check if username already exists
    cursor.execute('SELECT id FROM users WHERE username = ?', (new_username,))
    if cursor.fetchone():
        conn.close()
        return jsonify({"success": False, "message": "Username already exists"}), 400
    
    # Update username
    cursor.execute('UPDATE users SET username = ? WHERE id = ?', (new_username, user_id))
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "message": "Username changed"})

@app.route('/api/change_user_password', methods=['POST'])
def change_user_password():
    data = request.json
    user_id = data.get('user_id')
    new_password = data.get('new_password')
    
    if not user_id or not new_password:
        return jsonify({"success": False, "message": "Missing data"}), 400
    
    hashed = hashlib.sha256(new_password.encode()).hexdigest()
    
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET password = ? WHERE id = ?', (hashed, user_id))
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "message": "Password changed"})

@app.route('/api/questions_reorder', methods=['POST'])
def questions_reorder():
    data = request.get_json() or {}
    if not _verify_admin(data.get('password', '')):
        return jsonify(success=False, message="Unauthorized"), 401

    orders = data.get('orders') # Expects a list: [{'id': 1, 'order': 0}, {'id': 2, 'order': 1}]
    if not orders:
        return jsonify(success=False, message="Orders list required"), 400

    try:
        conn = get_db()
        c = conn.cursor()
        for item in orders:
            c.execute("UPDATE questions SET sort_order = ? WHERE id = ?", (item.get('order'), item.get('id')))
        conn.commit()
        conn.close()
        log_admin_action(data.get('password'), f"Reordered {len(orders)} questions")
        return jsonify(success=True)
    except Exception as e:
        return jsonify(success=False, message=str(e)), 500
    
# Get active session for a staff member
@app.route('/api/get_active_session', methods=['POST'])
def get_active_session():
    data = request.json
    input_code = data.get('staff_code')

    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    
    # FIX: Resolve input code (English or Arabic) to canonical English staff_code
    cursor.execute('SELECT staff_code FROM staff WHERE staff_code = ? OR arabic_code = ?', (input_code, input_code))
    staff_row = cursor.fetchone()
    
    if not staff_row:
        conn.close()
        return jsonify({"success": False, "is_active": False}) # Staff not found
        
    canonical_staff_code = staff_row[0]
    
    cursor.execute('''
    SELECT * FROM attendance 
    WHERE staff_code = ? AND clock_out IS NULL
    ORDER BY clock_in DESC LIMIT 1
    ''', (canonical_staff_code,))
    active_session = cursor.fetchone()
    
    conn.close()

    if active_session:
        return jsonify({
            "success": True, 
            "is_active": True, 
            "session_type": active_session[5]
        })
    else:
        return jsonify({"success": True, "is_active": False})


@app.route('/api/reorder_users', methods=['POST'])
def reorder_users():
    """Move user up or down in priority ranking"""
    try:
        data = request.json
        user_id = data.get('user_id')
        direction = data.get('direction')  # 'up' or 'down'
        
        if not all([user_id, direction]):
            return jsonify({"success": False, "message": "Missing required fields"}), 400
        
        conn = sqlite3.connect('attendance.db')
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Get current user
        cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))
        current_user = dict(cursor.fetchone())
        current_priority = current_user['priority']
        
        # Find adjacent user based on direction
        if direction == 'up':
            # Find user with next lower priority number (higher rank)
            cursor.execute('''
                SELECT * FROM users 
                WHERE priority < ? 
                ORDER BY priority DESC 
                LIMIT 1
            ''', (current_priority,))
        else:  # down
            # Find user with next higher priority number (lower rank)
            cursor.execute('''
                SELECT * FROM users 
                WHERE priority > ? 
                ORDER BY priority ASC 
                LIMIT 1
            ''', (current_priority,))
        
        adjacent_user = cursor.fetchone()
        
        if not adjacent_user:
            conn.close()
            return jsonify({"success": False, "message": "Cannot move further"}), 400
        
        adjacent_user = dict(adjacent_user)
        adjacent_priority = adjacent_user['priority']
        
        # Swap priorities
        cursor.execute('UPDATE users SET priority = ? WHERE id = ?', 
                      (adjacent_priority, user_id))
        cursor.execute('UPDATE users SET priority = ? WHERE id = ?', 
                      (current_priority, adjacent_user['id']))
        
        conn.commit()
        conn.close()
        
        return jsonify({"success": True, "message": "User rank updated"})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/api/delete_user', methods=['POST'])
def delete_user():
    """Delete a user account"""
    try:
        data = request.json
        user_id = data.get('user_id')
        
        if not user_id:
            return jsonify({"success": False, "message": "User ID required"}), 400
        
        conn = sqlite3.connect('attendance.db')
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Get the user being deleted
        cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))
        target_user = cursor.fetchone()
        
        if not target_user:
            conn.close()
            return jsonify({"success": False, "message": "User not found"}), 404
        
        # Prevent deleting admin
        if target_user['username'] == 'admin':
            conn.close()
            return jsonify({"success": False, "message": "Cannot delete root admin"}), 403
        
        # Delete the user
        cursor.execute('DELETE FROM users WHERE id = ?', (user_id,))
        conn.commit()
        conn.close()
        
        return jsonify({"success": True, "message": "User deleted successfully"})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500
    
@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    user = data.get('username')
    pw = hashlib.sha256(data.get('password').encode()).hexdigest()
    
    conn = sqlite3.connect('attendance.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE username = ? AND password = ?', (user, pw))
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return jsonify({
            "success": True, 
            "user": {
                "username": row['username'],
                "priority": row['priority'],
                "permissions": json.loads(row['permissions_json']),
                "staff_code": row['staff_code']
            }
        })
    return jsonify({"success": False, "message": "Invalid credentials"}), 401

# Add this endpoint to server.py
@app.route('/api/add_new_user', methods=['POST'])
def add_new_user():
    data = request.json
    username = data.get('username')
    # Default password can be changed later by the admin
    password = hashlib.sha256(data.get('password').encode()).hexdigest()
    staff_code = data.get('staff_code')
    priority = data.get('priority', 10) # Default to a lower rank
    
    # Default initial permissions
    perms = json.dumps({
        "tabs": ["attendance", "qa"],
        "admin_tabs": []
    })
    
    try:
        conn = sqlite3.connect('attendance.db')
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO users (username, password, staff_code, priority, permissions_json)
            VALUES (?, ?, ?, ?, ?)
        ''', (username, password, staff_code, priority, perms))
        conn.commit()
        conn.close()
        return jsonify({"success": True, "message": "User created successfully"})
    except sqlite3.IntegrityError:
        return jsonify({"success": False, "message": "Username already exists"}), 400
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500
    
@app.route('/api/clock_in', methods=['POST'])
def clock_in():
    data = request.json
    input_code = data.get('staff_code')
    
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    
    # FIX: Look up by either English OR Arabic code
    cursor.execute('SELECT id, name, staff_code FROM staff WHERE staff_code = ? OR arabic_code = ?', (input_code, input_code))
    staff = cursor.fetchone()
    
    if not staff:
        conn.close()
        return jsonify({"success": False, "message": "Invalid staff code"})
    
    # Use the retrieved ENGLISH staff_code for all logic below
    canonical_staff_code = staff[2] 
    
    # Check if already clocked in using the canonical code
    cursor.execute('''
    SELECT * FROM attendance 
    WHERE staff_code = ? AND clock_out IS NULL
    ORDER BY clock_in DESC LIMIT 1
    ''', (canonical_staff_code,))
    active_session = cursor.fetchone()
    
    if active_session:
        conn.close()
        return jsonify({"success": False, "message": "Already clocked in"})
    
    # Clock in using canonical code
    cursor.execute('''
    INSERT INTO attendance (staff_code, clock_in, session_type)
    VALUES (?, ?, ?)
    ''', (canonical_staff_code, datetime.now(), 'work'))
    
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "message": "Clocked in successfully"})


# Clock out endpoint
@app.route('/api/clock_out', methods=['POST'])
def clock_out():
    data = request.json
    input_code = data.get('staff_code')
    notes = data.get('notes', '')
    
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    
    # FIX: Resolve to canonical code
    cursor.execute('SELECT staff_code FROM staff WHERE staff_code = ? OR arabic_code = ?', (input_code, input_code))
    staff_row = cursor.fetchone()
    
    if not staff_row:
         conn.close()
         return jsonify({"success": False, "message": "Staff not found"})
    
    canonical_staff_code = staff_row[0]

    # Get the active session
    cursor.execute('''
    SELECT * FROM attendance 
    WHERE staff_code = ? AND clock_out IS NULL
    ORDER BY clock_in DESC LIMIT 1
    ''', (canonical_staff_code,))
    active_session = cursor.fetchone()
    
    if not active_session:
        conn.close()
        return jsonify({"success": False, "message": "No active session found"})
    
    # Clock out
    cursor.execute('''
    UPDATE attendance 
    SET clock_out = ?, notes = ?
    WHERE id = ?
    ''', (datetime.now(), notes, active_session[0]))
    
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "message": "Clocked out successfully"})

# Clock out for break
@app.route('/api/clock_break', methods=['POST'])
def clock_break():
    data = request.json
    input_code = data.get('staff_code')
    
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    
    # FIX: Resolve to canonical code
    cursor.execute('SELECT staff_code FROM staff WHERE staff_code = ? OR arabic_code = ?', (input_code, input_code))
    staff_row = cursor.fetchone()
    if not staff_row:
         conn.close()
         return jsonify({"success": False, "message": "Staff not found"})
    canonical_staff_code = staff_row[0]

    # Close the current 'work' session
    cursor.execute('''
    UPDATE attendance 
    SET clock_out = ?
    WHERE staff_code = ? AND clock_out IS NULL AND session_type = 'work'
    ''', (datetime.now(), canonical_staff_code))
    
    # Start a new 'break' session
    cursor.execute('''
    INSERT INTO attendance (staff_code, clock_in, session_type)
    VALUES (?, ?, ?)
    ''', (canonical_staff_code, datetime.now(), 'break'))
    
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "message": "Started break successfully"})


# Clock in from break
@app.route('/api/clock_return_from_break', methods=['POST'])
def clock_return_from_break():
    data = request.json
    input_code = data.get('staff_code')
    
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()

    # FIX: Resolve to canonical code
    cursor.execute('SELECT staff_code FROM staff WHERE staff_code = ? OR arabic_code = ?', (input_code, input_code))
    staff_row = cursor.fetchone()
    if not staff_row:
         conn.close()
         return jsonify({"success": False, "message": "Staff not found"})
    canonical_staff_code = staff_row[0]
    
    # Close the 'break' session
    cursor.execute('''
    UPDATE attendance 
    SET clock_out = ?
    WHERE staff_code = ? AND clock_out IS NULL AND session_type = 'break'
    ''', (datetime.now(), canonical_staff_code))
    
    # Start a new 'work' session
    cursor.execute('''
    INSERT INTO attendance (staff_code, clock_in, session_type)
    VALUES (?, ?, ?)
    ''', (canonical_staff_code, datetime.now(), 'work'))
    
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "message": "Returned from break successfully"})

# Admin login
@app.route('/api/admin_login', methods=['POST'])
def admin_login():
    data = request.json
    password = data.get('password')
    
    if not password:
        return jsonify({"success": False, "message": "Password required"})
    
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    conn.close()
    
    if result and result[2] == hashed_password:
        log_admin_action(password, "Admin logged in")
        return jsonify({"success": True, "message": "Login successful"})
    else:
        return jsonify({"success": False, "message": "Invalid password"})

# Get attendance data with date range
@app.route('/api/get_attendance', methods=['POST'])
def get_attendance():
    data = request.json
    password = data.get('password')
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    
    if not password:
        return jsonify({"success": False, "message": "Password required"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Parse dates
    if start_date:
        start_date = parser.parse(start_date)
    else:
        start_date = datetime(1970, 1, 1)
    
    if end_date:
        end_date = parser.parse(end_date)
        # Add one day to include the end date
        end_date = end_date + timedelta(days=1)
    else:
        end_date = datetime.now()
    
    # Get attendance data
    cursor.execute('''
    SELECT a.id, a.staff_code, s.name, a.clock_in, a.clock_out, a.notes, s.hourly_rate, a.session_type
    FROM attendance a
    JOIN staff s ON a.staff_code = s.staff_code
    WHERE a.clock_in >= ? AND a.clock_in < ?
    ORDER BY a.clock_in DESC
    ''', (start_date, end_date))
    
    attendance_data = cursor.fetchall()
    
    # Calculate total hours and earnings for each staff member
    staff_summary = {}
    for record in attendance_data:
        staff_code = record[1]
        name = record[2]
        
        # FIX: Handle both ISO and non-ISO datetime formats
        try:
            clock_in = datetime.fromisoformat(record[3])
        except ValueError:
            # Fallback for non-ISO format (e.g., '2025-11-15 5:10:10')
            clock_in = parser.parse(record[3])
        
        if record[4]:
            try:
                clock_out = datetime.fromisoformat(record[4])
            except ValueError:
                clock_out = parser.parse(record[4])
        else:
            clock_out = datetime.now()
            
        hourly_rate = record[6] if record[6] else 0
        session_type = record[7]

        hours = (clock_out - clock_in).total_seconds() / 3600
        
        # Only calculate earnings for 'work' sessions
        if session_type == 'work':
            earnings = hours * hourly_rate
        else:
            earnings = 0
        
        if staff_code not in staff_summary:
            staff_summary[staff_code] = {
                'name': name,
                'total_hours': 0,
                'total_earnings': 0,
                'hourly_rate': hourly_rate
            }
        
        staff_summary[staff_code]['total_hours'] += hours
        staff_summary[staff_code]['total_earnings'] += earnings
    
    conn.close()
    
    # Format data for response
    formatted_data = []
    for record in attendance_data:
        # FIX: Handle both ISO and non-ISO datetime formats
        try:
            clock_in = datetime.fromisoformat(record[3])
        except ValueError:
            clock_in = parser.parse(record[3])
        
        if record[4]:
            try:
                clock_out = datetime.fromisoformat(record[4])
            except ValueError:
                clock_out = parser.parse(record[4])
        else:
            clock_out = None
            
        hours = (clock_out - clock_in).total_seconds() / 3600 if clock_out else 0
        
        formatted_data.append({
            'id': record[0],
            'staff_code': record[1],
            'name': record[2],
            'clock_in': record[3],
            'clock_out': record[4] if record[4] else 'Active',
            'notes': record[5],
            'hours': round(hours, 2),
            'hourly_rate': record[6] if record[6] else 0,
            'earnings': round(hours * (record[6] if record[6] else 0), 2) if record[7] == 'work' else 0,
            'session_type': record[7]
        })
    
    return jsonify({
        "success": True,
        "data": formatted_data,
        "summary": staff_summary
    })

# Add this to your server.py
@app.route('/api/validate_staff', methods=['POST'])
def validate_staff():
    try:
        data = request.get_json()
        staff_code = data.get('staff_code', '').strip().lower()
        
        if not staff_code:
            return jsonify({'success': False, 'message': 'Staff code required'})
        
        # Query your database with proper connection
        conn = sqlite3.connect('attendance.db')
        conn.row_factory = sqlite3.Row  # This allows accessing columns by name
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT staff_code, name FROM staff WHERE staff_code = ? OR arabic_code = ?",
            (staff_code, staff_code)
        )
        staff = cursor.fetchone()
        conn.close()
        
        if staff:
            return jsonify({
                'success': True,
                'valid': True,
                'name': staff['name'],
                'staff_code': staff['staff_code']
            })
        else:
            return jsonify({
                'success': True,
                'valid': False,
                'message': 'Staff code not found'
            })
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500

# Get Current Status 
@app.route('/api/get_current_status', methods=['POST'])
def get_current_status():
    try:
        data = request.get_json()
        input_code = data.get('staff_code', '').strip().lower()
        
        # Query latest attendance record for this staff
        conn = sqlite3.connect('attendance.db')
        conn.row_factory = sqlite3.Row  
        cursor = conn.cursor()
        
        # FIX: Resolve input to canonical code first
        cursor.execute('SELECT staff_code FROM staff WHERE staff_code = ? OR arabic_code = ?', (input_code, input_code))
        staff_row = cursor.fetchone()

        if not staff_row:
             return jsonify({'success': False, 'message': 'Staff not found'})
             
        canonical_staff_code = staff_row['staff_code']

        cursor.execute("""
            SELECT clock_out, session_type 
            FROM attendance 
            WHERE staff_code = ? 
            ORDER BY clock_in DESC 
            LIMIT 1
        """, (canonical_staff_code,))
        record = cursor.fetchone()
        conn.close()
        
        if record:
            if record['clock_out']:
                status = 'clocked_out'
            elif record['session_type'] == 'break':
                status = 'on_break'
            else:
                status = 'clocked_in'
        else:
            status = 'clocked_out'
            
        return jsonify({
            'success': True,
            'status': status
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': str(e)
        }), 500
    
@app.route('/shutdown')
def shutdown():
    """Shutdown the Flask server"""
    func = request.environ.get('werkzeug.server.shutdown')
    if func is None:
        raise RuntimeError('Not running with the Werkzeug Server')
    func()
    return 'Server shutting down...'

# Get analytics data
@app.route('/api/get_analytics', methods=['POST'])
def get_analytics():
    data = request.json
    password = data.get('password')
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    
    if not password:
        return jsonify({"success": False, "message": "Password required"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Parse dates
    if start_date:
        start_date = parser.parse(start_date)
    else:
        start_date = datetime.now() - timedelta(days=30)
    
    if end_date:
        end_date = parser.parse(end_date)
        # Add one day to include the end date
        end_date = end_date + timedelta(days=1)
    else:
        end_date = datetime.now()
    
    # Get daily attendance data
    cursor.execute('''
    SELECT DATE(clock_in) as date, COUNT(*) as count
    FROM attendance
    WHERE clock_in >= ? AND clock_in < ?
    GROUP BY DATE(clock_in)
    ORDER BY date
    ''', (start_date, end_date))
    
    daily_data = cursor.fetchall()
    
    # Get staff attendance summary
    cursor.execute('''
    SELECT s.staff_code, s.name, COUNT(a.id) as days, 
           SUM(CASE WHEN a.session_type = 'work' THEN 
               (julianday(a.clock_out) - julianday(a.clock_in)) * 24 
               ELSE 0 END) as total_hours
    FROM staff s
    LEFT JOIN attendance a ON s.staff_code = a.staff_code
    WHERE a.clock_in >= ? AND a.clock_in < ?
    GROUP BY s.staff_code, s.name
    ORDER BY total_hours DESC
    ''', (start_date, end_date))
    
    staff_data = cursor.fetchall()
    
    conn.close()
    
    return jsonify({
        "success": True,
        "daily_data": daily_data,
        "staff_data": staff_data
    })

# Get shifts
@app.route('/api/get_shifts', methods=['POST'])
def get_shifts():
    data = request.json
    password = data.get('password')
    
    if not password:
        return jsonify({"success": False, "message": "Password required"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Get shifts data
    cursor.execute('SELECT * FROM shifts')
    shifts_data = cursor.fetchall()
    
    conn.close()
    
    # Format data for response
    formatted_data = []
    for record in shifts_data:
        formatted_data.append({
            'id': record[0],
            'name': record[1],
            'start_time': record[2],
            'end_time': record[3]
        })
    
    return jsonify({
        "success": True,
        "data": formatted_data
    })

# Add shift
@app.route('/api/add_shift', methods=['POST'])
def add_shift():
    data = request.json
    password = data.get('password')
    name = data.get('name')
    start_time = data.get('start_time')
    end_time = data.get('end_time')
    
    if not password or not name or not start_time or not end_time:
        return jsonify({"success": False, "message": "Missing required fields"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Add shift
    cursor.execute('''
    INSERT INTO shifts (name, start_time, end_time)
    VALUES (?, ?, ?)
    ''', (name, start_time, end_time))
    
    conn.commit()
    conn.close()
    
    log_admin_action(password, f"Added new shift: {name}")
    return jsonify({"success": True, "message": "Shift added successfully"})

# Get holidays
@app.route('/api/get_holidays', methods=['POST'])
def get_holidays():
    data = request.json
    password = data.get('password')
    
    if not password:
        return jsonify({"success": False, "message": "Password required"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Get holidays data
    cursor.execute('SELECT * FROM holidays ORDER BY date')
    holidays_data = cursor.fetchall()
    
    conn.close()
    
    # Format data for response
    formatted_data = []
    for record in holidays_data:
        formatted_data.append({
            'id': record[0],
            'date': record[1],
            'name': record[2],
            'paid': bool(record[3])
        })
    
    return jsonify({
        "success": True,
        "data": formatted_data
    })

# Add holiday
@app.route('/api/add_holiday', methods=['POST'])
def add_holiday():
    data = request.json
    password = data.get('password')
    date = data.get('date')
    name = data.get('name')
    paid = data.get('paid', True)
    
    if not password or not date or not name:
        return jsonify({"success": False, "message": "Missing required fields"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Add holiday
    cursor.execute('''
    INSERT INTO holidays (date, name, paid)
    VALUES (?, ?, ?)
    ''', (date, name, paid))
    
    conn.commit()
    conn.close()
    
    log_admin_action(password, f"Added new holiday: {name} on {date}")
    return jsonify({"success": True, "message": "Holiday added successfully"})

# Get leave requests
@app.route('/api/get_leave_requests', methods=['POST'])
def get_leave_requests():
    data = request.json
    password = data.get('password')
    
    if not password:
        return jsonify({"success": False, "message": "Password required"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Get leave requests data
    cursor.execute('''
    SELECT lr.id, lr.staff_code, s.name, lr.start_date, lr.end_date, lr.reason, lr.status, lr.approved_by, lr.approval_date
    FROM leave_requests lr
    JOIN staff s ON lr.staff_code = s.staff_code
    ORDER BY lr.id DESC
    ''')
    leave_data = cursor.fetchall()
    
    conn.close()
    
    # Format data for response
    formatted_data = []
    for record in leave_data:
        formatted_data.append({
            'id': record[0],
            'staff_code': record[1],
            'name': record[2],
            'start_date': record[3],
            'end_date': record[4],
            'reason': record[5],
            'status': record[6],
            'approved_by': record[7],
            'approval_date': record[8]
        })
    
    return jsonify({
        "success": True,
        "data": formatted_data
    })

# Submit leave request
@app.route('/api/submit_leave_request', methods=['POST'])
def submit_leave_request():
    data = request.json
    staff_code = data.get('staff_code')
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    reason = data.get('reason', '')
    
    if not staff_code or not start_date or not end_date:
        return jsonify({"success": False, "message": "Missing required fields"})
    
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    
    # Check if staff exists
    cursor.execute('SELECT * FROM staff WHERE staff_code = ?', (staff_code,))
    staff = cursor.fetchone()
    
    if not staff:
        conn.close()
        return jsonify({"success": False, "message": "Invalid staff code"})
    
    # Add leave request
    cursor.execute('''
    INSERT INTO leave_requests (staff_code, start_date, end_date, reason)
    VALUES (?, ?, ?, ?)
    ''', (staff_code, start_date, end_date, reason))
    
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "message": "Leave request submitted successfully"})

# Approve/reject leave request
@app.route('/api/update_leave_request', methods=['POST'])
def update_leave_request():
    data = request.json
    password = data.get('password')
    request_id = data.get('request_id')
    status = data.get('status')  # 'approved' or 'rejected'
    
    if not password or not request_id or not status:
        return jsonify({"success": False, "message": "Missing required fields"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Get request details for logging
    cursor.execute('''
    SELECT lr.staff_code, s.name, lr.start_date, lr.end_date
    FROM leave_requests lr
    JOIN staff s ON lr.staff_code = s.staff_code
    WHERE lr.id = ?
    ''', (request_id,))
    request_data = cursor.fetchone()
    
    if not request_data:
        conn.close()
        return jsonify({"success": False, "message": "Request not found"})
    
    # Update request
    cursor.execute('''
    UPDATE leave_requests 
    SET status = ?, approved_by = ?, approval_date = ?
    WHERE id = ?
    ''', (status, "admin", datetime.now().strftime('%Y-%m-%d %H:%M:%S'), request_id))
    
    conn.commit()
    conn.close()
    
    # Log the action
    log_details = f"Leave request {status} for {request_data[1]} ({request_data[0]}) "
    log_details += f"from {request_data[2]} to {request_data[3]}"
    log_admin_action(password, log_details)
    
    return jsonify({"success": True, "message": f"Leave request {status} successfully"})

# Add this endpoint to support both GET and POST requests for staff data
@app.route('/api/get_staff_data', methods=['GET', 'POST'])
def get_staff_data():
    # This is just an alias to the existing get_staff function
    return get_staff()

# --- ADD THIS FOR SHIFT EDIT/DELETE ---

@app.route('/api/edit_shift', methods=['POST'])
def edit_shift():
    data = request.json
    password = data.get('password')
    shift_id = data.get('id')
    name = data.get('name')
    start_time = data.get('start_time')
    end_time = data.get('end_time')

    if not all([password, shift_id, name, start_time, end_time]):
        return jsonify({"success": False, "message": "Missing required fields"}), 400

    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"}), 401
    
    # Update shift
    cursor.execute('''
    UPDATE shifts SET name = ?, start_time = ?, end_time = ?
    WHERE id = ?
    ''', (name, start_time, end_time, shift_id))
    
    conn.commit()
    conn.close()
    
    log_admin_action(password, f"Edited shift ID: {shift_id}")
    return jsonify({"success": True, "message": "Shift updated successfully"})

@app.route('/api/delete_shift', methods=['POST'])
def delete_shift():
    data = request.json
    password = data.get('password')
    shift_id = data.get('id')

    if not password or not shift_id:
        return jsonify({"success": False, "message": "Missing required fields"}), 400

    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"}), 401
    
    # Delete shift
    cursor.execute('DELETE FROM shifts WHERE id = ?', (shift_id,))
    
    conn.commit()
    conn.close()
    
    log_admin_action(password, f"Deleted shift ID: {shift_id}")
    return jsonify({"success": True, "message": "Shift deleted successfully"})

# --- ADD THIS FOR HOLIDAY EDIT/DELETE ---

@app.route('/api/edit_holiday', methods=['POST'])
def edit_holiday():
    data = request.json
    password = data.get('password')
    holiday_id = data.get('id')
    date = data.get('date')
    name = data.get('name')
    paid = data.get('paid', True)

    if not all([password, holiday_id, date, name]):
        return jsonify({"success": False, "message": "Missing required fields"}), 400

    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"}), 401
    
    # Update holiday
    cursor.execute('''
    UPDATE holidays SET date = ?, name = ?, paid = ?
    WHERE id = ?
    ''', (date, name, paid, holiday_id))
    
    conn.commit()
    conn.close()
    
    log_admin_action(password, f"Edited holiday ID: {holiday_id}")
    return jsonify({"success": True, "message": "Holiday updated successfully"})

@app.route('/api/delete_holiday', methods=['POST'])
def delete_holiday():
    data = request.json
    password = data.get('password')
    holiday_id = data.get('id')

    if not password or not holiday_id:
        return jsonify({"success": False, "message": "Missing required fields"}), 400

    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"}), 401
    
    # Delete holiday
    cursor.execute('DELETE FROM holidays WHERE id = ?', (holiday_id,))
    
    conn.commit()
    conn.close()
    
    log_admin_action(password, f"Deleted holiday ID: {holiday_id}")
    return jsonify({"success": True, "message": "Holiday deleted successfully"})

# Admin edit attendance
@app.route('/api/edit_attendance', methods=['POST'])
def edit_attendance():
    data = request.json
    password = data.get('password')
    record_id = data.get('record_id')
    new_clock_in = data.get('clock_in')
    new_clock_out = data.get('clock_out')
    
    if not all([password, record_id]):
        return jsonify({"success": False, "message": "Missing required fields"})

    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})

    # Get original data for logging
    cursor.execute('SELECT staff_code, clock_in, clock_out FROM attendance WHERE id = ?', (record_id,))
    original_data = cursor.fetchone()
    if not original_data:
        conn.close()
        return jsonify({"success": False, "message": "Record not found"})

    # Update the record
    cursor.execute('''
    UPDATE attendance 
    SET clock_in = ?, clock_out = ?
    WHERE id = ?
    ''', (new_clock_in, new_clock_out, record_id))
    
    conn.commit()
    conn.close()

    # Log the action
    log_details = f"Edited attendance record ID {record_id} for {original_data[0]}. "
    log_details += f"Clock-in changed from {original_data[1]} to {new_clock_in}. "
    log_details += f"Clock-out changed from {original_data[2]} to {new_clock_out}."
    log_admin_action(password, log_details)

    return jsonify({"success": True, "message": "Attendance record updated successfully"})

# Admin close open session
@app.route('/api/close_open_session', methods=['POST'])
def close_open_session():
    data = request.json
    password = data.get('password')
    staff_code = data.get('staff_code')
    clock_out_time = data.get('clock_out_time') # Expected format: YYYY-MM-DD HH:MM:SS

    if not all([password, staff_code, clock_out_time]):
        return jsonify({"success": False, "message": "Missing required fields"})

    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})

    # Find the open session
    cursor.execute('''
    SELECT id, clock_in FROM attendance 
    WHERE staff_code = ? AND clock_out IS NULL
    ORDER BY clock_in DESC LIMIT 1
    ''', (staff_code,))
    open_session = cursor.fetchone()

    if not open_session:
        conn.close()
        return jsonify({"success": False, "message": "No open session found for this staff member"})

    # Close the session
    cursor.execute('''
    UPDATE attendance 
    SET clock_out = ?
    WHERE id = ?
    ''', (clock_out_time, open_session[0]))
    
    conn.commit()
    conn.close()

    # Log the action
    log_details = f"Manually closed open session for {staff_code}. "
    log_details += f"Session ID {open_session[0]} clocked out at {clock_out_time}."
    log_admin_action(password, log_details)

    return jsonify({"success": True, "message": "Open session closed successfully"})

# Get staff list
@app.route('/api/get_staff', methods=['POST'])
def get_staff():
    data = request.json
    password = data.get('password')
    
    if not password:
        return jsonify({"success": False, "message": "Password required"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Get staff data
    cursor.execute('''
    SELECT s.id, s.staff_code, s.name, s.hourly_rate, sh.name as shift_name, 
           s.phone, s.residence, s.email, s.notes
    FROM staff s
    LEFT JOIN shifts sh ON s.shift_id = sh.id
    ''')

    staff_data = cursor.fetchall()
        
    conn.close()
    
    # Format data for response
    formatted_data = []
    for record in staff_data:
        formatted_data.append({
            'id': record[0],
            'staff_code': record[1],
            'name': record[2],
            'hourly_rate': record[3],
            'shift_name': record[4] if record[4] else "No Shift",
            'phone': record[5] or '',
            'residence': record[6] or '',
            'email': record[7] or '',
            'notes': record[8] or ''
        })
    
    return jsonify({
        "success": True,
        "data": formatted_data
    })

# Add staff
@app.route('/api/add_staff', methods=['POST'])
def add_staff():
    data = request.json
    password = data.get('password')
    staff_code = data.get('staff_code')
    name = data.get('name')
    hourly_rate = data.get('hourly_rate', 0)
    shift_id = data.get('shift_id')
    
    if not password or not staff_code or not name:
        return jsonify({"success": False, "message": "Missing required fields"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Check if staff already exists
    cursor.execute('SELECT * FROM staff WHERE staff_code = ?', (staff_code,))
    if cursor.fetchone():
        conn.close()
        return jsonify({"success": False, "message": "Staff code already exists"})
    
    # Add staff
    phone = data.get('phone', '')
    residence = data.get('residence', '')
    email = data.get('email', '')
    notes = data.get('notes', '')

    arabic_code = data.get('arabic_code', '')
    cursor.execute('''
    INSERT INTO staff (staff_code, arabic_code, name, hourly_rate, shift_id, phone, residence, email, notes)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (staff_code, arabic_code, name, hourly_rate, shift_id, phone, residence, email, notes))
    
    conn.commit()
    conn.close()
    
    log_admin_action(password, f"Added new staff member: {name} ({staff_code})")
    return jsonify({"success": True, "message": "Staff added successfully"})

# Update staff
@app.route('/api/update_staff', methods=['POST'])
def update_staff():
    data = request.json
    password = data.get('password')
    staff_code = data.get('staff_code')
    
    if not password or not staff_code:
        return jsonify({"success": False, "message": "Missing required fields"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Check if user has permission to edit this staff
    # Get the requesting user's info
    cursor.execute('SELECT * FROM users WHERE password = ?', (hashed_password,))
    requesting_user = cursor.fetchone()
    
    if requesting_user:
        user_priority = requesting_user[3]  # priority column
        
        # Get target staff's associated user (if exists)
        cursor.execute('SELECT * FROM users WHERE staff_code = ?', (staff_code,))
        target_user = cursor.fetchone()
        
        # If target has a user account, check if requester has permission
        if target_user and user_priority > 0:  # Not root admin
            target_priority = target_user[3]
            if user_priority >= target_priority:
                conn.close()
                return jsonify({
                    "success": False, 
                    "message": "Insufficient permissions to edit this staff member"
                })
    
    # Update staff
    arabic_code = data.get('arabic_code', '')
    name = data.get('name')
    hourly_rate = data.get('hourly_rate', 0)
    overtime_multiplier = data.get('overtime_multiplier', 1.0)
    shift_id = data.get('shift_id')
    phone = data.get('phone', '')
    residence = data.get('residence', '')
    email = data.get('email', '')
    notes = data.get('notes', '')
    
    cursor.execute('''
    UPDATE staff SET arabic_code = ?, name = ?, hourly_rate = ?, overtime_multiplier = ?, 
                     shift_id = ?, phone = ?, residence = ?, email = ?, notes = ?
    WHERE staff_code = ?
    ''', (arabic_code, name, hourly_rate, overtime_multiplier, shift_id, 
          phone, residence, email, notes, staff_code))
    
    conn.commit()
    conn.close()
    
    log_admin_action(password, f"Updated staff member: {staff_code}")
    return jsonify({"success": True, "message": "Staff updated successfully"})

@app.route('/api/get_printers', methods=['GET'])
def get_printers():
    """Get list of available printers"""
    try:
        import win32print
        printers = []
        for printer in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS):
            printers.append(printer[2])  # Printer name
        return jsonify({"success": True, "printers": printers})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/api/print_barcode', methods=['POST'])
def print_barcode():
    """Print barcode directly to printer"""
    try:
        import win32print
        import win32ui
        from PIL import Image, ImageWin
        import tempfile
        
        data = request.json
        printer_name = data.get('printer_name')
        barcode_base64 = data.get('barcode_image')
        
        if not printer_name or not barcode_base64:
            return jsonify({"success": False, "message": "Missing printer or image data"}), 400
        
        # Decode image
        image_data = base64.b64decode(barcode_base64)
        image = Image.open(BytesIO(image_data))
        
        # Print
        hdc = win32ui.CreateDC()
        hdc.CreatePrinterDC(printer_name)
        hdc.StartDoc("Barcode")
        hdc.StartPage()
        
        # Calculate print dimensions
        dib = ImageWin.Dib(image)
        width, height = image.size
        # Center and scale barcode
        page_width = hdc.GetDeviceCaps(110)  # PHYSICALWIDTH
        page_height = hdc.GetDeviceCaps(111)  # PHYSICALHEIGHT
        scale = 8  # Make it 8x bigger
        scaled_width = width * scale
        scaled_height = height * scale
        x = (page_width - scaled_width) // 2
        y = (page_height - scaled_height) // 2
        dib.draw(hdc.GetHandleOutput(), (x, y, x + scaled_width, y + scaled_height))
        
        hdc.EndPage()
        hdc.EndDoc()
        hdc.DeleteDC()
        
        return jsonify({"success": True, "message": "Printed successfully"})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

# Delete staff
@app.route('/api/delete_staff', methods=['POST'])
def delete_staff():
    data = request.json
    password = data.get('password')
    staff_code = data.get('staff_code')
    
    if not password or not staff_code:
        return jsonify({"success": False, "message": "Missing required fields"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Delete staff
    cursor.execute('DELETE FROM staff WHERE staff_code = ?', (staff_code,))
    
    conn.commit()
    conn.close()
    
    log_admin_action(password, f"Deleted staff member: {staff_code}")
    return jsonify({"success": True, "message": "Staff deleted successfully"})

# Change admin password
@app.route('/api/change_admin_password', methods=['POST'])
def change_admin_password():
    data = request.json
    current_password = data.get('current_password')
    new_password = data.get('new_password')
    
    if not current_password or not new_password:
        return jsonify({"success": False, "message": "Missing required fields"})
    
    # Verify current password
    hashed_current_password = hashlib.sha256(current_password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_current_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid current password"})
    
    # Update password
    hashed_new_password = hashlib.sha256(new_password.encode()).hexdigest()
    cursor.execute('''
    UPDATE admin_settings SET setting_value = ?
    WHERE setting_key = "admin_password"
    ''', (hashed_new_password,))
    
    conn.commit()
    conn.close()
    
    log_admin_action(current_password, "Admin password changed")
    return jsonify({"success": True, "message": "Password changed successfully"})

# Get audit log
@app.route('/api/get_audit_log', methods=['POST'])
def get_audit_log():
    data = request.json
    password = data.get('password')

    if not password:
        return jsonify({"success": False, "message": "Password required"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})

    cursor.execute('SELECT action_timestamp, action_details FROM audit_log ORDER BY action_timestamp DESC')
    log_data = cursor.fetchall()
    conn.close()

    formatted_data = [{'timestamp': row[0], 'details': row[1]} for row in log_data]

    return jsonify({"success": True, "data": formatted_data})

# Generate Excel file
@app.route('/api/generate_excel', methods=['POST'])
def generate_excel():
    data = request.json
    password = data.get('password')
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    selected_ids = data.get('selected_ids', [])
    
    if not password:
        return jsonify({"success": False, "message": "Password required"})
    
    # Verify admin password
    hashed_password = hashlib.sha256(password.encode()).hexdigest()
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM admin_settings WHERE setting_key = "admin_password"')
    result = cursor.fetchone()
    
    if not result or result[2] != hashed_password:
        conn.close()
        return jsonify({"success": False, "message": "Invalid password"})
    
    # Parse dates
    if start_date:
        start_date = parser.parse(start_date)
    else:
        start_date = datetime(1970, 1, 1)
    
    if end_date:
        end_date = parser.parse(end_date)
        # Add one day to include the end date
        end_date = end_date + timedelta(days=1)
    else:
        end_date = datetime.now()
    
    # Build query
    query = '''
    SELECT a.id, a.staff_code, s.name, a.clock_in, a.clock_out, a.notes, s.hourly_rate, a.session_type
    FROM attendance a
    JOIN staff s ON a.staff_code = s.staff_code
    WHERE a.clock_in >= ? AND a.clock_in < ?
    '''
    params = [start_date, end_date]
    
    if selected_ids:
        placeholders = ','.join(['?' for _ in selected_ids])
        query += f' AND a.id IN ({placeholders})'
        params.extend(selected_ids)
    
    query += ' ORDER BY a.clock_in DESC'
    
    # Get attendance data
    cursor.execute(query, params)
    attendance_data = cursor.fetchall()
    
    conn.close()
    
    # Create DataFrame
    df = pd.DataFrame(attendance_data, columns=[
        'ID', 'Staff Code', 'Name', 'Clock In', 'Clock Out', 'Notes', 'Hourly Rate', 'Session Type'
    ])
    
    # Calculate hours and earnings
    df['Hours'] = df.apply(lambda row: 
        round((datetime.fromisoformat(row['Clock Out']) - datetime.fromisoformat(row['Clock In'])).total_seconds() / 3600, 2) 
        if row['Clock Out'] else 0, axis=1)
    df['Earnings'] = df.apply(lambda row: row['Hours'] * row['Hourly Rate'] if row['Session Type'] == 'work' else 0, axis=1)
    
    # Create Excel file in memory
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, sheet_name='Attendance', index=False)
        
        # Get the workbook and worksheet objects
        workbook = writer.book
        worksheet = writer.sheets['Attendance']
        
        # Add some formatting
        header_format = workbook.add_format({
            'bold': True,
            'text_wrap': True,
            'valign': 'top',
            'fg_color': '#D7E4BC',
            'border': 1
        })
        
        # Apply the header format
        for col_num, value in enumerate(df.columns.values):
            worksheet.write(0, col_num, value, header_format)
        
        # Adjust column widths
        for i, col in enumerate(df.columns):
            max_len = max(
                df[col].astype(str).map(len).max(),  # len of largest item
                len(str(col))                         # len of column name/header
            )
            worksheet.set_column(i, i, min(max_len + 2, 50))  # Add a little extra space
        
        # Add a summary sheet
        summary_data = df.groupby(['Staff Code', 'Name']).agg({
            'Hours': 'sum',
            'Earnings': 'sum'
        }).reset_index()
        
        summary_data.to_excel(writer, sheet_name='Summary', index=False)
        
        # Format summary sheet
        summary_worksheet = writer.sheets['Summary']
        for col_num, value in enumerate(summary_data.columns.values):
            summary_worksheet.write(0, col_num, value, header_format)
        
        for i, col in enumerate(summary_data.columns):
            max_len = max(
                summary_data[col].astype(str).map(len).max(),
                len(str(col))
            )
            summary_worksheet.set_column(i, i, min(max_len + 2, 50))
    
    output.seek(0)
    
    # Convert to base64 for sending
    excel_data = base64.b64encode(output.read()).decode('utf-8')
    
    return jsonify({
        "success": True,
        "excel_data": excel_data,
        "filename": f"attendance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    })

@app.route('/api/save_clockout_archive', methods=['POST'])
def save_clockout_archive():
    """Auto-save clock-out preview image + metadata"""
    try:
        data = request.get_json()
        staff_code = data.get('staff_code')
        image_base64 = data.get('image_data')
        metadata = data.get('metadata')
        
        if not all([staff_code, image_base64, metadata]):
            return jsonify({"success": False, "message": "Missing data"}), 400
        
        # Create directory structure
        base_dir = os.path.join('server_data', 'clockouts', staff_code)
        os.makedirs(base_dir, exist_ok=True)
        
        # Get next archive number
        existing_files = [f for f in os.listdir(base_dir) if f.endswith('.png')]
        next_num = len(existing_files) + 1
        file_prefix = f"{next_num:05d}"
        
        # Save PNG image
        image_path = os.path.join(base_dir, f"{file_prefix}.png")
        image_bytes = base64.b64decode(image_base64)
        with open(image_path, 'wb') as f:
            f.write(image_bytes)
        
        # Save JSON metadata
        json_path = os.path.join(base_dir, f"{file_prefix}.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
        
        return jsonify({"success": True, "archive_number": next_num})
    
    except Exception as e:
        print(f"Archive save error: {e}")
        return jsonify({"success": False, "message": str(e)}), 500
    
# Get server info
@app.route('/api/server_info', methods=['GET'])
def server_info():
    return jsonify({
        "success": True,
        "message": "Attendance Server is running",
        "version": "2.0.0"
    })

@app.route('/api/save_crm_credentials', methods=['POST'])
def save_crm_credentials():
    data = request.json
    url, db, username, password = data.get("url"), data.get("db"), data.get("username"), data.get("password")
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute("DELETE FROM crm_credentials")  # only one entry
    cursor.execute("INSERT INTO crm_credentials (url, db, username, password) VALUES (?, ?, ?, ?)", (url, db, username, password))
    conn.commit(); conn.close()
    return jsonify({"success": True})

@app.route('/api/get_crm_credentials', methods=['GET'])
def get_crm_credentials():
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute("SELECT url, db, username, password FROM crm_credentials LIMIT 1")
    row = cursor.fetchone()
    conn.close()
    if not row:
        return jsonify({"success": False, "message": "No credentials found"})
    return jsonify({"success": True, "credentials": {"url": row[0], "db": row[1], "username": row[2], "password": row[3]}})

def backup_database():
    """Create a backup of the database"""
    try:
        # Create backup directory if it doesn't exist
        if not os.path.exists('backups'):
            os.makedirs('backups')
        
        # Create backup filename with timestamp
        backup_filename = f"backups/attendance_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        
        # Copy the database file
        import shutil
        shutil.copy2('attendance.db', backup_filename)
        
        print(f"Database backed up to {backup_filename}")
        
        # Keep only the last 10 backups
        backups = sorted([f for f in os.listdir('backups') if f.startswith('attendance_backup_')])
        if len(backups) > 10:
            for old_backup in backups[:-10]:
                os.remove(f"backups/{old_backup}")
                print(f"Removed old backup: {old_backup}")
    except Exception as e:
        print(f"Error backing up database: {e}")

def run_server():
    """Run the Flask server"""
    app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)

ICON_BASE64 ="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".strip()

def create_image_from_base64(b64_string):
    """Create a PIL Image from base64 string"""
    image_data = base64.b64decode(b64_string)
    return Image.open(BytesIO(image_data))

def on_quit(icon, item):
    """Function to handle quitting the application"""
    global running
    running = False
    icon.stop()

def setup_tray_icon():
    # Create image from base64
    image = create_image_from_base64(ICON_BASE64)
    
    # Create menu
    menu = pystray.Menu(
        pystray.MenuItem("Show Server", lambda icon, item: webbrowser.open(f"http://127.0.0.1:{PORT}")),
        pystray.MenuItem("Quit", on_quit)
    )
    
    # Create icon
    icon = pystray.Icon("attendance_server", image, menu=menu)
    return icon




from crmtest import CrmFrame
import tkinter as tk
from tkinter import ttk

def launch_server_gui():
    root = tk.Tk()
    root.title("Server Control Panel")
    root.geometry("900x600")

    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True)

    # Normal server info tab
    server_tab = ttk.Frame(notebook)
    notebook.add(server_tab, text="Server Monitor")
    ttk.Label(server_tab, text="Server is running...", font=("Arial", 14)).pack(pady=20)

    # CRM Tab
    crm_tab = ttk.Frame(notebook)
    notebook.add(crm_tab, text="CRM")
    crm_frame = CrmFrame(crm_tab, server_url="http://localhost:5000")
    crm_frame.pack(fill="both", expand=True)

    root.mainloop()


def main():
    """Optimized main function with better startup"""
    global running
    
    print("=" * 60)
    print("🚀 Starting Attendance & Product Management Server")
    print("=" * 60)
    
    # Initialize database
    print("[1/4] Initializing database...")
    init_db()
    print("✓ Database initialized")
    
    # Initialize sentence transformers (non-blocking)
    print("[2/4] Loading AI models...")
    threading.Thread(target=initialize_sentence_transformers, daemon=True).start()
    
    # Initialize products database
    print("[3/4] Initializing product scanner...")
    try:
        from product_scanner import init_db as init_products_db
        init_products_db()
        print("✓ Product scanner initialized")
    except Exception as e:
        print(f"⚠ Product scanner initialization failed: {e}")
    
    # Schedule daily backup at 2 AM
    print("[4/4] Setting up automated backup...")
    schedule.every().day.at("02:00").do(backup_database)
    print("✓ Backup scheduled for 2:00 AM daily")
    
    # Start server in a separate thread
    server_thread = threading.Thread(target=run_server)
    server_thread.daemon = True
    server_thread.start()
    
    # Run schedule checker
    def run_schedule():
        while running:
            schedule.run_pending()
            time.sleep(60)
    
    schedule_thread = threading.Thread(target=run_schedule)
    schedule_thread.daemon = True
    schedule_thread.start()
    
    print("\n" + "=" * 60)
    print("✅ Server is running!")
    print(f"📡 Local:   http://localhost:5000")
    
    # Try to get and display local IP
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
        print(f"🌐 Network: http://{local_ip}:5000")
    except:
        pass
    
    print("=" * 60)
    print("\n💡 Tip: Minimize this window to system tray")
    print("❌ Right-click tray icon to quit\n")

    

# ===================================================================
# ADD THIS CODE TO THE VERY END OF server.py
# ===================================================================

if __name__ == "__main__":
    import sys
    
    # Flag to prevent duplicate tray icons
    _tray_icon_created = False
    
    def quit_app(icon, item):
        """Properly shutdown the server and the tray icon."""
        global running
        print("\n🛑 Shutting down server...")
        running = False
        
        # Stop Flask server gracefully
        try:
            import os
            import signal
            os.kill(os.getpid(), signal.SIGINT)
        except:
            pass

        # Stop icon
        try:
            icon.stop()
        except:
            pass
        
        # Force exit after 2 seconds
        threading.Timer(2.0, lambda: os._exit(0)).start()

    def show_info(icon, item):
        """Show server information"""
        try:
            import tkinter as tk
            from tkinter import messagebox
            
            root = tk.Tk()
            root.withdraw()
            
            # Get server IP
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.connect(("8.8.8.8", 80))
                local_ip = s.getsockname()[0]
                s.close()
                server_info = f"Server is running at:\n\nLocal: http://localhost:{PORT}\nNetwork: http://{local_ip}:{PORT}"
            except:
                server_info = f"Server is running at:\n\nhttp://localhost:{PORT}"
            
            messagebox.showinfo("Server Information", server_info)
            root.destroy()
        except:
            pass

    # Create tray icon ONCE
    if not _tray_icon_created:
        try:
            image = create_image_from_base64(ICON_BASE64)
        except:
            # Fallback to simple colored image
            image = Image.new("RGB", (64, 64), color=(52, 152, 219))
        
        menu = pystray.Menu(
            pystray.MenuItem("📊 Server Info", show_info),
            pystray.MenuItem("❌ Quit Server", quit_app)
        )
        
        icon = pystray.Icon("attendance_server", image, "Attendance Server", menu=menu)
        _tray_icon_created = True
    
    # Start server in separate thread
    server_thread = threading.Thread(target=main, daemon=True)
    server_thread.start()
    
    # Run tray icon (blocking)
    print("💻 Starting system tray icon...")
    try:
        icon.run()
    except KeyboardInterrupt:
        print("\n🛑 Server stopped by user")
        running = False
