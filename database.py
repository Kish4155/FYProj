import sqlite3
import json
import numpy as np
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "campus_eye.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    os.makedirs(os.path.join(os.path.dirname(__file__), "static", "uploads", "faces"), exist_ok=True)
    os.makedirs(os.path.join(os.path.dirname(__file__), "static", "uploads", "alerts"), exist_ok=True)
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Students table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        roll_no TEXT UNIQUE NOT NULL,
        department TEXT NOT NULL,
        status TEXT DEFAULT 'Active',
        photo_path TEXT,
        face_embedding TEXT,
        face_enrolled INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # Cameras table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS cameras (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        source_type TEXT DEFAULT 'device', -- 'device', 'ip', 'simulated'
        source_url TEXT NOT NULL, -- '0', '1', 'rtsp://...', 'sim_gate'
        location TEXT NOT NULL,
        status TEXT DEFAULT 'Active', -- 'Active', 'Inactive'
        detection_mode TEXT DEFAULT 'all', -- 'all', 'attendance_only', 'intruders', 'crowding', 'disabled'
        capacity_limit INTEGER DEFAULT 10,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # Attendance table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        camera_id INTEGER NOT NULL,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        confidence REAL DEFAULT 0.0,
        method TEXT DEFAULT 'Face Recognition',
        status TEXT DEFAULT 'Present',
        FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
        FOREIGN KEY (camera_id) REFERENCES cameras(id) ON DELETE CASCADE
    )
    """)
    
    # Alerts table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        camera_id INTEGER NOT NULL,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        alert_type TEXT NOT NULL, -- 'Intruder', 'Crowding', 'Unregistered Person', 'After-Hours Presence'
        description TEXT NOT NULL,
        confidence REAL DEFAULT 0.0,
        snapshot_path TEXT,
        is_resolved INTEGER DEFAULT 0,
        FOREIGN KEY (camera_id) REFERENCES cameras(id) ON DELETE CASCADE
    )
    """)
    
    conn.commit()
    
    # Seed sample cameras if empty
    cursor.execute("SELECT COUNT(*) FROM cameras")
    if cursor.fetchone()[0] == 0:
        cursor.executemany("""
        INSERT INTO cameras (name, source_type, source_url, location, status, detection_mode, capacity_limit)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, [
            ("Main Campus Gate Camera", "device", "0", "Campus Main Entrance", "Active", "all", 20),
            ("Academic Block Corridor", "simulated", "sim_corridor", "Corridor Alpha - Level 1", "Active", "all", 15),
            ("Room 101 AI Lab", "simulated", "sim_classroom", "Room 101 Computer Lab", "Active", "crowding", 5),
            ("Server Room Vault Cam", "simulated", "sim_server", "Data Center Server Room (Restricted)", "Active", "intruders", 2)
        ])
        conn.commit()
        
    # Seed sample students if empty
    cursor.execute("SELECT COUNT(*) FROM students")
    if cursor.fetchone()[0] == 0:
        cursor.executemany("""
        INSERT INTO students (name, roll_no, department, status, face_enrolled)
        VALUES (?, ?, ?, ?, ?)
        """, [
            ("Aarav Sharma", "CS2026001", "Computer Science & Eng", "Active", 0),
            ("Diya Patel", "CS2026002", "Computer Science & Eng", "Active", 0),
            ("Rohan Gupta", "EE2026012", "Electrical Engineering", "Active", 0),
            ("Ananya Iyer", "ME2026045", "Mechanical Engineering", "Active", 0),
            ("Kabir Mehta", "CS2026008", "Computer Science & Eng", "Active", 0),
            ("Ishita Sen", "EC2026024", "Electronics & Comm", "Active", 0),
            ("Neha Verma", "CE2026055", "Civil Engineering", "Inactive", 0)
        ])
        conn.commit()

    conn.close()

if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at", DB_PATH)
