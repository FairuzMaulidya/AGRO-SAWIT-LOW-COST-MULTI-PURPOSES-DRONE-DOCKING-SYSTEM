
import math
import cv2

from detection.webcam_detection import deteksi_dock


# Posisi dock pada koordinat simulasi Pygame
DOCKS = {
    "DOCK-001": {
        "color": "red",
        "position": (150, 150),
        "status": "AVAILABLE"
    },

    "DOCK-002": {
        "color": "blue",
        "position": (750, 150),
        "status": "AVAILABLE"
    },

    "DOCK-003": {
        "color": "yellow",
        "position": (450, 500),
        "status": "AVAILABLE"
    }
}


def hitung_jarak(posisi_drone, posisi_dock):

    x1, y1 = posisi_drone
    x2, y2 = posisi_dock

    jarak = math.sqrt(
        (x2 - x1) ** 2 +
        (y2 - y1) ** 2
    )

    return jarak


def pilih_dock(dock_terdeteksi, posisi_drone):

    kandidat = []

    for dock_id in dock_terdeteksi:

        if dock_id not in DOCKS:
            continue

        dock = DOCKS[dock_id]

        if dock["status"] != "AVAILABLE":
            continue

        jarak = hitung_jarak(
            posisi_drone,
            dock["position"]
        )

        kandidat.append({
            "dock_id": dock_id,
            "color": dock["color"],
            "position": dock["position"],
            "distance": jarak,
            "confidence": dock_terdeteksi[dock_id]["confidence"]
        })

    if not kandidat:
        return None

    # Pilih dock dengan jarak virtual paling dekat
    kandidat.sort(
        key=lambda item: item["distance"]
    )

    return kandidat[0]


def tampilkan_hasil(hasil):

    print("\n===== HASIL PEMILIHAN DOCK =====")

    if hasil is None:
        print("Tidak ada dock tersedia atau terdeteksi.")
        return

    print("Dock terpilih :", hasil["dock_id"])
    print("Warna         :", hasil["color"])
    print("Confidence    :", round(hasil["confidence"], 3))
    print("Jarak virtual :", round(hasil["distance"], 2))


def jalankan_sistem():

    # Posisi awal drone dalam simulasi
    posisi_drone = (450, 550)

    camera = cv2.VideoCapture("http://127.0.0.1:5000/video")

    if not camera.isOpened():
        print("Webcam tidak dapat dibuka!")
        return

    print("Sistem Intelligent Dock Selection aktif.")
    print("Tekan Q untuk keluar.")

    status_sebelumnya = None

    while True:

        ret, frame = camera.read()

        if not ret:
            print("Gagal membaca frame webcam.")
            break

        # Hasil klasifikasi langsung dari webcam
        hasil_deteksi = deteksi_dock(frame)

        # Mengirim hasil deteksi ke fungsi pemilihan
        hasil_pilihan = pilih_dock(
            hasil_deteksi,
            posisi_drone
        )

        # Tampilkan hasil hanya saat hasil berubah
        if hasil_pilihan is None:
            status_sekarang = None
        else:
            status_sekarang = hasil_pilihan["dock_id"]

        if status_sekarang != status_sebelumnya:
            tampilkan_hasil(hasil_pilihan)
            status_sebelumnya = status_sekarang

        # Tampilkan kotak deteksi pada webcam
        for dock_id, data in hasil_deteksi.items():

            x1, y1, x2, y2 = data["box"]

            confidence = data["confidence"]

            teks = f"{dock_id} {confidence:.2f}"

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2
            )

            cv2.putText(
                frame,
                teks,
                (x1, max(20, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )

        # Tampilkan dock pilihan di layar
        if hasil_pilihan is not None:

            teks_pilihan = (
                "TARGET: " + hasil_pilihan["dock_id"]
            )

            cv2.putText(
                frame,
                teks_pilihan,
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2
            )

        cv2.imshow(
            "Intelligent Drone Dock Selection",
            frame
        )

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    camera.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    jalankan_sistem()
