import cv2
import cv2.aruco as aruco
import numpy as np
import csv
import time
import random
import os
from collections import deque

# ============================================================
# PRECISION LANDING V3.2 - ADVANCED DASHBOARD & EVALUATION
# Based on the user's working V3.1 implementation.
# Controller, filter, noise, dropout, and landing checks are
# retained; visualization and experiment logging are expanded.
# ============================================================

# -------------------- SIMULATION CONFIGURATION --------------------
SIM_WIDTH = 800
SIM_HEIGHT = 600
CENTER_X = SIM_WIDTH // 2
CENTER_Y = SIM_HEIGHT // 2

DASH_WIDTH = 1400
DASH_HEIGHT = 900
FPS = 30
FRAME_DELAY = max(1, int(1000 / FPS))

MARKER_ID = 0
MARKER_SIZE = 120
QUIET_ZONE = 20

LANDING_TOLERANCE = 12.0
CONTROL_DEADBAND = 2.0
LANDING_STABILITY = 30

NOISE_STD = 1.5
FILTER_WINDOW = 5

# Fixed, reproducible scenarios: broad range of X/Y starting offsets.
# All positions are in pixels relative to the landing target.
SCENARIOS = [
    (120, 90), (-150, 100), (150, -120), (-180, -150), (80, -170),
    (170, 130), (-130, -170), (190, 60), (-70, 190), (40, -190),
    (200, -100), (-200, 80), (110, 180), (-160, -80), (60, 150),
    (-90, 130), (180, -180), (-190, -120), (140, -40), (-40, -140)
]

# Marker is intentionally hidden during these frame intervals.
DROPOUT_INTERVALS = [
    (15, 22),
    (45, 50)
]

RANDOM_SEED = 32
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

RESULT_DIR = "results"
GRAPH_DIR = os.path.join(RESULT_DIR, "graphs")
CSV_FILE = os.path.join(RESULT_DIR, "precision_landing_v3_2_results.csv")
FINAL_DASHBOARD_FILE = os.path.join(GRAPH_DIR, "v3_2_final_dashboard.png")
SUMMARY_ERROR_FILE = os.path.join(GRAPH_DIR, "v3_2_error_summary.png")

os.makedirs(GRAPH_DIR, exist_ok=True)

# -------------------- COLOR PALETTE (BGR) --------------------
BG = (25, 30, 38)
PANEL = (39, 47, 58)
PANEL_ALT = (48, 58, 70)
WHITE = (240, 244, 248)
MUTED = (165, 177, 190)
GREEN = (70, 220, 130)
BLUE = (255, 175, 70)
ORANGE = (0, 165, 255)
RED = (70, 70, 235)
YELLOW = (0, 220, 255)
GRID = (75, 87, 101)

# -------------------- OPENCV ARUCO COMPATIBILITY --------------------
dictionary = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)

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


# -------------------- CONTROLLER (RETAINED FROM V3.1) --------------------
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


# -------------------- MOVING AVERAGE FILTER (RETAINED) --------------------
def moving_average(history, new_value):
    history.append(new_value)
    average_x = np.mean([item[0] for item in history])
    average_y = np.mean([item[1] for item in history])
    return average_x, average_y


# -------------------- DRAWING HELPERS --------------------
def put_text(image, text, position, scale=0.55, color=WHITE, thickness=1):
    cv2.putText(
        image, str(text), position,
        cv2.FONT_HERSHEY_SIMPLEX, scale, color, thickness,
        cv2.LINE_AA
    )


def draw_panel(image, x, y, w, h, title):
    cv2.rectangle(image, (x, y), (x + w, y + h), PANEL, -1)
    cv2.rectangle(image, (x, y), (x + w, y + h), GRID, 1)
    put_text(image, title, (x + 16, y + 27), 0.58, WHITE, 2)


