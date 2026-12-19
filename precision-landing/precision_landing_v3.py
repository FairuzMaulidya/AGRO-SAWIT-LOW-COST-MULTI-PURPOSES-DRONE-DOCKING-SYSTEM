
import cv2
import numpy as np
import csv
import os
import time
import random

# ==========================================
# 1. KONFIGURASI
# ==========================================

WIDTH = 900
HEIGHT = 650

CENTER_X = WIDTH // 2
CENTER_Y = HEIGHT // 2

MARKER_ID = 0
MARKER_SIZE = 180

LANDING_TOLERANCE = 12
LANDING_STABILITY = 30

NOISE_STD = 1.5

TOTAL_TRIALS = 5

SCENARIOS = [
    (120, 90),
    (-150, 100),
    (150, -120),
    (-180, -150),
    (80, -170)
]

# Periode marker tidak terlihat
DROPOUT_PERIODS = [
    (20, 29),
    (55, 59)
]

# ==========================================
# 2. VARIABEL
# ==========================================

trial_index = 0

drone_x = float(SCENARIOS[0][0])
drone_y = float(SCENARIOS[0][1])

stable_frames = 0
trial_frames = 0

lost_frames = 0
recovery_count = 0

previously_lost = False

trial_status = "RUNNING"
status = "INITIALIZING"

results = []

all_tests_finished = False

advance_wait = 0

trial_start_time = time.perf_counter()

OUTPUT_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "precision_landing_v3_results.csv"
)

# ==========================================
# 3. KONFIGURASI ARUCO
# ==========================================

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

marker_image = cv2.copyMakeBorder(
    marker_image,
    25, 25, 25, 25,
    cv2.BORDER_CONSTANT,
    value=255
)

if hasattr(aruco, "ArucoDetector"):
    detector = aruco.ArucoDetector(
        dictionary,
        parameters
    )
else:
    detector = None

# ==========================================
# 4. FUZZY LOGIC CONTROLLER
# ==========================================

def fuzzy_controller(error_x, error_y):

    distance = np.sqrt(
        error_x ** 2 + error_y ** 2
    )

    if distance <= LANDING_TOLERANCE:
        return 0.0, 0.0

    if distance <= 40:
        correction = 0.20 * distance

    elif distance <= 100:
        correction = 0.30 * distance

    else:
        correction = 0.40 * distance

    correction = min(correction, 12.0)

    control_x = error_x / distance * correction
    control_y = error_y / distance * correction

    return control_x, control_y

# ==========================================
# 5. DETEKSI MARKER
# ==========================================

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

# ==========================================
# 6. SIMULASI MARKER
# ==========================================

def marker_is_visible(frame_number):

    for start, end in DROPOUT_PERIODS:

        if start <= frame_number <= end:
            return False

    return True


def create_frame(show_marker):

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

    # Garis tengah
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

    # Titik target
    cv2.circle(
        frame,
        (CENTER_X, CENTER_Y),
        12,
        (0, 255, 0),
        2
    )

    if show_marker:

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

# ==========================================
# 7. SIMPAN CSV
# ==========================================

