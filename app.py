import os
import io
import time
import json
import base64
import csv
import cv2
import numpy as np
from datetime import datetime, date
from flask import (
    Flask, render_template, request, jsonify, Response, 
    redirect, url_for, send_file, make_response
)
from database import init_db, get_db
from face_engine import engine
from camera_manager import camera_manager

app = Flask(__name__)
app.config['SECRET_KEY'] = 'campus-eye-secret-key-2026'
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024 # 32MB

# Ensure upload folders exist
UPLOAD_FACES_DIR = os.path.join(app.root_path, "static", "uploads", "faces")
UPLOAD_ALERTS_DIR = os.path.join(app.root_path, "static", "uploads", "alerts")
os.makedirs(UPLOAD_FACES_DIR, exist_ok=True)
os.makedirs(UPLOAD_ALERTS_DIR, exist_ok=True)

# Initialize Database and Camera Streams
with app.app_context():
    init_db()
    camera_manager.sync_cameras()

# ----------------- PAGE ROUTES -----------------

@app.route("/")
def index():
    return render_template("index.html", active_page="dashboard")

@app.route("/cameras")
def cameras_page():
    return render_template("cameras.html", active_page="cameras")

@app.route("/students")
def students_page():
    return render_template("students.html", active_page="students")

@app.route("/attendance")
def attendance_page():
    return render_template("attendance.html", active_page="attendance")

@app.route("/alerts")
def alerts_page():
    return render_template("alerts.html", active_page="alerts")

# ----------------- VIDEO STREAMING ROUTE -----------------

def gen_mjpeg_stream(camera_id):
    """MJPEG Frame Generator for live camera feeds."""
    while True:
        stream = camera_manager.get_stream(camera_id)
        if stream:
            frame_bytes = stream.get_jpeg()
            if frame_bytes:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
        time.sleep(0.04)