def draw_chart(image, rect, title, series, colors, y_label="px"):
    """
    Draw a compact line chart using OpenCV.
    series: list of (label, values); all values are plotted against frame index.
    """
    x, y, w, h = rect
    draw_panel(image, x, y, w, h, title)

    plot_left = x + 48
    plot_right = x + w - 15
    plot_top = y + 48
    plot_bottom = y + h - 28

    if plot_right <= plot_left or plot_bottom <= plot_top:
        return

    for i in range(5):
        gy = plot_top + int(i * (plot_bottom - plot_top) / 4)
        cv2.line(image, (plot_left, gy), (plot_right, gy), GRID, 1)

    all_values = []
    for _, values in series:
        all_values.extend(values)

    if not all_values:
        put_text(image, "Waiting for simulation data...", (plot_left + 8, plot_top + 35),
                 0.42, MUTED, 1)
        return

    max_abs = max(10.0, max(abs(float(v)) for v in all_values))
    min_val = min(0.0, min(float(v) for v in all_values))
    max_val = max_abs
    if min_val < 0:
        max_val = max(max_abs, abs(min_val))
        min_val = -max_val

    # Y-axis labels
    for i in range(5):
        value = max_val - i * (max_val - min_val) / 4
        label = f"{value:.0f}"
        put_text(image, label, (x + 5, plot_top + i * int((plot_bottom - plot_top) / 4) + 4),
                 0.32, MUTED, 1)

    for idx, (label, values) in enumerate(series):
        if len(values) < 2:
            continue
        points = []
        count = len(values)
        for i, value in enumerate(values):
            px = plot_left + int(i * (plot_right - plot_left) / max(1, count - 1))
            normalized = (float(value) - min_val) / max(1e-9, max_val - min_val)
            py = plot_bottom - int(normalized * (plot_bottom - plot_top))
            points.append((px, py))
        cv2.polylines(
            image, [np.array(points, dtype=np.int32)],
            False, colors[idx % len(colors)], 2, cv2.LINE_AA
        )

    # Legend
    legend_x = plot_left
    for idx, (label, _) in enumerate(series):
        cv2.line(image, (legend_x, y + h - 12), (legend_x + 18, y + h - 12),
                 colors[idx % len(colors)], 2)
        put_text(image, label, (legend_x + 23, y + h - 8), 0.34, MUTED, 1)
        legend_x += 115


def draw_trajectory(sim_view, trajectory):
    # Landing target is the center of the simulation area.
    cv2.circle(sim_view, (CENTER_X, CENTER_Y), int(LANDING_TOLERANCE),
               GREEN, 2, cv2.LINE_AA)
    cv2.circle(sim_view, (CENTER_X, CENTER_Y), 4, GREEN, -1)
    cv2.line(sim_view, (CENTER_X - 35, CENTER_Y),
             (CENTER_X + 35, CENTER_Y), YELLOW, 1)
    cv2.line(sim_view, (CENTER_X, CENTER_Y - 35),
             (CENTER_X, CENTER_Y + 35), YELLOW, 1)

    if len(trajectory) >= 2:
        pts = []
        for px, py in trajectory:
            sx = int(np.clip(CENTER_X + px, 0, SIM_WIDTH - 1))
            sy = int(np.clip(CENTER_Y + py, 0, SIM_HEIGHT - 1))
            pts.append((sx, sy))
        cv2.polylines(
            sim_view, [np.array(pts, dtype=np.int32)],
            False, BLUE, 2, cv2.LINE_AA
        )

    if trajectory:
        px, py = trajectory[-1]
        drone_x = int(np.clip(CENTER_X + px, 0, SIM_WIDTH - 1))
        drone_y = int(np.clip(CENTER_Y + py, 0, SIM_HEIGHT - 1))
        cv2.circle(sim_view, (drone_x, drone_y), 10, BLUE, -1, cv2.LINE_AA)
        cv2.circle(sim_view, (drone_x, drone_y), 14, WHITE, 1, cv2.LINE_AA)
        put_text(sim_view, "POSITION", (drone_x + 14, drone_y - 12),
                 0.38, WHITE, 1)

    put_text(sim_view, "Landing target", (CENTER_X + 18, CENTER_Y + 28),
             0.40, GREEN, 1)


