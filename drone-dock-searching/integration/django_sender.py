
import requests
import uuid
from datetime import datetime, timezone


# ==========================================
# 1. KONFIGURASI DJANGO API
# ==========================================

API_URL = "http://127.0.0.1:8000/api/telemetry/"


# ==========================================
# 2. MENGIRIM DATA TELEMETRY
# ==========================================

def kirim_telemetry(
    dock_id,
    confidence,
    detection_status="detected"
):

    warna_dock = {
        "DOCK-001": "red",
        "DOCK-002": "blue",
        "DOCK-003": "yellow"
    }

    if dock_id not in warna_dock:
        print("Dock ID tidak dikenal!")
        return False

    payload = {
        "event_id": str(uuid.uuid4()),
        "station": dock_id,
        "station_id": dock_id,
        "module": "dock_detection",

        "data": {
            "confidence": float(confidence),
            "dock_color": warna_dock[dock_id],
            "detection_status": detection_status
        },

        "recorded_at": datetime.now(
            timezone.utc
        ).isoformat()
    }

    try:

        response = requests.post(
            API_URL,
            json=payload,
            timeout=5
        )

        print("\n===== DJANGO TELEMETRY =====")
        print("Dock:", dock_id)
        print("HTTP Status:", response.status_code)
        print("Response:", response.text)

        response.raise_for_status()

        print("Data berhasil dikirim!")
        return True

    except requests.exceptions.RequestException as error:

        print("Gagal mengirim data ke Django:")
        print(error)

        return False


# ==========================================
# 3. TEST PENGIRIMAN
# ==========================================

if __name__ == "__main__":

    kirim_telemetry(
        dock_id="DOCK-003",
        confidence=0.95,
        detection_status="detected"
    )