@app.route("/video_feed/<int:camera_id>")
def video_feed(camera_id):
    """Live streaming endpoint for video element <img src="/video_feed/1">"""
    return Response(gen_mjpeg_stream(camera_id),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

# ----------------- CAMERA MANAGEMENT APIS -----------------

@app.route("/api/cameras/detect", methods=["GET"])
def api_detect_cameras():
    """Scans host machine for connected hardware cameras (Webcams)."""
    devices = camera_manager.detect_hardware_cameras()
    return jsonify({"success": True, "devices": devices})

@app.route("/api/cameras", methods=["GET"])
def api_get_cameras():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM cameras ORDER BY id ASC")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    
    # Enrich with live stats
    for c in rows:
        stream = camera_manager.get_stream(c['id'])
        c['live_stats'] = stream.latest_stats if stream else {"status": "Offline", "fps": 0, "faces_count": 0}
    
    return jsonify({"success": True, "cameras": rows})

@app.route("/api/cameras", methods=["POST"])
def api_add_camera():
    data = request.json or request.form
    name = data.get("name", "New Camera")
    source_type = data.get("source_type", "device") # 'device', 'ip', 'simulated'
    source_url = data.get("source_url", "0")
    location = data.get("location", "Campus Zone")
    detection_mode = data.get("detection_mode", "all")
    capacity_limit = int(data.get("capacity_limit", 10))

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO cameras (name, source_type, source_url, location, status, detection_mode, capacity_limit)
    VALUES (?, ?, ?, ?, 'Active', ?, ?)
    """, (name, source_type, source_url, location, detection_mode, capacity_limit))
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()

    camera_manager.sync_cameras()
    return jsonify({"success": True, "message": "Camera allotted and initialized successfully!", "id": new_id})

@app.route("/api/cameras/<int:camera_id>/toggle", methods=["POST"])
def api_toggle_camera(camera_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT status FROM cameras WHERE id=?", (camera_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return jsonify({"success": False, "error": "Camera not found"}), 404
    
    new_status = "Inactive" if row['status'] == "Active" else "Active"
    cursor.execute("UPDATE cameras SET status=? WHERE id=?", (new_status, camera_id))
    conn.commit()
    conn.close()

    camera_manager.sync_cameras()
    return jsonify({"success": True, "status": new_status})

@app.route("/api/cameras/<int:camera_id>/mode", methods=["POST"])
def api_set_camera_mode(camera_id):
    data = request.json or {}
    mode = data.get("detection_mode", "all")
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE cameras SET detection_mode=? WHERE id=?", (mode, camera_id))
    conn.commit()
    conn.close()

    camera_manager.restart_camera(camera_id)
    return jsonify({"success": True, "detection_mode": mode})

@app.route("/api/cameras/<int:camera_id>", methods=["DELETE"])
def api_delete_camera(camera_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM cameras WHERE id=?", (camera_id,))
    conn.commit()
    conn.close()

    camera_manager.sync_cameras()
    return jsonify({"success": True, "message": "Camera removed"})

# ----------------- STUDENT & FACE ENROLLMENT APIS -----------------

@app.route("/api/students", methods=["GET"])
def api_get_students():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, roll_no, department, status, photo_path, face_enrolled, created_at FROM students ORDER BY id DESC")
    students = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify({"success": True, "students": students})

@app.route("/api/students/enroll", methods=["POST"])
def api_enroll_student():
    """
    Receives student details along with face photo (Webcam Base64 data or File Upload).
    Performs face detection and extracts PyTorch deep facial embeddings.
    """
    name = request.form.get("name", "").strip()
    roll_no = request.form.get("roll_no", "").strip().upper()
    department = request.form.get("department", "Computer Science")
    status = request.form.get("status", "Active")
    image_b64 = request.form.get("image_base64")
    
    if not name or not roll_no:
        return jsonify({"success": False, "error": "Name and Roll Number are required."}), 400

    image_bgr = None
    
    # 1. Check if image uploaded via file
    if 'photo' in request.files and request.files['photo'].filename != '':
        file = request.files['photo']
        file_bytes = np.frombuffer(file.read(), np.uint8)
        image_bgr = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
    # 2. Check if webcam base64 provided
    elif image_b64:
        try:
            if "," in image_b64:
                image_b64 = image_b64.split(",")[1]
            img_bytes = base64.b64decode(image_b64)
            np_arr = np.frombuffer(img_bytes, np.uint8)
            image_bgr = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        except Exception as e:
            return jsonify({"success": False, "error": f"Invalid base64 image data: {e}"}), 400

    if image_bgr is None:
        return jsonify({"success": False, "error": "Please provide a valid face photo or capture one using webcam."}), 400

    # Real Face Enrollment with Face Recognition Engine
    success, message, embedding, filename = engine.enroll_face_from_image(
        image_bgr, UPLOAD_FACES_DIR, roll_no
    )

    if not success:
        return jsonify({"success": False, "error": message}), 400

    emb_json = json.dumps(embedding) if embedding else None
    photo_rel_path = f"/static/uploads/faces/{filename}" if filename else None

    conn = get_db()
    cursor = conn.cursor()
    
    # Upsert or Insert Student
    try:
        cursor.execute("SELECT id FROM students WHERE roll_no=?", (roll_no,))
        existing = cursor.fetchone()
        if existing:
            cursor.execute("""
            UPDATE students 
            SET name=?, department=?, status=?, photo_path=?, face_embedding=?, face_enrolled=1
            WHERE id=?
            """, (name, department, status, photo_rel_path, emb_json, existing['id']))
            student_id = existing['id']
        else:
            cursor.execute("""
            INSERT INTO students (name, roll_no, department, status, photo_path, face_embedding, face_enrolled)
            VALUES (?, ?, ?, ?, ?, ?, 1)
            """, (name, roll_no, department, status, photo_rel_path, emb_json))
            student_id = cursor.lastrowid
        conn.commit()
    except Exception as e:
        conn.close()
        return jsonify({"success": False, "error": f"Database error: {e}"}), 500
    
    conn.close()
    return jsonify({
        "success": True, 
        "message": f"Student {name} ({roll_no}) face enrolled and registered successfully!",
        "student_id": student_id,
        "photo_path": photo_rel_path
    })

@app.route("/api/students/<int:student_id>/toggle", methods=["POST"])
def api_toggle_student(student_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT status FROM students WHERE id=?", (student_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return jsonify({"success": False, "error": "Student not found"}), 404
    
    new_status = "Inactive" if row['status'] == "Active" else "Active"
    cursor.execute("UPDATE students SET status=? WHERE id=?", (new_status, student_id))
    conn.commit()
    conn.close()
    return jsonify({"success": True, "status": new_status})

@app.route("/api/students/<int:student_id>", methods=["DELETE"])
def api_delete_student(student_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM students WHERE id=?", (student_id,))
    conn.commit()
    conn.close()
    return jsonify({"success": True, "message": "Student deleted"})

# ----------------- CLIENT-SIDE FRAME RECOGNITION (Webcam Test) -----------------

@app.route("/api/recognize_frame", methods=["POST"])
def api_recognize_frame():
    """Endpoint for processing client-side browser webcam video frames in real time."""
    data = request.json or {}
    image_b64 = data.get("image_base64", "")
    camera_id = data.get("camera_id", 1)
    
    if not image_b64:
        return jsonify({"success": False, "error": "No image data"}), 400

    try:
        if "," in image_b64:
            image_b64 = image_b64.split(",")[1]
        img_bytes = base64.b64decode(image_b64)
        np_arr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if frame is None:
            return jsonify({"success": False, "error": "Decode error"}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400

    # Fetch active enrolled students
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, roll_no, department, face_embedding FROM students WHERE status='Active' AND face_enrolled=1")
    rows = cursor.fetchall()
    conn.close()

    enrolled = []
    for r in rows:
        if r['face_embedding']:
            try:
                emb = np.array(json.loads(r['face_embedding']), dtype=np.float32)
                norm = np.linalg.norm(emb)
                if norm > 0:
                    emb = emb / norm
                enrolled.append({
                    'id': r['id'],
                    'name': r['name'],
                    'roll_no': r['roll_no'],
                    'department': r['department'],
                    'embedding_vec': emb
                })
            except Exception:
                pass

    faces = engine.detect_faces(frame)
    results = []

    for (x, y, w, h) in faces:
        pad = int(w * 0.1)
        x1 = max(0, x - pad)
        y1 = max(0, y - pad)
        x2 = min(frame.shape[1], x + w + pad)
        y2 = min(frame.shape[0], y + h + pad)
        face_chip = frame[y1:y2, x1:x2]
        
        query_emb = engine.extract_embedding(face_chip)
        matched, score = engine.match_face(query_emb, enrolled)
        
        if matched:
            results.append({
                "box": [int(x), int(y), int(w), int(h)],
                "matched": True,
                "student_id": matched['id'],
                "name": matched['name'],
                "roll_no": matched['roll_no'],
                "department": matched['department'],
                "confidence": round(score * 100, 1)
            })
            # Log attendance
            try:
                conn2 = get_db()
                cursor2 = conn2.cursor()
                cursor2.execute("""
                INSERT INTO attendance (student_id, camera_id, confidence, method, status)
                VALUES (?, ?, ?, 'Browser Face Scan', 'Present')
                """, (matched['id'], camera_id, float(score)))
                conn2.commit()
                conn2.close()
            except Exception:
                pass
        else:
            results.append({
                "box": [int(x), int(y), int(w), int(h)],
                "matched": False,
                "confidence": round(score * 100, 1)
            })

    return jsonify({
        "success": True,
        "faces_detected": len(faces),
        "detections": results
    })

# ----------------- ATTENDANCE & ALERTS APIS -----------------

@app.route("/api/attendance", methods=["GET"])
def api_get_attendance():
    limit = int(request.args.get("limit", 100))
    dept = request.args.get("department", "")
    
    query = """
    SELECT a.id, a.timestamp, a.confidence, a.method, a.status,
           s.name AS student_name, s.roll_no, s.department, s.photo_path,
           c.name AS camera_name, c.location AS camera_location
    FROM attendance a
    JOIN students s ON a.student_id = s.id
    JOIN cameras c ON a.camera_id = c.id
    """
    params = []
    if dept:
        query += " WHERE s.department = ?"
        params.append(dept)
        
    query += " ORDER BY a.id DESC LIMIT ?"
    params.append(limit)

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(query, params)
    records = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify({"success": True, "records": records})

@app.route("/api/attendance/export", methods=["GET"])
def api_export_attendance():
    """Export attendance ledger as CSV."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT a.id, a.timestamp, s.name, s.roll_no, s.department, c.name AS camera_name, a.confidence, a.method, a.status
    FROM attendance a
    JOIN students s ON a.student_id = s.id
    JOIN cameras c ON a.camera_id = c.id
    ORDER BY a.id DESC
    """)
    rows = cursor.fetchall()
    conn.close()

    si = io.StringIO()
    writer = csv.writer(si)
    writer.writerow(["Log ID", "Timestamp", "Student Name", "Roll Number", "Department", "Camera", "Confidence", "Method", "Status"])
    for r in rows:
        writer.writerow([r[0], r[1], r[2], r[3], r[4], r[5], f"{round(r[6]*100, 1)}%", r[7], r[8]])

    output = make_response(si.getvalue())
    output.headers["Content-Disposition"] = f"attachment; filename=campus_attendance_{date.today().isoformat()}.csv"
    output.headers["Content-type"] = "text/csv"
    return output

@app.route("/api/alerts", methods=["GET"])
def api_get_alerts():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT a.*, c.name AS camera_name, c.location AS camera_location
    FROM alerts a
    JOIN cameras c ON a.camera_id = c.id
    ORDER BY a.id DESC LIMIT 100
    """)
    alerts = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify({"success": True, "alerts": alerts})

