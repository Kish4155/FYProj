import cv2
import threading
import time
import json
import numpy as np
import os
from datetime import datetime, date
from database import get_db
from face_engine import engine

class CameraStream:
    def __init__(self, camera_id, name, source_type, source_url, location, detection_mode, capacity_limit=10):
        self.camera_id = camera_id
        self.name = name
        self.source_type = source_type
        self.source_url = source_url
        self.location = location
        self.detection_mode = detection_mode
        self.capacity_limit = capacity_limit
        
        self.cap = None
        self.running = False
        self.lock = threading.Lock()
        self.latest_jpeg = None
        self.thread = None
        
        # Cooldown trackers to prevent DB flooding
        self.last_attendance_time = {} # student_id -> timestamp
        self.last_alert_time = {}      # alert_type -> timestamp
        self.latest_stats = {"faces_count": 0, "fps": 0, "status": "Initializing"}

    def start(self):
        if not self.running:
            self.running = True
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def stop(self):
        self.running = False
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1.0)
        if self.cap:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None

    def _open_capture(self):
        if self.source_type == "device":
            try:
                idx = int(self.source_url)
                # Use DirectShow on Windows for fast startup
                cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if os.name == 'nt' else cv2.VideoCapture(idx)
                if not cap.isOpened():
                    cap = cv2.VideoCapture(idx)
                if cap.isOpened():
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                    return cap
            except Exception as e:
                print(f"[CameraStream] Error opening device {self.source_url}: {e}")
        elif self.source_type == "ip":
            try:
                cap = cv2.VideoCapture(self.source_url)
                if cap.isOpened():
                    return cap
            except Exception as e:
                print(f"[CameraStream] Error opening IP stream {self.source_url}: {e}")
        return None

    def _generate_simulated_frame(self, frame_idx):
        """Generates dynamic cybernetic campus surveillance test feed if hardware cam not present."""
        w, h = 640, 400
        frame = np.full((h, w, 3), (18, 21, 28), dtype=np.uint8)
        
        # Perspective floor grid
        grid_color = (45, 55, 30)
        for i in range(1, 10):
            y = int(h * 0.45 + (i * i * h * 0.0055))
            cv2.line(frame, (0, y), (w, y), grid_color, 1)
        
        for i in range(-5, 6):
            cv2.line(frame, (w // 2 + i * 40, int(h * 0.45)), (w // 2 + i * 200, h), grid_color, 1)
        
        # Draw tech ambient elements
        cv2.putText(frame, f"SIMULATED FEED: {self.location.upper()}", (30, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (120, 140, 160), 1)
        cv2.putText(frame, "HARDWARE SENSOR STANDBY / MONITORING ENVIRONMENT", (30, 105), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (80, 100, 120), 1)
        
        # Dynamic pulse circle
        pulse = int(abs(np.sin(frame_idx * 0.05)) * 40) + 30
        cv2.circle(frame, (w // 2, h // 2 + 30), pulse, (40, 60, 50), 1)
        cv2.circle(frame, (w // 2, h // 2 + 30), 4, (95, 227, 214), -1)
        
        return frame

    def _get_enrolled_students(self):
        """Fetch all students with enrolled face embeddings from SQLite."""
        try:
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
            return enrolled
        except Exception as e:
            print(f"[CameraStream] DB error fetching enrolled students: {e}")
            return []

    def _log_attendance(self, student_id, confidence):
        now_ts = time.time()
        # Cooldown: log once every 5 minutes per student per camera
        if student_id in self.last_attendance_time:
            if now_ts - self.last_attendance_time[student_id] < 300:
                return
        
        self.last_attendance_time[student_id] = now_ts
        try:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO attendance (student_id, camera_id, confidence, method, status)
            VALUES (?, ?, ?, 'Face Recognition', 'Present')
            """, (student_id, self.camera_id, float(confidence)))
            conn.commit()
            conn.close()
            print(f"[CameraStream] Marked attendance for student ID {student_id} via Camera {self.camera_id}")
        except Exception as e:
            print(f"[CameraStream] Error logging attendance: {e}")

    def _log_alert(self, alert_type, description, confidence, frame=None):
        now_ts = time.time()
        # Cooldown: log once every 45 seconds per alert type
        if alert_type in self.last_alert_time:
            if now_ts - self.last_alert_time[alert_type] < 45:
                return
        
        self.last_alert_time[alert_type] = now_ts
        
        snapshot_filename = None
        if frame is not None:
            try:
                os.makedirs(os.path.join(os.path.dirname(__file__), "static", "uploads", "alerts"), exist_ok=True)
                snapshot_filename = f"alert_cam{self.camera_id}_{int(now_ts)}.jpg"
                save_path = os.path.join(os.path.dirname(__file__), "static", "uploads", "alerts", snapshot_filename)
                cv2.imwrite(save_path, frame)
            except Exception as e:
                print(f"[CameraStream] Snapshot save error: {e}")
                
        try:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO alerts (camera_id, alert_type, description, confidence, snapshot_path, is_resolved)
            VALUES (?, ?, ?, ?, ?, 0)
            """, (self.camera_id, alert_type, description, float(confidence), snapshot_filename))
            conn.commit()
            conn.close()
            print(f"[CameraStream] Raised Alert [{alert_type}] on Camera {self.camera_id}")
        except Exception as e:
            print(f"[CameraStream] Error logging alert: {e}")

    def _run(self):
        self.cap = self._open_capture()
        frame_idx = 0
        last_fps_time = time.time()
        fps_count = 0
        
        # Cache enrolled students periodically
        enrolled_cache = self._get_enrolled_students()
        last_cache_update = time.time()

        while self.running:
            frame_idx += 1
            fps_count += 1
            now = time.time()
            if now - last_fps_time >= 1.0:
                self.latest_stats["fps"] = round(fps_count / (now - last_fps_time), 1)
                fps_count = 0
                last_fps_time = now

            if now - last_cache_update >= 5.0:
                enrolled_cache = self._get_enrolled_students()
                last_cache_update = now

            frame = None
            if self.cap and self.cap.isOpened():
                ret, raw_frame = self.cap.read()
                if ret and raw_frame is not None:
                    frame = raw_frame
                else:
                    # Retry capture connection
                    self.cap.release()
                    time.sleep(0.5)
                    self.cap = self._open_capture()

            if frame is None:
                frame = self._generate_simulated_frame(frame_idx)
                self.latest_stats["status"] = "Simulated / Sensor Feed"
            else:
                self.latest_stats["status"] = "Active Live Stream"

            # Face Detection & Recognition Processing
            detections = []
            if self.detection_mode != "disabled":
                # Process face recognition every 2 frames for top performance
                faces = engine.detect_faces(frame)
                self.latest_stats["faces_count"] = len(faces)
                
                # Check Overcrowding
                if self.detection_mode in ["all", "crowding"] and len(faces) > self.capacity_limit:
                    desc = f"Capacity exceeded at {self.location}. Limit: {self.capacity_limit}, Current: {len(faces)} people."
                    self._log_alert("Crowding", desc, 0.95, frame)

                for (x, y, w, h) in faces:
                    pad = int(w * 0.1)
                    x1 = max(0, x - pad)
                    y1 = max(0, y - pad)
                    x2 = min(frame.shape[1], x + w + pad)
                    y2 = min(frame.shape[0], y + h + pad)
                    face_chip = frame[y1:y2, x1:x2]
                    
                    query_emb = engine.extract_embedding(face_chip)
                    matched_student, score = engine.match_face(query_emb, enrolled_cache)
                    
                    if matched_student:
                        detections.append({
                            'box': (x, y, w, h),
                            'is_match': True,
                            'student': matched_student,
                            'score': score
                        })
                        if self.detection_mode in ["all", "attendance_only"]:
                            self._log_attendance(matched_student['id'], score)
                    else:
                        detections.append({
                            'box': (x, y, w, h),
                            'is_match': False,
                            'student': None,
                            'score': score
                        })
                        if self.detection_mode in ["all", "intruders"]:
                            desc = f"Unregistered face detected at {self.location}."
                            self._log_alert("Unregistered Person", desc, 0.85, frame)

            # Draw HUD
            hud_frame = engine.draw_hud(frame, detections, camera_name=self.name, mode=self.detection_mode)
            
            # Encode JPEG
            ret, jpeg = cv2.imencode('.jpg', hud_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ret:
                with self.lock:
                    self.latest_jpeg = jpeg.tobytes()

            time.sleep(0.03) # ~30 FPS throttle

    def get_jpeg(self):
        with self.lock:
            return self.latest_jpeg


class CameraManager:
    def __init__(self):
        self.streams = {} # camera_id -> CameraStream

    def detect_hardware_cameras(self):
        """Scans hardware indices on host machine to discover connected USB webcams."""
        available = []
        # Test indices 0 to 4
        for idx in range(4):
            try:
                cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if os.name == 'nt' else cv2.VideoCapture(idx)
                if cap is not None and cap.isOpened():
                    ret, _ = cap.read()
                    if ret:
                        available.append({
                            "index": str(idx),
                            "name": f"USB / Integrated Camera (Device {idx})",
                            "status": "Ready to Allot"
                        })
                    cap.release()
            except Exception:
                pass
        return available

    def sync_cameras(self):
        """Loads cameras from database and starts streams."""
        try:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, source_type, source_url, location, status, detection_mode, capacity_limit FROM cameras")
            rows = cursor.fetchall()
            conn.close()

            current_ids = set()
            for r in rows:
                cid = r['id']
                current_ids.add(cid)
                if r['status'] == 'Active':
                    if cid not in self.streams:
                        stream = CameraStream(
                            camera_id=cid,
                            name=r['name'],
                            source_type=r['source_type'],
                            source_url=r['source_url'],
                            location=r['location'],
                            detection_mode=r['detection_mode'],
                            capacity_limit=r['capacity_limit']
                        )
                        stream.start()
                        self.streams[cid] = stream
                else:
                    if cid in self.streams:
                        self.streams[cid].stop()
                        del self.streams[cid]

            # Clean up deleted cameras
            for cid in list(self.streams.keys()):
                if cid not in current_ids:
                    self.streams[cid].stop()
                    del self.streams[cid]
        except Exception as e:
            print(f"[CameraManager] Sync error: {e}")

    def get_stream(self, camera_id):
        return self.streams.get(camera_id)

    def restart_camera(self, camera_id):
        if camera_id in self.streams:
            self.streams[camera_id].stop()
            del self.streams[camera_id]
        self.sync_cameras()

    def shutdown(self):
        for s in self.streams.values():
            s.stop()
        self.streams.clear()

camera_manager = CameraManager()
