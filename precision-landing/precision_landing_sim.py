
import cv2
import numpy as np
import csv
import os
import time
from datetime import datetime

# ==================================================
# 1. KONFIGURASI SIMULASI
# ==================================================

WIDTH = 900
HEIGHT = 650

CENTER_X = WIDTH // 2
CENTER_Y = HEIGHT // 2

MARKER_ID = 0
MARKER_SIZE = 180

LANDING_TOLERANCE = 12
LANDING_STABILITY = 30

TOTAL_TRIALS = 5
AUTO_MODE = True

# Lima skenario posisi awal drone (piksel)
SCENARIOS = [
    (120, 90),
    (-150, 100),
    (150, -120),
    (-180, -150),
    (80, -170)
]

# ==================================================
# 2. VARIABEL PENGUJIAN
# ==================================================

trial_index = 0

drone_x = float(SCENARIOS[0][0])
drone_y = float(SCENARIOS[0][1])

stable_frames = 0
trial_frames = 0

trial_status = "RUNNING"
status = "INITIALIZING"

trial_start_time = time.perf_counter()
advance_wait = 0

results = []
all_tests_finished = False

OUTPUT_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "precision_landing_results.csv"
)

# ==================================================
# 3. KONFIGURASI ARUCO MARKER
# ==================================================

aruco = cv2.aruco

if hasattr(aruco, "getPredefinedDictionary"):
    dictionary = aruco.getPredefinedDictionary(
        aruco.DICT_4X4_50
    )
else:
    dictionary = aruco.Dictionary_get(
        aruco.DICT_4X4_50
    )

if hasattr(aruco, "DetectorParameters"):
    parameters = aruco.DetectorParameters()
else:
    parameters = aruco.DetectorParameters_create()

if hasattr(aruco, "generateImageMarker"):
    marker_image = aruco.generateImageMarker(
        dictionary,
        MARKER_ID,
        MARKER_SIZE
    )
else:
    marker_image = aruco.drawMarker(
        dictionary,
        MARKER_ID,
        MARKER_SIZE
    )

# Batas putih di sekitar marker
marker_image = cv2.copyMakeBorder(
    marker_image,
    25, 25, 25, 25,
    cv2.BORDER_CONSTANT,
    value=255
)

# Kompatibilitas OpenCV lama dan baru
if hasattr(aruco, "ArucoDetector"):
    detector = aruco.ArucoDetector(
        dictionary,
        parameters
    )
else:
    detector = None


# ==================================================
# 4. FUZZY LOGIC CONTROLLER
# =================================================


def fuzzy_controller(error_x, error_y):

    # Menghitung jarak radial dari titik pusat
    distance = np.sqrt(error_x**2 + error_y**2)

    if distance <= LANDING_TOLERANCE:
        return 0.0, 0.0

    # Fuzzy-style distance-based correction
    if distance <= 40:
        correction = 0.20 * distance

    elif distance <= 100:
        correction = 0.30 * distance

    else:
        correction = 0.40 * distance

    correction = min(correction, 12.0)

    # Membagi koreksi berdasarkan arah error
    control_x = (error_x / distance) * correction
    control_y = (error_y / distance) * correction

    return control_x, control_y


# ==================================================
# 5. DETEKSI ARUCO MARKER
# ==================================================

def detect_markers(frame):

    gray = cv2.cvtColor(
        frame,
        cv2.COLOR_BGR2GRAY
    )

    if detector is not None:

        corners, ids, rejected = detector.detectMarkers(
            gray
        )

    else:

        corners, ids, rejected = aruco.detectMarkers(
            gray,
            dictionary,
            parameters=parameters
        )

    return corners, ids


# ==================================================
# 6. MEMBUAT FRAME SIMULASI
# ==================================================