@app.route("/api/alerts/<int:alert_id>/resolve", methods=["POST"])
def api_resolve_alert(alert_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE alerts SET is_resolved=1 WHERE id=?", (alert_id,))
    conn.commit()
    conn.close()
    return jsonify({"success": True, "message": "Alert marked as resolved"})

@app.route("/api/stats", methods=["GET"])
def api_get_stats():
    conn = get_db()
    cursor = conn.cursor()
    
    # Active students count
    cursor.execute("SELECT COUNT(*) FROM students WHERE status='Active'")
    total_students = cursor.fetchone()[0]

    # Enrolled faces count
    cursor.execute("SELECT COUNT(*) FROM students WHERE status='Active' AND face_enrolled=1")
    enrolled_students = cursor.fetchone()[0]

    # Active cameras count
    cursor.execute("SELECT COUNT(*) FROM cameras WHERE status='Active'")
    active_cameras = cursor.fetchone()[0]
    
    # Total cameras count
    cursor.execute("SELECT COUNT(*) FROM cameras")
    total_cameras = cursor.fetchone()[0]

    # Today's unique attendees
    today_str = date.today().strftime('%Y-%m-%d')
    cursor.execute("SELECT COUNT(DISTINCT student_id) FROM attendance WHERE DATE(timestamp) = DATE('now', 'localtime')")
    present_today = cursor.fetchone()[0]

    # Unresolved alerts
    cursor.execute("SELECT COUNT(*) FROM alerts WHERE is_resolved=0")
    unresolved_alerts = cursor.fetchone()[0]

    conn.close()

    rate = round((present_today / total_students) * 100) if total_students > 0 else 0

    return jsonify({
        "success": True,
        "total_students": total_students,
        "enrolled_students": enrolled_students,
        "active_cameras": active_cameras,
        "total_cameras": total_cameras,
        "present_today": present_today,
        "attendance_rate": rate,
        "unresolved_alerts": unresolved_alerts
    })

if __name__ == "__main__":
    port = int(os.environ.get('PORT', 5050))
    print("\n" + "="*60)
    print(">> CAMPUS-EYE // AI Surveillance & Face Recognition System")
    print(f">> Local Web App URL: http://127.0.0.1:{port}")
    print("="*60 + "\n")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
