import cv2
import cv2.aruco as aruco
import numpy as np
import csv
import time
import random
from collections import deque

# ==================================================
# KONFIGURASI SIMULASI
# ==================================================

WIDTH = 800
HEIGHT = 600

CENTER_X = WIDTH // 2
CENTER_Y = HEIGHT // 2

MARKER_ID = 0
MARKER_SIZE = 120

LANDING_TOLERANCE = 12.0
CONTROL_DEADBAND = 2.0
LANDING_STABILITY = 30

NOISE_STD = 1.5
FILTER_WINDOW = 5
QUIET_ZONE = 20  # margin putih di sekeliling marker (pixel)

SIMULATION_FPS = 30

SCENARIOS = [
    (120, 90),
    (-150, 100),
    (150, -120),
    (-180, -150),
    (80, -170)
]

# Marker hilang pada rentang frame berikut
DROPOUT_INTERVALS = [
    (15, 22),
    (45, 50)
]

# ==================================================
# KOMPATIBILITAS OPENCV ARUCO
# ==================================================

dictionary = aruco.getPredefinedDictionary(
    aruco.DICT_4X4_50
)

if hasattr(aruco, "DetectorParameters"):
    parameters = aruco.DetectorParameters()
else:
    parameters = aruco.DetectorParameters_create()

if hasattr(aruco, "ArucoDetector"):
    detector = aruco.ArucoDetector(dictionary, parameters)
else:
    detector = None


def create_marker():
    if hasattr(aruco, "generateImageMarker"):
        marker = aruco.generateImageMarker(
            dictionary, MARKER_ID, MARKER_SIZE
        )
    else:
        marker = aruco.drawMarker(
            dictionary, MARKER_ID, MARKER_SIZE
        )

    return marker


def detect_markers(gray):
    if detector is not None:
        corners, ids, rejected = detector.detectMarkers(gray)
    else:
        corners, ids, rejected = aruco.detectMarkers(
            gray, dictionary, parameters=parameters
        )

    return corners, ids, rejected


# ==================================================
# FUZZY-STYLE CONTROLLER
# ==================================================

def fuzzy_controller(error_x, error_y):
    distance = np.sqrt(error_x ** 2 + error_y ** 2)

    if distance <= CONTROL_DEADBAND:
        return 0.0, 0.0

    if distance <= 30:
        correction = 0.25 * distance
    elif distance <= 80:
        correction = 0.30 * distance
    else:
        correction = 0.40 * distance

    correction = min(correction, 10.0)

    control_x = (error_x / distance) * correction
    control_y = (error_y / distance) * correction

    return control_x, control_y


# ==================================================
# FILTER
# ==================================================

def moving_average(history, new_value):
    history.append(new_value)

    average_x = np.mean([item[0] for item in history])
    average_y = np.mean([item[1] for item in history])

    return average_x, average_y


# ==================================================
# DATA PENGUJIAN
# ==================================================

finished_display_frames = 0

results = []

trial_index = 0
trial_frames = 0

true_x = 0.0
true_y = 0.0

stable_frames = 0
recovery_count = 0

marker_was_lost = False
filter_history = deque(maxlen=FILTER_WINDOW)

filtered_x = 0.0
filtered_y = 0.0

trial_finished = False
all_finished = False

observed_x = 0.0
observed_y = 0.0

# ==================================================
# FUNGSI MEMULAI TRIAL
# ==================================================

def start_trial(index):
    global true_x, true_y
    global trial_frames, stable_frames
    global recovery_count, marker_was_lost
    global filter_history, filtered_x, filtered_y
    global trial_finished
    global finished_display_frames

    true_x, true_y = SCENARIOS[index]

    trial_frames = 0
    stable_frames = 0
    recovery_count = 0

    marker_was_lost = False
    filter_history = deque(maxlen=FILTER_WINDOW)

    filtered_x = 0.0
    filtered_y = 0.0

    trial_finished = False
    finished_display_frames = 0

    print(
        f"\nMemulai Trial {index + 1}: "
        f"X={true_x}, Y={true_y}"
    )


# ==================================================
# MENYELESAIKAN TRIAL
# ==================================================

def complete_trial():
    global trial_finished

    true_error = np.sqrt(true_x ** 2 + true_y ** 2)

    observed_error = np.sqrt(
        observed_x ** 2 + observed_y ** 2
    )

    filtered_error = np.sqrt(
        filtered_x ** 2 + filtered_y ** 2
    )

    elapsed_time = trial_frames / SIMULATION_FPS

    result = {
        "trial": trial_index + 1,
        "initial_x": SCENARIOS[trial_index][0],
        "initial_y": SCENARIOS[trial_index][1],
        "true_error": round(true_error, 2),
        "observed_error": round(observed_error, 2),
        "filtered_error": round(filtered_error, 2),
        "time_seconds": round(elapsed_time, 2),
        "recovery_count": recovery_count,
        "status": "SUCCESS"
    }

    results.append(result)
    trial_finished = True

    print(
        f"Trial {trial_index + 1} BERHASIL | "
        f"True Error: {true_error:.2f} px | "
        f"Filtered Error: {filtered_error:.2f} px | "
        f"Recovery: {recovery_count}"
    )


