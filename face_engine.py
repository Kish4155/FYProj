import os
import cv2
import json
import base64
import numpy as np
import torch
import torchvision.models as models
import torchvision.transforms as transforms
from PIL import Image
import io

class FaceRecognitionEngine:
    def __init__(self):
        # 1. Face Detector (OpenCV Haar Cascade)
        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        self.face_cascade = cv2.CascadeClassifier(cascade_path)
        
        # 2. PyTorch Deep Feature Extractor
        print("[FaceEngine] Loading Deep Feature Extractor Model (MobileNetV3)...")
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        
        weights = models.MobileNet_V3_Small_Weights.DEFAULT
        self.model = models.mobilenet_v3_small(weights=weights)
        self.model.classifier = torch.nn.Identity() # Output 576-dim deep feature embedding
        self.model.to(self.device)
        self.model.eval()
        
        # Normalization transform for Deep CNN
        self.transform = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
        ])
        
        import threading
        self.lock = threading.Lock()
        self.match_threshold = 0.68  # Cosine similarity threshold for positive recognition
        print(f"[FaceEngine] Initialized successfully on device: {self.device}")

    def detect_faces(self, image_bgr):
        """Detect all face bounding boxes in an OpenCV BGR image."""
        if image_bgr is None or image_bgr.size == 0:
            return []
        
        try:
            gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
            # Equalize histogram for robustness against lighting variations
            gray = cv2.equalizeHist(gray)
            
            with self.lock:
                faces = self.face_cascade.detectMultiScale(
                    gray,
                    scaleFactor=1.15,
                    minNeighbors=5,
                    minSize=(40, 40),
                    flags=cv2.CASCADE_SCALE_IMAGE
                )
            if len(faces) == 0:
                return []
            return faces
        except Exception as e:
            return []

    def extract_embedding(self, face_chip_bgr):
        """Extract a 576-dimensional L2-normalized feature vector from a cropped face image."""
        if face_chip_bgr is None or face_chip_bgr.size == 0:
            return None
        
        try:
            face_rgb = cv2.cvtColor(face_chip_bgr, cv2.COLOR_BGR2RGB)
            tensor = self.transform(face_rgb).unsqueeze(0).to(self.device)
            
            with self.lock:
                with torch.no_grad():
                    feat = self.model(tensor)
                    emb = feat.cpu().numpy().flatten()
                    norm = np.linalg.norm(emb)
                    if norm > 0:
                        emb = emb / norm
                    return emb
        except Exception as e:
            return None

    def enroll_face_from_image(self, image_bgr, save_dir, student_roll):
        """Process an image for enrollment, extract embedding and save cropped portrait."""
        faces = self.detect_faces(image_bgr)
        if len(faces) == 0:
            return False, "No face detected in image. Please ensure good lighting and face the camera directly.", None, None
        
        # Pick largest face
        faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
        x, y, w, h = faces[0]
        
        # Add slight padding around face
        h_img, w_img = image_bgr.shape[:2]
        pad_x = int(w * 0.15)
        pad_y = int(h * 0.15)
        
        x1 = max(0, x - pad_x)
        y1 = max(0, y - pad_y)
        x2 = min(w_img, x + w + pad_x)
        y2 = min(h_img, y + h + pad_y)
        
        face_crop = image_bgr[y1:y2, x1:x2]
        embedding = self.extract_embedding(face_crop)
        
        if embedding is None:
            return False, "Failed to compute facial feature vector.", None, None
        
        # Save portrait
        os.makedirs(save_dir, exist_ok=True)
        filename = f"{student_roll}_{int(os.times().system * 1000)}.jpg"
        photo_path = os.path.join(save_dir, filename)
        cv2.imwrite(photo_path, face_crop)
        
        return True, "Face enrolled successfully!", embedding.tolist(), filename

    def match_face(self, query_emb, enrolled_students):
        """
        Compare query embedding with enrolled students using cosine similarity.
        enrolled_students is a list of dicts: [{'id': ..., 'name': ..., 'roll_no': ..., 'department': ..., 'embedding': np.array}]
        """
        if query_emb is None or len(enrolled_students) == 0:
            return None, 0.0
        
        best_match = None
        best_score = -1.0
        
        for student in enrolled_students:
            target_emb = student.get('embedding_vec')
            if target_emb is None:
                continue
            
            # Cosine similarity between unit vectors is simple dot product
            sim = float(np.dot(query_emb, target_emb))
            if sim > best_score:
                best_score = sim
                best_match = student
                
        if best_score >= self.match_threshold:
            return best_match, best_score
        else:
            return None, max(0.0, best_score)

    def draw_hud(self, frame, detections, camera_name="CAMERA FEED", mode="ALL"):
        """Draw aesthetic Cyberpunk / Industrial Campus-Eye HUD on the camera stream."""
        h, w = frame.shape[:2]
        overlay = frame.copy()
        
        # Draw tech border/frame corners
        border_color = (80, 70, 45) # Subtle dark gold/cyan
        cv2.rectangle(frame, (10, 10), (w - 10, h - 10), border_color, 1)
        
        # Draw detections
        for det in detections:
            x, y, box_w, box_h = det['box']
            is_match = det['is_match']
            student = det.get('student')
            score = det.get('score', 0.0)
            
            if is_match and student:
                # Cyan/Emerald for recognized student
                color = (214, 227, 95) # BGR (Cyan/Teal: #5fe3d6 -> RGB(95, 227, 214))
                label = f"{student['name']} ({int(score * 100)}%)"
                sub_label = f"{student['roll_no']} | {student['department'][:12]}"
            else:
                # Coral/Red for unrecognized/unknown
                color = (99, 93, 239) # BGR (Coral Red: #ef5d63 -> RGB(239, 93, 99))
                label = f"UNKNOWN ({int(score * 100)}%)"
                sub_label = "NOT REGISTERED"
            
            # Main box with tech corners
            cv2.rectangle(frame, (x, y), (x + box_w, y + box_h), color, 2)
            
            # Corner accents
            c_len = min(16, box_w // 4, box_h // 4)
            # Top-Left
            cv2.line(frame, (x, y), (x + c_len, y), color, 3)
            cv2.line(frame, (x, y), (x, y + c_len), color, 3)
            # Top-Right
            cv2.line(frame, (x + box_w, y), (x + box_w - c_len, y), color, 3)
            cv2.line(frame, (x + box_w, y), (x + box_w, y + c_len), color, 3)
            # Bottom-Left
            cv2.line(frame, (x, y + box_h), (x + c_len, y + box_h), color, 3)
            cv2.line(frame, (x, y + box_h), (x, y + box_h - c_len), color, 3)
            # Bottom-Right
            cv2.line(frame, (x + box_w, y + box_h), (x + box_w - c_len, y + box_h), color, 3)
            cv2.line(frame, (x + box_w, y + box_h), (x + box_w, y + box_h - c_len), color, 3)
            
            # Tag background badge
            tag_y = max(35, y - 10)
            tag_w = max(180, int(len(label) * 9.5))
            cv2.rectangle(frame, (x, tag_y - 26), (x + tag_w, tag_y + 8), (18, 21, 28), -1)
            cv2.rectangle(frame, (x, tag_y - 26), (x + tag_w, tag_y + 8), color, 1)
            
            # Label texts
            cv2.putText(frame, label, (x + 6, tag_y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
            cv2.putText(frame, sub_label, (x + 6, tag_y + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.35, color, 1, cv2.LINE_AA)

        # Header HUD
        cv2.rectangle(frame, (0, 0), (w, 32), (18, 21, 28), -1)
        cv2.line(frame, (0, 32), (w, 32), (40, 48, 60), 1)
        
        # Status blink dot (Red live indicator)
        cv2.circle(frame, (20, 16), 5, (99, 93, 239), -1)
        hud_title = f"CAMPUS-EYE // {camera_name.upper()} [{mode.upper()}]"
        cv2.putText(frame, hud_title, (34, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (220, 225, 235), 1, cv2.LINE_AA)
        
        # People counter on top right
        counter_txt = f"FACES: {len(detections)}"
        cv2.putText(frame, counter_txt, (w - 110, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (95, 227, 214), 1, cv2.LINE_AA)

        return frame

# Singleton engine instance
engine = FaceRecognitionEngine()