def save_results():

    if not results:
        return

    with open(
        OUTPUT_FILE,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        fields = [
            "trial",
            "initial_x",
            "initial_y",
            "final_x",
            "final_y",
            "true_error",
            "observed_error",
            "time_seconds",
            "frames",
            "lost_frames",
            "recovery_count",
            "stability",
            "result"
        ]

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()
        writer.writerows(results)

# ==========================================
# 8. SELESAIKAN TRIAL
# ==========================================

def complete_trial(observed_error):

    global trial_status
    global status
    global advance_wait

    elapsed = time.perf_counter() - trial_start_time

    true_error = float(
        np.sqrt(drone_x ** 2 + drone_y ** 2)
    )

    initial_x, initial_y = SCENARIOS[trial_index]

    result = {
        "trial": trial_index + 1,
        "initial_x": initial_x,
        "initial_y": initial_y,
        "final_x": round(drone_x, 2),
        "final_y": round(drone_y, 2),
        "true_error": round(true_error, 2),
        "observed_error": round(observed_error, 2),
        "time_seconds": round(elapsed, 3),
        "frames": trial_frames,
        "lost_frames": lost_frames,
        "recovery_count": recovery_count,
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
        f"True Error: {true_error:.2f} px | "
        f"Observed Error: {observed_error:.2f} px | "
        f"Recovery: {recovery_count}"
    )

# ==========================================
# 9. TRIAL BERIKUTNYA
# ==========================================

def start_next_trial():

    global trial_index
    global drone_x, drone_y
    global stable_frames, trial_frames
    global lost_frames, recovery_count
    global previously_lost
    global trial_status, status
    global trial_start_time
    global advance_wait
    global all_tests_finished

    trial_index += 1

    if trial_index >= TOTAL_TRIALS:

        all_tests_finished = True
        status = "ALL TESTS COMPLETED"

        save_results()

        print("\nSEMUA PENGUJIAN V3 SELESAI")
        return

    drone_x = float(SCENARIOS[trial_index][0])
    drone_y = float(SCENARIOS[trial_index][1])

    stable_frames = 0
    trial_frames = 0
    lost_frames = 0
    recovery_count = 0

    previously_lost = False

    trial_status = "RUNNING"
    status = "FUZZY ALIGNING"

    trial_start_time = time.perf_counter()
    advance_wait = 0

    print(
        f"Memulai Trial {trial_index + 1}: "
        f"X={drone_x}, Y={drone_y}"
    )

# ==========================================
# 10. DASHBOARD
# ==========================================

def draw_dashboard(frame, error_x, error_y):

    true_error = np.sqrt(
        drone_x ** 2 + drone_y ** 2
    )

    cv2.putText(
        frame,
        "PRECISION LANDING V3 - ROBUSTNESS",
        (20, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (0, 0, 0),
        2
    )

    lines = [
        f"TRIAL: {min(trial_index + 1, TOTAL_TRIALS)}/{TOTAL_TRIALS}",
        f"OBSERVED ERROR X: {error_x:.2f}",
        f"OBSERVED ERROR Y: {error_y:.2f}",
        f"TRUE RADIAL ERROR: {true_error:.2f}",
        f"STABILITY: {stable_frames}/{LANDING_STABILITY}",
        f"LOST FRAMES: {lost_frames}",
        f"RECOVERY COUNT: {recovery_count}",
        f"STATUS: {status}",
        f"COMPLETED: {len(results)}/{TOTAL_TRIALS}"
    ]

    for i, line in enumerate(lines):

        cv2.putText(
            frame,
            line,
            (20, 70 + i * 32),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (0, 130, 0) if "AUTHORIZED" in line else (0, 0, 0),
            2
        )

    cv2.putText(
        frame,
        "Q: QUIT | R: RESTART",
        (20, HEIGHT - 20),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (0, 0, 0),
        1
    )

# ==========================================
# 11. PROGRAM UTAMA
# ==========================================

print("===================================")
print("PRECISION LANDING V3")
print("ROBUSTNESS TESTING")
print("===================================")

for i, position in enumerate(SCENARIOS):
    print(
        f"Trial {i + 1}: X={position[0]}, Y={position[1]}"
    )

print("Noise standard deviation:", NOISE_STD)
print("Pengujian dimulai otomatis.")

while True:

    visible = marker_is_visible(trial_frames)

    frame = create_frame(visible)

    corners, ids = detect_markers(frame)

    error_x = 0.0
    error_y = 0.0

    marker_detected = (
        ids is not None
        and MARKER_ID in ids.flatten()
    )

    if (
        marker_detected
        and not all_tests_finished
        and trial_status == "RUNNING"
    ):

        index = list(ids.flatten()).index(MARKER_ID)

        marker_corners = corners[index][0]

        center_x = np.mean(marker_corners[:, 0])
        center_y = np.mean(marker_corners[:, 1])

        # Error terukur sebelum noise
        true_observed_x = center_x - CENTER_X
        true_observed_y = center_y - CENTER_Y

        # Simulasi noise pengukuran
        error_x = true_observed_x + random.gauss(
            0, NOISE_STD
        )

        error_y = true_observed_y + random.gauss(
            0, NOISE_STD
        )

        radial_error = np.sqrt(
            error_x ** 2 + error_y ** 2
        )

        # Recovery setelah marker kembali
        if previously_lost:
            recovery_count += 1
            previously_lost = False
            print(
                f"Trial {trial_index + 1}: "
                "Marker ditemukan kembali."
            )

        cv2.circle(
            frame,
            (int(center_x), int(center_y)),
            7,
            (0, 0, 255),
            -1
        )

        cv2.line(
            frame,
            (int(center_x), int(center_y)),
            (CENTER_X, CENTER_Y),
            (0, 0, 255),
            2
        )

        # ==================================
        # AUTO CONTROL
        # ==================================

        if trial_status == "RUNNING":

            trial_frames += 1

            if radial_error <= LANDING_TOLERANCE:

                stable_frames = min(
                    stable_frames + 1,
                    LANDING_STABILITY
                )

                status = "POSITION STABILIZING"

                if stable_frames >= LANDING_STABILITY:

                    stable_frames = LANDING_STABILITY

                    complete_trial(radial_error)

            else:

                stable_frames = 0
                status = "FUZZY ALIGNING"

                control_x, control_y = fuzzy_controller(
                    error_x,
                    error_y
                )

                drone_x += control_x
                drone_y += control_y

    else:

        if trial_status == "RUNNING":

            trial_frames += 1
            lost_frames += 1
            stable_frames = 0

            previously_lost = True
            status = "MARKER LOST - WAITING"

    # ==================================
    # PERGANTIAN TRIAL
    # ==================================

    if trial_status == "DONE" and not all_tests_finished:

        if advance_wait > 0:
            advance_wait -= 1
        else:
            start_next_trial()

    # ==================================
    # DASHBOARD
    # ==================================

    draw_dashboard(
        frame,
        error_x,
        error_y
    )

    if all_tests_finished:

        cv2.putText(
            frame,
            "ALL ROBUSTNESS TESTS COMPLETED",
            (180, 500),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 120, 0),
            2
        )

    cv2.imshow(
        "Precision Landing V3",
        frame
    )

    key = cv2.waitKey(30) & 0xFF

    if key == ord("q"):
        break

    elif key == ord("r"):

        trial_index = 0

        drone_x = float(SCENARIOS[0][0])
        drone_y = float(SCENARIOS[0][1])

        stable_frames = 0
        trial_frames = 0
        lost_frames = 0
        recovery_count = 0

        previously_lost = False

        trial_status = "RUNNING"
        status = "RESTARTING"

        trial_start_time = time.perf_counter()

        results = []
        advance_wait = 0
        all_tests_finished = False

        if os.path.exists(OUTPUT_FILE):
            os.remove(OUTPUT_FILE)

        print("Pengujian V3 diulang.")

# ==========================================
# 12. PENUTUP
# ==========================================

save_results()

cv2.destroyAllWindows()

print("\n===================================")
print("PENGUJIAN V3 SELESAI")
print("===================================")
print(f"Percobaan selesai: {len(results)}/{TOTAL_TRIALS}")
print("Hasil:", OUTPUT_FILE)