# ==================================================
# MENYIMPAN CSV
# ==================================================

def save_results():
    filename = "precision_landing_v3_1_results.csv"

    if not results:
        return

    with open(filename, "w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=results[0].keys()
        )

        writer.writeheader()
        writer.writerows(results)

    print(f"\nHasil pengujian disimpan: {filename}")

    success_count = sum(
        1 for item in results
        if item["status"] == "SUCCESS"
    )

    if results:
        avg_time = np.mean(
            [item["time_seconds"] for item in results]
        )

        avg_true_error = np.mean(
            [item["true_error"] for item in results]
        )

        avg_filtered_error = np.mean(
            [item["filtered_error"] for item in results]
        )

        print("\n========== RINGKASAN V3.1 ==========")
        print(f"Jumlah pengujian : {len(results)}")
        print(f"Berhasil         : {success_count}")
        print(f"Rata-rata waktu  : {avg_time:.2f} detik")
        print(f"Rata-rata true error     : {avg_true_error:.2f} px")
        print(f"Rata-rata filtered error : {avg_filtered_error:.2f} px")
        print("===================================")


# ==================================================
# MEMULAI SIMULASI
# ==================================================

start_trial(trial_index)

print("\nPengujian V3.1 dimulai.")
print("Tekan Q atau ESC untuk keluar.")

