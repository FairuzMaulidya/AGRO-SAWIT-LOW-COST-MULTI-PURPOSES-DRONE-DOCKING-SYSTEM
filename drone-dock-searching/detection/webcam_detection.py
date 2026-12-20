
from pathlib import Path
from ultralytics import YOLO

# ==========================================
# LOAD MODEL YOLO
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "models" / "flag_detector.pt"

model = YOLO(str(MODEL_PATH))


# ==========================================
# PEMETAAN WARNA BENDERA KE DOCK
# ==========================================

FLAG_TO_DOCK = {
    "flag_red": "DOCK-001",
    "flag_blue": "DOCK-002",
    "flag_yellow": "DOCK-003"
}


# ==========================================
# FUNGSI DETEKSI DOCK
# ==========================================

def deteksi_dock(frame):

    hasil_deteksi = {}

    results = model.predict(
        source=frame,
        conf=0.50,
        verbose=False
    )

    if not results:
        return hasil_deteksi

    result = results[0]

    if result.boxes is None:
        return hasil_deteksi

    for box in result.boxes:

        class_id = int(box.cls[0].item())
        confidence = float(box.conf[0].item())

        nama_kelas = model.names[class_id]

        # Abaikan kelas yang tidak dikenali
        if nama_kelas not in FLAG_TO_DOCK:
            continue

        dock_id = FLAG_TO_DOCK[nama_kelas]

        koordinat = box.xyxy[0].tolist()

        x1, y1, x2, y2 = map(int, koordinat)

        # Simpan deteksi dengan confidence tertinggi
        if (
            dock_id not in hasil_deteksi
            or confidence > hasil_deteksi[dock_id]["confidence"]
        ):

            hasil_deteksi[dock_id] = {
                "color": nama_kelas.replace("flag_", ""),
                "confidence": confidence,
                "box": (x1, y1, x2, y2)
            }

    return hasil_deteksi