def draw_dashboard(state):
    dashboard = np.full((DASH_HEIGHT, DASH_WIDTH, 3), BG, dtype=np.uint8)

    # Header
    put_text(dashboard, "PRECISION LANDING V3.2", (24, 42), 1.0, WHITE, 2)
    put_text(dashboard, "ADVANCED DASHBOARD  |  20 AUTOMATED TRIALS",
             (26, 72), 0.48, MUTED, 1)

    # Main panel positions
    sim_x, sim_y, sim_w, sim_h = 20, 100, 650, 535
    draw_panel(dashboard, sim_x, sim_y, sim_w, sim_h,
               "POSITION TRAJECTORY  (RELATIVE TO LANDING TARGET)")

    sim_view = state["sim_canvas"].copy()
    draw_trajectory(sim_view, state["trajectory"])
    resized = cv2.resize(sim_view, (sim_w - 20, sim_h - 65))
    dashboard[sim_y + 42:sim_y + 42 + resized.shape[0],
              sim_x + 10:sim_x + 10 + resized.shape[1]] = resized

    # Right-side metric cards
    right_x = 690
    card_y = 100
    card_w = 220
    card_h = 105
    metrics = [
        ("TRIAL", f'{min(state["trial_index"] + 1, len(SCENARIOS))}/{len(SCENARIOS)}', BLUE),
        ("STATUS", state["status"], GREEN if state["status"] in ("TRACKING", "LANDING VERIFIED", "COMPLETED") else ORANGE),
        ("TRUE ERROR", f'{state["true_error"]:.2f} px', YELLOW),
        ("FILTERED ERROR", f'{state["filtered_error"]:.2f} px', BLUE),
        ("RECOVERY", str(state["recovery_count"]), ORANGE),
        ("STABILITY", f'{state["stable_frames"]}/{LANDING_STABILITY}', GREEN)
    ]

    for i, (label, value, color) in enumerate(metrics):
        col = i % 3
        row = i // 3
        x = right_x + col * (card_w + 12)
        y = card_y + row * (card_h + 12)
        draw_panel(dashboard, x, y, card_w, card_h, label)
        value_scale = 0.58 if len(value) > 13 else 0.78
        put_text(dashboard, value, (x + 14, y + 76), value_scale, color, 2)

    # Error charts
    chart_x = 690
    chart_w = 684
    draw_chart(
        dashboard, (chart_x, 330, chart_w, 225),
        "POSITION ERROR X / Y",
        [
            ("X error", state["x_error_history"]),
            ("Y error", state["y_error_history"])
        ],
        [BLUE, ORANGE]
    )

    draw_chart(
        dashboard, (chart_x, 570, chart_w, 225),
        "TRUE ERROR / FILTERED ERROR",
        [
            ("True", state["true_error_history"]),
            ("Filtered", state["filtered_error_history"])
        ],
        [GREEN, YELLOW]
    )

    # Footer and progress
    cv2.rectangle(dashboard, (20, 650), (670, 795), PANEL, -1)
    cv2.rectangle(dashboard, (20, 650), (670, 795), GRID, 1)
    put_text(dashboard, "SIMULATION PARAMETERS", (38, 680), 0.55, WHITE, 2)
    put_text(dashboard, f"Noise STD: {NOISE_STD:.2f} px",
             (38, 715), 0.46, MUTED, 1)
    put_text(dashboard, f"Moving Average Window: {FILTER_WINDOW}",
             (250, 715), 0.46, MUTED, 1)
    put_text(dashboard, f"Landing Tolerance: {LANDING_TOLERANCE:.1f} px",
             (38, 748), 0.46, MUTED, 1)
    put_text(dashboard, f"FPS target: {FPS}",
             (250, 748), 0.46, MUTED, 1)

    completed = len(state["results"])
    success = sum(1 for item in state["results"] if item["status"] == "SUCCESS")
    progress_x, progress_y, progress_w = 38, 770, 600
    cv2.rectangle(dashboard, (progress_x, progress_y),
                  (progress_x + progress_w, progress_y + 12), GRID, -1)
    fill_w = int(progress_w * completed / len(SCENARIOS))
    cv2.rectangle(dashboard, (progress_x, progress_y),
                  (progress_x + fill_w, progress_y + 12), GREEN, -1)
    put_text(dashboard, f"Completed: {completed}/{len(SCENARIOS)}  |  Success: {success}",
             (390, 680), 0.45, WHITE, 1)

    put_text(dashboard, "Press Q or ESC to exit",
             (24, 850), 0.45, MUTED, 1)
    put_text(dashboard, f"CSV: {CSV_FILE}",
             (24, 875), 0.40, MUTED, 1)

    return dashboard


