
import cv2
from pathlib import Path
from ultralytics import YOLO

# ==========================================
# LOAD MODEL YOLO
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "models" / "flag_detector.pt"

model = YOLO(str(MODEL_PATH))

# ==========================================
# CONNECT CAMERA SERVER
# ==========================================

CAMERA_URL = "http://127.0.0.1:5000/video"

cap = cv2.VideoCapture(CAMERA_URL)

if not cap.isOpened():
    print("Camera Server tidak dapat diakses!")
    print("Pastikan cam_server.py masih berjalan.")
    exit()

print("YOLO Flag Detection aktif.")
print("Tekan Q untuk keluar.")

# ==========================================
# REAL-TIME YOLO DETECTION
# ==========================================

while True:

    ret, frame = cap.read()

    if not ret:
        print("Gagal membaca video Camera Server.")
        break

    # Deteksi bendera menggunakan YOLO
    results = model.predict(
        source=frame,
        conf=0.50,
        verbose=False
    )

    # Gambar bounding box dan label
    annotated_frame = results[0].plot()

    cv2.imshow(
        "Drone Dock Searching - YOLO Detection",
        annotated_frame
    )

    # Tekan Q untuk keluar
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