def create_simulation_frame():

    frame = np.ones(
        (HEIGHT, WIDTH, 3),
        dtype=np.uint8
    ) * 230

    # Landing pad
    cv2.rectangle(
        frame,
        (CENTER_X - 150, CENTER_Y - 120),
        (CENTER_X + 150, CENTER_Y + 120),
        (100, 100, 100),
        -1
    )

    # Garis panduan
    cv2.line(
        frame,
        (CENTER_X - 150, CENTER_Y),
        (CENTER_X + 150, CENTER_Y),
        (255, 255, 255),
        2
    )

    cv2.line(
        frame,
        (CENTER_X, CENTER_Y - 120),
        (CENTER_X, CENTER_Y + 120),
        (255, 255, 255),
        2
    )

    # Target landing
    cv2.circle(
        frame,
        (CENTER_X, CENTER_Y),
        12,
        (0, 255, 0),
        2
    )

    # Posisi marker
    marker_x = int(
        CENTER_X - drone_x - MARKER_SIZE // 2
    )

    marker_y = int(
        CENTER_Y - drone_y - MARKER_SIZE // 2
    )

    marker_h, marker_w = marker_image.shape

    if (
        marker_x >= 0
        and marker_y >= 0
        and marker_x + marker_w <= WIDTH
        and marker_y + marker_h <= HEIGHT
    ):

        marker_color = cv2.cvtColor(
            marker_image,
            cv2.COLOR_GRAY2BGR
        )

        frame[
            marker_y:marker_y + marker_h,
            marker_x:marker_x + marker_w
        ] = marker_color

    return frame


# ==================================================
# 7. MENYIMPAN HASIL PENGUJIAN
# ==================================================

def save_results():

    if not results:
        return

    with open(
        OUTPUT_FILE,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=[
                "trial",
                "initial_x",
                "initial_y",
                "final_x",
                "final_y",
                "final_error_x",
                "final_error_y",
                "final_error_distance",
                "time_seconds",
                "frames",
                "stability",
                "result"
            ]
        )

        writer.writeheader()
        writer.writerows(results)


# ==================================================
# 8. MENYELESAIKAN SATU PERCOBAAN
# ==================================================

def complete_trial(error_x, error_y):

    global trial_status
    global status
    global advance_wait

    elapsed = time.perf_counter() - trial_start_time

    final_distance = float(
        np.sqrt(error_x ** 2 + error_y ** 2)
    )

    initial_x, initial_y = SCENARIOS[trial_index]

    result = {
        "trial": trial_index + 1,
        "initial_x": initial_x,
        "initial_y": initial_y,
        "final_x": round(drone_x, 2),
        "final_y": round(drone_y, 2),
        "final_error_x": round(error_x, 2),
        "final_error_y": round(error_y, 2),
        "final_error_distance": round(final_distance, 2),
        "time_seconds": round(elapsed, 3),
        "frames": trial_frames,
        "stability": stable_frames,
        "result": "SUCCESS"
    }

    results.append(result)

    save_results()

    trial_status = "DONE"
    status = "LANDING AUTHORIZED"

    advance_wait = 45

    print(
        f"Trial {trial_index + 1} berhasil | "
        f"Waktu: {elapsed:.2f} detik | "
        f"Error akhir: {final_distance:.2f} px"
    )


# ==================================================
# 9. MEMULAI PERCOBAAN BERIKUTNYA
# ==================================================

def start_next_trial():

    global trial_index
    global drone_x, drone_y
    global stable_frames, trial_frames
    global trial_status, status
    global trial_start_time
    global advance_wait
    global all_tests_finished

    trial_index += 1

    if trial_index >= TOTAL_TRIALS:

        all_tests_finished = True
        status = "ALL TESTS COMPLETED"

        save_results()

        print("\n===================================")
        print("SEMUA PENGUJIAN SELESAI")
        print("===================================")

        return

    drone_x = float(SCENARIOS[trial_index][0])
    drone_y = float(SCENARIOS[trial_index][1])

    stable_frames = 0
    trial_frames = 0

    trial_status = "RUNNING"
    status = "FUZZY ALIGNING"

    trial_start_time = time.perf_counter()
    advance_wait = 0

    print(
        f"Memulai Trial {trial_index + 1}: "
        f"X={drone_x}, Y={drone_y}"
    )