while True:

    canvas = np.full(
        (HEIGHT, WIDTH, 3),
        (35, 35, 35),
        dtype=np.uint8
    )

    # Garis pusat docking station
    cv2.line(
        canvas,
        (CENTER_X - 35, CENTER_Y),
        (CENTER_X + 35, CENTER_Y),
        (0, 255, 255),
        2
    )

    cv2.line(
        canvas,
        (CENTER_X, CENTER_Y - 35),
        (CENTER_X, CENTER_Y + 35),
        (0, 255, 255),
        2
    )

    # Lingkaran toleransi pendaratan
    cv2.circle(
        canvas,
        (CENTER_X, CENTER_Y),
        int(LANDING_TOLERANCE),
        (0, 255, 0),
        2
    )

    if not all_finished and not trial_finished:

        trial_frames += 1

        if trial_frames % 30 == 0:
            print(
                f"Trial {trial_index + 1} berjalan | "
                f"Frame: {trial_frames} | "
                f"Posisi X: {true_x:.2f} | "
                f"Posisi Y: {true_y:.2f}"
            )

        marker_lost = any(
            start <= trial_frames <= end
            for start, end in DROPOUT_INTERVALS
        )

        # ------------------------------------------
        # MEMBUAT MARKER SINTETIS
        # ------------------------------------------
        # Gambar khusus deteksi: HANYA latar + marker + quiet zone putih.
        # Garis silang & lingkaran toleransi tidak boleh ikut terbaca detektor.

        detect_img = np.full(
            (HEIGHT, WIDTH, 3),
            (35, 35, 35),
            dtype=np.uint8
        )

        if not marker_lost:
            marker = create_marker()

            marker_center_x = int(CENTER_X + true_x)
            marker_center_y = int(CENTER_Y + true_y)

            half = MARKER_SIZE // 2
            quiet = QUIET_ZONE

            x1 = marker_center_x - half
            y1 = marker_center_y - half
            x2 = x1 + MARKER_SIZE
            y2 = y1 + MARKER_SIZE

            if (
                x1 - quiet >= 0 and y1 - quiet >= 0
                and x2 + quiet <= WIDTH and y2 + quiet <= HEIGHT
            ):
                marker_bgr = cv2.cvtColor(
                    marker, cv2.COLOR_GRAY2BGR
                )

                for img in (detect_img, canvas):
                    img[y1 - quiet:y2 + quiet,
                        x1 - quiet:x2 + quiet] = 255
                    img[y1:y2, x1:x2] = marker_bgr

        # ------------------------------------------
        # DETEKSI ARUCO
        # ------------------------------------------

        gray = cv2.cvtColor(
            detect_img, cv2.COLOR_BGR2GRAY
        )

        corners, ids, rejected = detect_markers(gray)

        marker_detected = (
            ids is not None
            and MARKER_ID in ids.flatten()
        )

        if trial_frames % 30 == 0:
            print(
                f"Frame {trial_frames} | "
                f"IDs: {ids} | "
                f"Detected: {marker_detected}"
            )

        if marker_detected:

            if marker_was_lost:
                recovery_count += 1
                print(
                    f"Trial {trial_index + 1}: "
                    "Marker ditemukan kembali."
                )

                # Buang data filter lama setelah marker hilang
                filter_history.clear()

            marker_was_lost = False

            marker_position = np.where(
                ids.flatten() == MARKER_ID
            )[0][0]

            marker_corners = corners[marker_position][0]

            measured_x = np.mean(
                marker_corners[:, 0]
            ) - CENTER_X

            measured_y = np.mean(
                marker_corners[:, 1]
            ) - CENTER_Y

            # Simulasi noise pengukuran
            observed_x = measured_x + random.gauss(
                0, NOISE_STD
            )

            observed_y = measured_y + random.gauss(
                0, NOISE_STD
            )

            # Moving Average Filter
            filtered_x, filtered_y = moving_average(
                filter_history,
                (observed_x, observed_y)
            )

            # --------------------------------------
            # KONTROL POSISI
            # --------------------------------------

            control_x, control_y = fuzzy_controller(
                filtered_x,
                filtered_y
            )

            true_x -= control_x
            true_y -= control_y

            # --------------------------------------
            # VERIFIKASI PENDARATAN
            # --------------------------------------

            true_error = np.sqrt(
                true_x ** 2 + true_y ** 2
            )

            filtered_error = np.sqrt(
                filtered_x ** 2 + filtered_y ** 2
            )

            # Kedua kondisi wajib terpenuhi
            if (
                true_error <= LANDING_TOLERANCE
                and filtered_error <= LANDING_TOLERANCE
            ):
                stable_frames += 1
            else:
                stable_frames = 0

            if stable_frames >= LANDING_STABILITY:
                complete_trial()

            cv2.aruco.drawDetectedMarkers(
                canvas,
                corners,
                ids
            )

        else:
            # Marker hilang: jangan gunakan data pengukuran baru
            if not marker_was_lost:
                stable_frames = 0

            marker_was_lost = True
            stable_frames = 0

        # ------------------------------------------
        # TAMPILAN INFORMASI
        # ------------------------------------------

        if marker_detected:
            status = "TRACKING MARKER"
            status_color = (0, 255, 0)
        else:
            status = "MARKER LOST - HOLD"
            status_color = (0, 165, 255)

        if trial_finished:
            status = "LANDING VERIFIED"
            status_color = (0, 255, 0)

        cv2.putText(
            canvas,
            f"V3.1 NOISE-RESISTANT LANDING",
            (20, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (255, 255, 255),
            2
        )

        cv2.putText(
            canvas,
            f"Trial: {trial_index + 1}/{len(SCENARIOS)}",
            (20, 65),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            1
        )

        cv2.putText(
            canvas,
            f"True Error: {np.sqrt(true_x**2 + true_y**2):.2f} px",
            (20, 95),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1
        )

        cv2.putText(
            canvas,
            f"Filtered Error: {np.sqrt(filtered_x**2 + filtered_y**2):.2f} px",
            (20, 125),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1
        )

        cv2.putText(
            canvas,
            f"Stability: {stable_frames}/{LANDING_STABILITY}",
            (20, 155),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1
        )

        cv2.putText(
            canvas,
            f"Recovery: {recovery_count}",
            (20, 185),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1
        )

        cv2.putText(
            canvas,
            f"Noise: {NOISE_STD} px | Filter: {FILTER_WINDOW}",
            (20, 215),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (255, 255, 255),
            1
        )

        cv2.putText(
            canvas,
            status,
            (20, HEIGHT - 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            status_color,
            2
        )

    # ==================================================
    # PERPINDAHAN TRIAL
    # ==================================================

    elif trial_finished:

        finished_display_frames += 1

        cv2.putText(
            canvas,
            f"TRIAL {trial_index + 1} SUCCESS",
            (220, 280),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 255, 0),
            3
        )

        if finished_display_frames >= 45:
            trial_index += 1

            if trial_index < len(SCENARIOS):
                start_trial(trial_index)
            else:
                all_finished = True
                trial_finished = False
                save_results()

    elif all_finished:

        cv2.putText(
            canvas,
            "ALL TESTS COMPLETED",
            (190, 260),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (0, 255, 0),
            2
        )

        cv2.putText(
            canvas,
            "Check precision_landing_v3_1_results.csv",
            (120, 310),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (255, 255, 255),
            1
        )
    # ==================================================
    # MENAMPILKAN SIMULASI
    # ==================================================

    cv2.imshow(
        "Precision Landing V3.1",
        canvas
    )

    key = cv2.waitKey(33) & 0xFF

    if key == ord("q") or key == 27:
        break

# ==================================================
# MENUTUP JENDELA
# ==================================================

cv2.destroyAllWindows()