# -------------------- EXPERIMENT STATE --------------------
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
observed_x = 0.0
observed_y = 0.0
trial_finished = False
all_finished = False
finished_display_frames = 0
trajectory = []
x_error_history = []
y_error_history = []
true_error_history = []
filtered_error_history = []
sim_canvas = np.full((SIM_HEIGHT, SIM_WIDTH, 3), (35, 35, 35), dtype=np.uint8)
trial_start_time = None
last_dashboard = None


def start_trial(index):
    global true_x, true_y, trial_frames, stable_frames
    global recovery_count, marker_was_lost, filter_history
    global filtered_x, filtered_y, trial_finished
    global finished_display_frames, trajectory
    global x_error_history, y_error_history
    global true_error_history, filtered_error_history
    global observed_x, observed_y, trial_start_time

    true_x, true_y = SCENARIOS[index]
    trial_frames = 0
    stable_frames = 0
    recovery_count = 0
    marker_was_lost = False
    filter_history = deque(maxlen=FILTER_WINDOW)
    filtered_x = 0.0
    filtered_y = 0.0
    observed_x = true_x
    observed_y = true_y
    trial_finished = False
    finished_display_frames = 0

    trajectory = [(true_x, true_y)]
    x_error_history = []
    y_error_history = []
    true_error_history = []
    filtered_error_history = []
    trial_start_time = time.time()

    print(
        f"\nMemulai Trial {index + 1}: "
        f"X={true_x}, Y={true_y}"
    )