# ==================================================
# 10. DASHBOARD INFORMASI
# ==================================================

def display_dashboard(
    frame,
    error_x,
    error_y
):

    cv2.putText(
        frame,
        "INTELLIGENT PRECISION LANDING",
        (20, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.75,
        (0, 0, 0),
        2
    )

    cv2.putText(
        frame,
        f"MODE: AUTOMATIC TESTING",
        (20, 65),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (255, 0, 0),
        2
    )

    cv2.putText(
        frame,
        f"TRIAL: {min(trial_index + 1, TOTAL_TRIALS)}/{TOTAL_TRIALS}",
        (20, 100),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (0, 0, 0),
        2
    )

    cv2.putText(
        frame,
        f"ERROR X: {error_x:.2f} px",
        (20, 135),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (0, 0, 0),
        2
    )

    cv2.putText(
        frame,
        f"ERROR Y: {error_y:.2f} px",
        (20, 165),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (0, 0, 0),
        2
    )

    cv2.putText(
        frame,
        f"STABILITY: {stable_frames}/{LANDING_STABILITY}",
        (20, 195),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (0, 0, 0),
        2
    )

    cv2.putText(
        frame,
        f"DRONE X: {drone_x:.2f}",
        (20, 230),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (0, 0, 0),
        2
    )

    cv2.putText(
        frame,
        f"DRONE Y: {drone_y:.2f}",
        (20, 260),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (0, 0, 0),
        2
    )

    status_color = (
        (0, 150, 0)
        if status in [
            "LANDING AUTHORIZED",
            "ALL TESTS COMPLETED"
        ]
        else (0, 0, 0)
    )

    cv2.putText(
        frame,
        "STATUS: " + status,
        (20, 300),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        status_color,
        2
    )

    cv2.putText(
        frame,
        f"COMPLETED: {len(results)}/{TOTAL_TRIALS}",
        (20, 335),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (0, 100, 0),
        2
    )

    cv2.putText(
        frame,
        "Q: QUIT | R: RESTART ALL TESTS",
        (20, HEIGHT - 20),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (0, 0, 0),
        1
    )


# ==================================================
# 11. RINGKASAN AKHIR
# ==================================================

def display_final_summary(frame):

    total = len(results)

    if total == 0:
        return

    successful = sum(
        1 for item in results
        if item["result"] == "SUCCESS"
    )

    success_rate = successful / TOTAL_TRIALS * 100

    avg_time = sum(
        item["time_seconds"] for item in results
    ) / total

    avg_error = sum(
        item["final_error_distance"] for item in results
    ) / total

    cv2.putText(
        frame,
        "AUTOMATIC TESTING COMPLETED",
        (190, 390),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.75,
        (0, 120, 0),
        2
    )

    cv2.putText(
        frame,
        f"SUCCESS RATE: {success_rate:.1f}%",
        (260, 430),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (0, 0, 0),
        2
    )

    cv2.putText(
        frame,
        f"AVERAGE TIME: {avg_time:.2f} seconds",
        (260, 465),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (0, 0, 0),
        2
    )

    cv2.putText(
        frame,
        f"AVERAGE FINAL ERROR: {avg_error:.2f} px",
        (260, 500),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (0, 0, 0),
        2
    )

    cv2.putText(
        frame,
        "RESULT SAVED TO CSV",
        (300, 540),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (0, 120, 0),
        2
    )


# ==================================================
# 12. PROGRAM UTAMA
# ==================================================

print("===================================")
print("INTELLIGENT PRECISION LANDING")
print("AUTOMATIC MULTI-SCENARIO TESTING")
print("===================================")

for i, position in enumerate(SCENARIOS):
    print(
        f"Trial {i + 1}: "
        f"X={position[0]}, Y={position[1]}"
    )

print("===================================")
print("Pengujian otomatis dimulai...")
print("Tekan Q untuk keluar.")
print("Tekan R untuk mengulang semua tes.")
print("===================================")

while True:

    frame = create_simulation_frame()

    corners, ids = detect_markers(frame)

    error_x = 0.0
    error_y = 0.0

    if ids is not None and MARKER_ID in ids.flatten():

        index = list(ids.flatten()).index(MARKER_ID)

        marker_corners = corners[index][0]

        marker_center_x = int(
            np.mean(marker_corners[:, 0])
        )

        marker_center_y = int(
            np.mean(marker_corners[:, 1])
        )

        error_x = marker_center_x - CENTER_X
        error_y = marker_center_y - CENTER_Y

        # Gambar pusat marker
        cv2.circle(
            frame,
            (marker_center_x, marker_center_y),
            7,
            (0, 0, 255),
            -1
        )

        # Garis menuju titik target
        cv2.line(
            frame,
            (marker_center_x, marker_center_y),
            (CENTER_X, CENTER_Y),
            (0, 0, 255),
            2
        )

        # ======================================
        # 13. PROSES AUTO CONTROL
        # ======================================

        if (
            not all_tests_finished
            and trial_status == "RUNNING"
        ):

            trial_frames += 1

            radial_error = np.sqrt(error_x**2 + error_y**2)

            if radial_error <= LANDING_TOLERANCE:

                stable_frames = min(
                    stable_frames + 1,
                    LANDING_STABILITY
                )

                status = "POSITION STABILIZING"

                if stable_frames >= LANDING_STABILITY:

                    stable_frames = LANDING_STABILITY

                    complete_trial(
                        error_x,
                        error_y
                    )

            else:

                stable_frames = 0
                status = "FUZZY ALIGNING"

                control_x, control_y = fuzzy_controller(
                    error_x,
                    error_y
                )

                drone_x += control_x
                drone_y += control_y

        cv2.putText(
            frame,
            f"ARUCO ID: {MARKER_ID}",
            (WIDTH - 180, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 100, 0),
            2
        )

    else:

        if trial_status == "RUNNING":
            stable_frames = 0
            status = "MARKER NOT DETECTED"

    # ======================================
    # 14. PERGANTIAN SKENARIO
    # ======================================

    if trial_status == "DONE" and not all_tests_finished:

        if advance_wait > 0:
            advance_wait -= 1

        else:
            start_next_trial()

    # ======================================
    # 15. TAMPILAN DASHBOARD
    # ======================================

    display_dashboard(
        frame,
        error_x,
        error_y
    )

    if all_tests_finished:
        display_final_summary(frame)

    cv2.imshow(
        "Precision Landing - Automatic Testing",
        frame
    )

    # ======================================
    # 16. KEYBOARD CONTROL
    # ======================================

    key = cv2.waitKey(30) & 0xFF

    if key == ord("q"):
        break

    elif key == ord("r"):

        trial_index = 0

        drone_x = float(SCENARIOS[0][0])
        drone_y = float(SCENARIOS[0][1])

        stable_frames = 0
        trial_frames = 0

        trial_status = "RUNNING"
        status = "RESTARTING"

        trial_start_time = time.perf_counter()

        advance_wait = 0

        results = []
        all_tests_finished = False

        if os.path.exists(OUTPUT_FILE):
            os.remove(OUTPUT_FILE)

        print("\nPengujian diulang dari Trial 1.")

# ==================================================
# 17. MENUTUP PROGRAM
# ==================================================

save_results()
cv2.destroyAllWindows()

print("\n===================================")
print("PROGRAM SELESAI")
print("===================================")
print(f"Total percobaan selesai: {len(results)}/{TOTAL_TRIALS}")
print(f"File hasil: {OUTPUT_FILE}")