def save_results():
    if not results:
        return

    fieldnames = [
        "trial", "initial_x", "initial_y",
        "true_error", "observed_error", "filtered_error",
        "time_seconds", "frames", "recovery_count", "status"
    ]

    with open(CSV_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    success_count = sum(1 for item in results if item["status"] == "SUCCESS")
    success_rate = 100.0 * success_count / len(results)
    avg_time = float(np.mean([item["time_seconds"] for item in results]))
    avg_true_error = float(np.mean([item["true_error"] for item in results]))
    avg_filtered_error = float(np.mean([item["filtered_error"] for item in results]))
    avg_recovery = float(np.mean([item["recovery_count"] for item in results]))

    print("\n========== RINGKASAN PRECISION LANDING V3.2 ==========")
    print(f"Jumlah pengujian          : {len(results)}")
    print(f"Berhasil                  : {success_count}")
    print(f"Success rate              : {success_rate:.2f}%")
    print(f"Rata-rata waktu           : {avg_time:.2f} detik")
    print(f"Rata-rata true error      : {avg_true_error:.2f} px")
    print(f"Rata-rata filtered error  : {avg_filtered_error:.2f} px")
    print(f"Rata-rata recovery        : {avg_recovery:.2f}")
    print(f"CSV tersimpan             : {CSV_FILE}")
    print("======================================================")

    print("\nDETAIL HASIL TRIAL:")
    for item in results:
        print(
            f'Trial {item["trial"]:02d} | {item["status"]} | '
            f'True Error: {item["true_error"]:.2f} px | '
            f'Filtered Error: {item["filtered_error"]:.2f} px | '
            f'Time: {item["time_seconds"]:.2f} s'
        )


def complete_trial():
    global trial_finished

    final_true_error = float(np.sqrt(true_x ** 2 + true_y ** 2))
    final_observed_error = float(np.sqrt(observed_x ** 2 + observed_y ** 2))
    final_filtered_error = float(np.sqrt(filtered_x ** 2 + filtered_y ** 2))
    elapsed_time = trial_frames / FPS

    result = {
        "trial": trial_index + 1,
        "initial_x": SCENARIOS[trial_index][0],
        "initial_y": SCENARIOS[trial_index][1],
        "true_error": round(final_true_error, 2),
        "observed_error": round(final_observed_error, 2),
        "filtered_error": round(final_filtered_error, 2),
        "time_seconds": round(elapsed_time, 2),
        "frames": trial_frames,
        "recovery_count": recovery_count,
        "status": "SUCCESS"
    }

    results.append(result)
    trial_finished = True

    print(
        f'Trial {trial_index + 1:02d} BERHASIL | '
        f'True Error: {final_true_error:.2f} px | '
        f'Filtered Error: {final_filtered_error:.2f} px | '
        f'Recovery: {recovery_count} | '
        f'Waktu: {elapsed_time:.2f} s'
    )


# -------------------- MAIN SIMULATION --------------------
print("======================================================")
print("PRECISION LANDING V3.2 - ADVANCED DASHBOARD")
print(f"Jumlah trial: {len(SCENARIOS)}")
print(f"Noise STD: {NOISE_STD} px | Filter window: {FILTER_WINDOW}")
print("Tekan Q atau ESC pada jendela dashboard untuk keluar.")
print("======================================================")

start_trial(trial_index)

try:
    while True:
        sim_canvas = np.full(
            (SIM_HEIGHT, SIM_WIDTH, 3),
            (35, 35, 35),
            dtype=np.uint8
        )

        if not all_finished and not trial_finished:
            trial_frames += 1

            marker_lost = any(
                start <= trial_frames <= end
                for start, end in DROPOUT_INTERVALS
            )

            # Synthetic camera frame: background + marker + quiet zone.
            detect_img = np.full(
                (SIM_HEIGHT, SIM_WIDTH, 3),
                (35, 35, 35),
                dtype=np.uint8
            )

            if not marker_lost:
                marker = create_marker()
                marker_center_x = int(CENTER_X + true_x)
                marker_center_y = int(CENTER_Y + true_y)

                half = MARKER_SIZE // 2
                x1 = marker_center_x - half
                y1 = marker_center_y - half
                x2 = x1 + MARKER_SIZE
                y2 = y1 + MARKER_SIZE

                if (
                    x1 - QUIET_ZONE >= 0 and y1 - QUIET_ZONE >= 0
                    and x2 + QUIET_ZONE <= SIM_WIDTH
                    and y2 + QUIET_ZONE <= SIM_HEIGHT
                ):
                    marker_bgr = cv2.cvtColor(marker, cv2.COLOR_GRAY2BGR)
                    detect_img[
                        y1 - QUIET_ZONE:y2 + QUIET_ZONE,
                        x1 - QUIET_ZONE:x2 + QUIET_ZONE
                    ] = 255
                    detect_img[y1:y2, x1:x2] = marker_bgr

                    sim_canvas[
                        y1 - QUIET_ZONE:y2 + QUIET_ZONE,
                        x1 - QUIET_ZONE:x2 + QUIET_ZONE
                    ] = 255
                    sim_canvas[y1:y2, x1:x2] = marker_bgr

            gray = cv2.cvtColor(detect_img, cv2.COLOR_BGR2GRAY)
            corners, ids, rejected = detect_markers(gray)

            marker_detected = (
                ids is not None and MARKER_ID in ids.flatten()
            )

            if marker_detected:
                if marker_was_lost:
                    recovery_count += 1
                    print(f"Trial {trial_index + 1}: Marker ditemukan kembali.")
                    filter_history.clear()

                marker_was_lost = False

                marker_position = np.where(
                    ids.flatten() == MARKER_ID
                )[0][0]
                marker_corners = corners[marker_position][0]

                measured_x = float(np.mean(marker_corners[:, 0]) - CENTER_X)
                measured_y = float(np.mean(marker_corners[:, 1]) - CENTER_Y)

                observed_x = measured_x + random.gauss(0, NOISE_STD)
                observed_y = measured_y + random.gauss(0, NOISE_STD)

                filtered_x, filtered_y = moving_average(
                    filter_history, (observed_x, observed_y)
                )

                control_x, control_y = fuzzy_controller(filtered_x, filtered_y)
                true_x -= control_x
                true_y -= control_y

                true_error = float(np.sqrt(true_x ** 2 + true_y ** 2))
                filtered_error = float(np.sqrt(filtered_x ** 2 + filtered_y ** 2))

                if (
                    true_error <= LANDING_TOLERANCE
                    and filtered_error <= LANDING_TOLERANCE
                ):
                    stable_frames += 1
                else:
                    stable_frames = 0

                if stable_frames >= LANDING_STABILITY:
                    complete_trial()

                # Draw detected marker boundary on the simulation view.
                if ids is not None:
                    try:
                        cv2.aruco.drawDetectedMarkers(sim_canvas, corners, ids)
                    except Exception:
                        pass

            else:
                if not marker_was_lost:
                    stable_frames = 0
                marker_was_lost = True
                stable_frames = 0

            # Record per-frame position and error histories.
            trajectory.append((true_x, true_y))
            x_error_history.append(float(true_x))
            y_error_history.append(float(true_y))
            true_error_history.append(float(np.sqrt(true_x ** 2 + true_y ** 2)))
            filtered_error_history.append(float(np.sqrt(filtered_x ** 2 + filtered_y ** 2)))

            # Periodic terminal diagnostics.
            if trial_frames % 30 == 0:
                print(
                    f"Trial {trial_index + 1} berjalan | Frame: {trial_frames} | "
                    f"Posisi X: {true_x:.2f} | Posisi Y: {true_y:.2f} | "
                    f"Detected: {marker_detected}"
                )

            if trial_finished:
                status = "LANDING VERIFIED"
            elif marker_detected:
                status = "TRACKING"
            else:
                status = "MARKER LOST - HOLD"

            current_true_error = float(np.sqrt(true_x ** 2 + true_y ** 2))
            current_filtered_error = float(np.sqrt(filtered_x ** 2 + filtered_y ** 2))

            state = {
                "trial_index": trial_index,
                "sim_canvas": sim_canvas,
                "trajectory": trajectory,
                "x_error_history": x_error_history,
                "y_error_history": y_error_history,
                "true_error_history": true_error_history,
                "filtered_error_history": filtered_error_history,
                "true_error": current_true_error,
                "filtered_error": current_filtered_error,
                "recovery_count": recovery_count,
                "stable_frames": stable_frames,
                "status": status,
                "results": results
            }

        elif trial_finished:
            finished_display_frames += 1
            status = "LANDING VERIFIED"

            state = {
                "trial_index": trial_index,
                "sim_canvas": sim_canvas,
                "trajectory": trajectory,
                "x_error_history": x_error_history,
                "y_error_history": y_error_history,
                "true_error_history": true_error_history,
                "filtered_error_history": filtered_error_history,
                "true_error": float(np.sqrt(true_x ** 2 + true_y ** 2)),
                "filtered_error": float(np.sqrt(filtered_x ** 2 + filtered_y ** 2)),
                "recovery_count": recovery_count,
                "stable_frames": stable_frames,
                "status": status,
                "results": results
            }

            if finished_display_frames >= 30:
                trial_index += 1
                if trial_index < len(SCENARIOS):
                    start_trial(trial_index)
                else:
                    all_finished = True
                    trial_finished = False
                    save_results()

        elif all_finished:
            status = "COMPLETED"
            state = {
                "trial_index": len(SCENARIOS) - 1,
                "sim_canvas": sim_canvas,
                "trajectory": trajectory,
                "x_error_history": x_error_history,
                "y_error_history": y_error_history,
                "true_error_history": true_error_history,
                "filtered_error_history": filtered_error_history,
                "true_error": float(np.sqrt(true_x ** 2 + true_y ** 2)),
                "filtered_error": float(np.sqrt(filtered_x ** 2 + filtered_y ** 2)),
                "recovery_count": recovery_count,
                "stable_frames": stable_frames,
                "status": status,
                "results": results
            }

        dashboard = draw_dashboard(state)
        last_dashboard = dashboard
        cv2.imshow("Precision Landing V3.2 - Advanced Dashboard", dashboard)

        key = cv2.waitKey(FRAME_DELAY) & 0xFF
        if key == ord("q") or key == 27:
            print("\nSimulasi dihentikan oleh pengguna.")
            break

        if all_finished:
            # Save final dashboard and a compact final error comparison chart.
            cv2.imwrite(FINAL_DASHBOARD_FILE, dashboard)

            summary = np.full((650, 1100, 3), BG, dtype=np.uint8)
            put_text(summary, "V3.2 FINAL ERROR SUMMARY", (30, 45), 0.9, WHITE, 2)
            if results:
                true_vals = [item["true_error"] for item in results]
                filt_vals = [item["filtered_error"] for item in results]
                draw_chart(
                    summary, (25, 75, 1050, 520),
                    "FINAL ERROR BY TRIAL",
                    [("True error", true_vals), ("Filtered error", filt_vals)],
                    [GREEN, YELLOW]
                )
            cv2.imwrite(SUMMARY_ERROR_FILE, summary)

            # Keep the completed dashboard visible until the user exits.
            continue

finally:
    cv2.destroyAllWindows()

print("\nProgram V3.2 selesai.")
if results:
    print(f"File CSV: {CSV_FILE}")
    print(f"Dashboard: {FINAL_DASHBOARD_FILE}")
    print(f"Grafik ringkasan: {SUMMARY_ERROR_FILE}")
