import cv2
import cv2.aruco as aruco
import numpy as np
import csv
import os
import time
from collections import deque

# ============================================================
# PRECISION LANDING V3.4
# Comparative Intelligent Filtering:
# Moving Average vs EMA vs Kalman Filter
# 4 noise levels x 20 scenarios x 3 filters = 240 trials
# ============================================================

SIM_W, SIM_H = 800, 600
DASH_W, DASH_H = 1400, 900
CENTER_X, CENTER_Y = SIM_W // 2, SIM_H // 2
FPS = 30
FRAME_DELAY = max(1, int(1000 / FPS))

MARKER_ID = 0
MARKER_SIZE = 120
QUIET_ZONE = 20

LANDING_TOLERANCE = 12.0
CONTROL_DEADBAND = 2.0
LANDING_STABILITY = 30
FILTER_WINDOW = 5

NOISE_LEVELS = [0.0, 1.5, 3.0, 5.0]
FILTER_METHODS = ["Moving Average", "EMA", "Kalman"]
EMA_ALPHA = 0.45
KALMAN_PROCESS_VARIANCE = 1.0
MAX_FRAMES_PER_TRIAL = 600

RANDOM_SEED = 34
DROPOUT_INTERVALS = [(15, 22), (45, 50)]

# Same 20 initial-position scenarios used in V3.2/V3.3.
SCENARIOS = [
    (120, 90), (-150, 100), (150, -120), (-180, -150), (80, -170),
    (170, 130), (-130, -170), (190, 60), (-70, 190), (40, -190),
    (200, -100), (-200, 80), (110, 180), (-160, -80), (60, 150),
    (-90, 130), (180, -180), (-190, -120), (140, -40), (-40, -140)
]

OUT_DIR = "results"
GRAPH_DIR = os.path.join(OUT_DIR, "graphs")
os.makedirs(GRAPH_DIR, exist_ok=True)

TRIAL_CSV = os.path.join(OUT_DIR, "precision_landing_v3_4_trials.csv")
SUMMARY_CSV = os.path.join(OUT_DIR, "precision_landing_v3_4_summary.csv")
REPORT_TXT = os.path.join(OUT_DIR, "precision_landing_v3_4_report.txt")
DASH_PNG = os.path.join(GRAPH_DIR, "v3_4_final_dashboard.png")

# OpenCV ArUco compatibility
aruco_dict = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)
if hasattr(aruco, "DetectorParameters"):
    aruco_params = aruco.DetectorParameters()
else:
    aruco_params = aruco.DetectorParameters_create()

if hasattr(aruco, "ArucoDetector"):
    aruco_detector = aruco.ArucoDetector(aruco_dict, aruco_params)
else:
    aruco_detector = None

if hasattr(aruco, "generateImageMarker"):
    MARKER = aruco.generateImageMarker(aruco_dict, MARKER_ID, MARKER_SIZE)
else:
    MARKER = aruco.drawMarker(aruco_dict, MARKER_ID, MARKER_SIZE)

# Dashboard colors (BGR)
BG = (25, 30, 38)
PANEL = (48, 58, 70)
WHITE = (240, 244, 248)
MUTED = (165, 177, 190)
GREEN = (70, 220, 130)
BLUE = (255, 175, 70)
ORANGE = (0, 165, 255)
YELLOW = (0, 220, 255)
PURPLE = (220, 130, 210)
GRID = (75, 87, 101)
METHOD_COLORS = {
    "Moving Average": BLUE,
    "EMA": ORANGE,
    "Kalman": GREEN
}


def detect(gray):
    if aruco_detector is not None:
        return aruco_detector.detectMarkers(gray)
    return aruco.detectMarkers(gray, aruco_dict, parameters=aruco_params)


def controller(error_x, error_y):
    """Retained V3.3 threshold-based proportional controller."""
    distance = float(np.hypot(error_x, error_y))
    if distance <= CONTROL_DEADBAND:
        return 0.0, 0.0
    if distance <= 30:
        correction = 0.25 * distance
    elif distance <= 80:
        correction = 0.30 * distance
    else:
        correction = 0.40 * distance
    correction = min(correction, 10.0)
    return (error_x / distance) * correction, (error_y / distance) * correction


class PositionFilters:
    """Three independent 2D position estimators."""

    def __init__(self, method, noise_std):
        self.method = method
        self.noise_std = float(noise_std)
        self.history = deque(maxlen=FILTER_WINDOW)
        self.ema = None

        # Independent scalar covariance for X and Y.
        # Measurement variance is floored to avoid division by zero
        # in the zero-noise experiment.
        self.measurement_variance = max(self.noise_std ** 2, 1e-6)
        self.process_variance = KALMAN_PROCESS_VARIANCE
        self.kx = None
        self.ky = None
        self.px = 1.0
        self.py = 1.0

    def reset_after_dropout(self):
        # Keep the current estimate, but discard stale MA samples.
        self.history.clear()

    def update(self, measured_x, measured_y):
        measurement = np.array([measured_x, measured_y], dtype=float)

        if self.method == "Moving Average":
            self.history.append((float(measured_x), float(measured_y)))
            values = np.asarray(self.history, dtype=float)
            estimate = np.mean(values, axis=0)
            return float(estimate[0]), float(estimate[1])

        if self.method == "EMA":
            if self.ema is None:
                self.ema = measurement.copy()
            else:
                self.ema = EMA_ALPHA * measurement + (1.0 - EMA_ALPHA) * self.ema
            return float(self.ema[0]), float(self.ema[1])

        # 2D constant-position Kalman estimator.
        # Prediction: x(k|k-1) = x(k-1|k-1)
        # Covariance grows by process variance.
        if self.kx is None:
            self.kx, self.ky = float(measured_x), float(measured_y)
            self.px = self.py = 1.0
            return self.kx, self.ky

        self.px += self.process_variance
        self.py += self.process_variance
        gain_x = self.px / (self.px + self.measurement_variance)
        gain_y = self.py / (self.py + self.measurement_variance)

        self.kx += gain_x * (float(measured_x) - self.kx)
        self.ky += gain_y * (float(measured_y) - self.ky)
        self.px *= (1.0 - gain_x)
        self.py *= (1.0 - gain_y)
        return self.kx, self.ky


def put_text(img, text, pos, scale=0.52, color=WHITE, thick=1):
    cv2.putText(img, str(text), pos, cv2.FONT_HERSHEY_SIMPLEX,
                scale, color, thick, cv2.LINE_AA)


def draw_panel(img, x, y, w, h, title):
    cv2.rectangle(img, (x, y), (x + w, y + h), PANEL, -1)
    cv2.rectangle(img, (x, y), (x + w, y + h), GRID, 1)
    put_text(img, title, (x + 14, y + 25), 0.52, WHITE, 2)


def draw_chart(img, rect, title, series, colors):
    x, y, w, h = rect
    draw_panel(img, x, y, w, h, title)
    left, right, top, bottom = x + 48, x + w - 15, y + 45, y + h - 30
    for i in range(5):
        yy = top + i * (bottom - top) // 4
        cv2.line(img, (left, yy), (right, yy), GRID, 1)

    values = [float(v) for _, arr in series for v in arr]
    if not values:
        put_text(img, "Waiting for data...", (left + 8, top + 30), 0.42, MUTED)
        return

    low = min(0.0, min(values))
    high = max(1.0, max(values))
    if high - low < 1e-9:
        high = low + 1.0

    for idx, (label, arr) in enumerate(series):
        if len(arr) < 2:
            continue
        points = []
        for i, value in enumerate(arr):
            px = left + i * (right - left) // max(1, len(arr) - 1)
            py = bottom - int((float(value) - low) / (high - low) * (bottom - top))
            points.append((px, py))
        cv2.polylines(img, [np.asarray(points, np.int32)], False,
                      colors[idx % len(colors)], 2, cv2.LINE_AA)
        lx = left + idx * 150
        cv2.line(img, (lx, y + h - 12), (lx + 18, y + h - 12),
                 colors[idx % len(colors)], 2)
        put_text(img, label, (lx + 24, y + h - 8), 0.34, MUTED)


def make_dashboard(state):
    img = np.full((DASH_H, DASH_W, 3), BG, np.uint8)
    put_text(img, "PRECISION LANDING V3.4", (24, 42), 1.0, WHITE, 2)
    put_text(img, "COMPARATIVE FILTER TEST  |  3 METHODS x 4 NOISE LEVELS x 20 TRIALS",
             (26, 72), 0.46, MUTED)

    # Trajectory panel
    draw_panel(img, 20, 100, 650, 535, "POSITION TRAJECTORY (RELATIVE TO LANDING TARGET)")
    sim = np.full((SIM_H, SIM_W, 3), (35, 35, 35), np.uint8)
    cv2.circle(sim, (CENTER_X, CENTER_Y), int(LANDING_TOLERANCE), GREEN, 2)
    cv2.circle(sim, (CENTER_X, CENTER_Y), 4, GREEN, -1)
    cv2.line(sim, (CENTER_X - 30, CENTER_Y), (CENTER_X + 30, CENTER_Y), YELLOW, 1)
    cv2.line(sim, (CENTER_X, CENTER_Y - 30), (CENTER_X, CENTER_Y + 30), YELLOW, 1)
    traj = state["trajectory"]
    if len(traj) > 1:
        pts = [(int(np.clip(CENTER_X + px, 0, SIM_W - 1)),
                int(np.clip(CENTER_Y + py, 0, SIM_H - 1))) for px, py in traj]
        cv2.polylines(sim, [np.asarray(pts, np.int32)], False, BLUE, 2, cv2.LINE_AA)
    if traj:
        px, py = traj[-1]
        cv2.circle(sim, (int(np.clip(CENTER_X + px, 0, SIM_W - 1)),
                         int(np.clip(CENTER_Y + py, 0, SIM_H - 1))),
                   10, BLUE, -1, cv2.LINE_AA)
    sim = cv2.resize(sim, (630, 470))
    img[142:612, 30:660] = sim

    total = len(FILTER_METHODS) * len(NOISE_LEVELS) * len(SCENARIOS)
    done = len(state["rows"])
    successes = sum(r["status"] == "SUCCESS" for r in state["rows"])
    cards = [
        ("TOTAL TRIAL", f"{done}/{total}", BLUE),
        ("STATUS", state["status"], GREEN),
        ("FILTER", state["method"], PURPLE),
        ("NOISE LEVEL", f'{state["noise"]:.1f} px', YELLOW),
        ("TRUE ERROR", f'{state["true_error"]:.2f} px', YELLOW),
        ("FILTERED ERROR", f'{state["filtered_error"]:.2f} px', BLUE)
    ]
    for i, (label, value, color) in enumerate(cards):
        x = 690 + (i % 3) * 228
        y = 100 + (i // 3) * 117
        draw_panel(img, x, y, 216, 105, label)
        put_text(img, value, (x + 13, y + 76),
                 0.53 if len(value) > 13 else 0.66, color, 2)

    draw_chart(img, (690, 345, 684, 210), "POSITION ERROR X / Y",
               [("X error", state["xhist"]), ("Y error", state["yhist"])],
               [BLUE, ORANGE])
    draw_chart(img, (690, 570, 684, 210), "TRUE ERROR / FILTERED ERROR",
               [("True", state["thist"]), ("Filtered", state["fhist"])],
               [GREEN, YELLOW])

    draw_panel(img, 20, 650, 650, 145, "EXPERIMENT PROGRESS")
    put_text(img, f'Noise STD: {state["noise"]:.1f} px    Method: {state["method"]}',
             (38, 700), 0.46, MUTED)
    put_text(img, f"Filter window: {FILTER_WINDOW}    EMA alpha: {EMA_ALPHA:.2f}    Kalman Q: {KALMAN_PROCESS_VARIANCE:.1f}",
             (38, 735), 0.40, MUTED)
    put_text(img, f"Completed: {done}/{total}    Success: {successes}    Success rate: {100*successes/max(1, done):.1f}%",
             (38, 770), 0.43, WHITE)
    put_text(img, "Press Q or ESC to stop; completed trials are saved.",
             (24, 850), 0.43, MUTED)
    put_text(img, f"CSV: {TRIAL_CSV}", (24, 875), 0.40, MUTED)
    return img


def summarize(rows):
    summary = []
    for method in FILTER_METHODS:
        for noise in NOISE_LEVELS:
            group = [r for r in rows
                     if r["filter_method"] == method and r["noise_std"] == noise]
            if not group:
                continue
            successful = [r for r in group if r["status"] == "SUCCESS"]
            true_errors = [r["true_error_px"] for r in group]
            filtered_errors = [r["filtered_error_px"] for r in group]
            times = [r["time_seconds"] for r in group]
            summary.append({
                "filter_method": method,
                "noise_std": noise,
                "trials_completed": len(group),
                "success_count": len(successful),
                "success_rate_percent": round(100 * len(successful) / len(group), 2),
                "mean_true_error_px": round(float(np.mean(true_errors)), 3),
                "std_true_error_px": round(float(np.std(true_errors, ddof=1)) if len(group) > 1 else 0.0, 3),
                "max_true_error_px": round(float(np.max(true_errors)), 3),
                "mean_filtered_error_px": round(float(np.mean(filtered_errors)), 3),
                "std_filtered_error_px": round(float(np.std(filtered_errors, ddof=1)) if len(group) > 1 else 0.0, 3),
                "max_filtered_error_px": round(float(np.max(filtered_errors)), 3),
                "mean_time_seconds": round(float(np.mean(times)), 3),
                "mean_recovery_count": round(float(np.mean([r["recovery_count"] for r in group])), 3)
            })
    return summary


def save_outputs(rows):
    if not rows:
        return
    with open(TRIAL_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = summarize(rows)
    if summary:
        with open(SUMMARY_CSV, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
            writer.writeheader()
            writer.writerows(summary)

        with open(REPORT_TXT, "w", encoding="utf-8") as f:
            f.write("LAPORAN EVALUASI PRECISION LANDING V3.4\n")
            f.write("Perbandingan Moving Average, EMA, dan Kalman Filter.\n")
            f.write(f"Trial tersimpan: {len(rows)} dari "
                    f"{len(FILTER_METHODS)*len(NOISE_LEVELS)*len(SCENARIOS)}\n\n")
            for item in summary:
                f.write(
                    f'{item["filter_method"]} | Noise {item["noise_std"]:.1f} px | '
                    f'{item["success_count"]}/{item["trials_completed"]} sukses | '
                    f'Success rate {item["success_rate_percent"]:.2f}% | '
                    f'Mean true error {item["mean_true_error_px"]:.3f} px | '
                    f'Mean filtered error {item["mean_filtered_error_px"]:.3f} px | '
                    f'Mean time {item["mean_time_seconds"]:.3f} s\n'
                )
            f.write("\nCatatan: hasil berlaku untuk model dan skenario simulasi yang diuji, bukan validasi penerbangan nyata.\n")
    return summary


def create_common_noise_sequences():
    """Pre-generate noise so all filters use the same noise sequence per case."""
    rng = np.random.default_rng(RANDOM_SEED)
    sequences = {}
    for noise in NOISE_LEVELS:
        for scenario_idx in range(len(SCENARIOS)):
            sequences[(noise, scenario_idx)] = rng.normal(
                0.0, noise, size=(MAX_FRAMES_PER_TRIAL, 2)
            )
    return sequences


def run_trial(method, noise, scenario_idx, noise_sequence, rows, window_name):
    start_x, start_y = SCENARIOS[scenario_idx]
    x, y = float(start_x), float(start_y)
    estimator = PositionFilters(method, noise)
    stable = 0
    recovery = 0
    marker_was_lost = False
    trajectory = [(x, y)]
    xhist, yhist, thist, fhist = [], [], [], []
    filtered_x, filtered_y = x, y
    status = "TRACKING"
    frame = 0

    while stable < LANDING_STABILITY and frame < MAX_FRAMES_PER_TRIAL:
        frame += 1
        lost = any(a <= frame <= b for a, b in DROPOUT_INTERVALS)

        detect_img = np.zeros((SIM_H, SIM_W), np.uint8)
        if not lost:
            cx, cy = int(CENTER_X + x), int(CENTER_Y + y)
            half = MARKER_SIZE // 2
            x1, y1, x2, y2 = cx - half, cy - half, cx + half, cy + half
            if (x1 - QUIET_ZONE >= 0 and y1 - QUIET_ZONE >= 0
                    and x2 + QUIET_ZONE <= SIM_W and y2 + QUIET_ZONE <= SIM_H):
                detect_img[y1 - QUIET_ZONE:y2 + QUIET_ZONE,
                           x1 - QUIET_ZONE:x2 + QUIET_ZONE] = 255
                detect_img[y1:y2, x1:x2] = MARKER

        corners, ids, _ = detect(detect_img)
        detected = ids is not None and MARKER_ID in ids.flatten()

        if detected:
            if marker_was_lost:
                recovery += 1
                estimator.reset_after_dropout()
            marker_was_lost = False
            marker_idx = int(np.where(ids.flatten() == MARKER_ID)[0][0])
            marker_points = corners[marker_idx][0]
            measured_x = float(np.mean(marker_points[:, 0]) - CENTER_X)
            measured_y = float(np.mean(marker_points[:, 1]) - CENTER_Y)

            noise_x, noise_y = noise_sequence[frame - 1]
            observed_x = measured_x + float(noise_x)
            observed_y = measured_y + float(noise_y)
            filtered_x, filtered_y = estimator.update(observed_x, observed_y)

            ux, uy = controller(filtered_x, filtered_y)
            x -= ux
            y -= uy

            true_error = float(np.hypot(x, y))
            filtered_error = float(np.hypot(filtered_x, filtered_y))
            if true_error <= LANDING_TOLERANCE and filtered_error <= LANDING_TOLERANCE:
                stable += 1
                status = "LANDING VERIFY"
            else:
                stable = 0
                status = "TRACKING"
        else:
            if not marker_was_lost:
                stable = 0
                estimator.reset_after_dropout()
            marker_was_lost = True
            stable = 0
            status = "MARKER LOST - HOLD"
            true_error = float(np.hypot(x, y))
            filtered_error = float(np.hypot(filtered_x, filtered_y))

        trajectory.append((x, y))
        xhist.append(float(x))
        yhist.append(float(y))
        thist.append(float(np.hypot(x, y)))
        fhist.append(float(np.hypot(filtered_x, filtered_y)))

        state = {
            "rows": rows, "trajectory": trajectory,
            "xhist": xhist, "yhist": yhist,
            "thist": thist, "fhist": fhist,
            "noise": noise, "method": method,
            "true_error": float(np.hypot(x, y)),
            "filtered_error": float(np.hypot(filtered_x, filtered_y)),
            "status": status
        }
        dashboard = make_dashboard(state)
        cv2.imshow(window_name, dashboard)
        key = cv2.waitKey(FRAME_DELAY) & 0xFF
        if key in (ord("q"), 27):
            status = "INTERRUPTED"
            break

    final_true = float(np.hypot(x, y))
    final_filtered = float(np.hypot(filtered_x, filtered_y))
    final_status = "SUCCESS" if stable >= LANDING_STABILITY else (
        "INTERRUPTED" if status == "INTERRUPTED" else "FAILED"
    )
    result = {
        "filter_method": method,
        "noise_std": noise,
        "trial": scenario_idx + 1,
        "initial_x": start_x,
        "initial_y": start_y,
        "true_error_px": round(final_true, 3),
        "filtered_error_px": round(final_filtered, 3),
        "time_seconds": round(frame / FPS, 3),
        "frames": frame,
        "recovery_count": recovery,
        "stable_frames": stable,
        "status": final_status
    }
    return result, dashboard, final_status == "INTERRUPTED"


def main():
    rows = []
    total = len(FILTER_METHODS) * len(NOISE_LEVELS) * len(SCENARIOS)
    noise_sequences = create_common_noise_sequences()
    window_name = "Precision Landing V3.4 - Filter Comparison"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, DASH_W, DASH_H)

    print("=" * 68)
    print("PRECISION LANDING V3.4 - COMPARATIVE INTELLIGENT FILTERING")
    print("Methods:", ", ".join(FILTER_METHODS))
    print("Noise levels:", NOISE_LEVELS)
    print(f"Trials: {len(SCENARIOS)} per method/noise | Total planned: {total}")
    print("Press Q or ESC to stop; completed trials will be saved.")
    print("=" * 68)

    interrupted = False
    last_dashboard = np.full((DASH_H, DASH_W, 3), BG, np.uint8)

    try:
        for method in FILTER_METHODS:
            if interrupted:
                break
            for noise in NOISE_LEVELS:
                if interrupted:
                    break
                for scenario_idx in range(len(SCENARIOS)):
                    sequence = noise_sequences[(noise, scenario_idx)]
                    result, last_dashboard, interrupted = run_trial(
                        method, noise, scenario_idx, sequence, rows, window_name
                    )
                    rows.append(result)
                    save_outputs(rows)
                    print(
                        f'{method:14s} | Noise {noise:3.1f} px | '
                        f'Trial {scenario_idx+1:02d}/20 | {result["status"]:11s} | '
                        f'True {result["true_error_px"]:6.2f} px | '
                        f'Filtered {result["filtered_error_px"]:6.2f} px | '
                        f'{result["time_seconds"]:5.2f} s'
                    )
                    if interrupted:
                        break

        summary = save_outputs(rows)
        done = len(rows)
        success_count = sum(r["status"] == "SUCCESS" for r in rows)
        final_state = {
            "rows": rows,
            "trajectory": [],
            "xhist": [], "yhist": [], "thist": [], "fhist": [],
            "noise": rows[-1]["noise_std"] if rows else 0.0,
            "method": rows[-1]["filter_method"] if rows else "N/A",
            "true_error": rows[-1]["true_error_px"] if rows else 0.0,
            "filtered_error": rows[-1]["filtered_error_px"] if rows else 0.0,
            "status": "COMPLETED" if done == total and not interrupted else "INTERRUPTED"
        }
        final_dashboard = make_dashboard(final_state)
        cv2.imwrite(DASH_PNG, final_dashboard)

        print("\n========== V3.4 SUMMARY ==========")
        print(f"Trials recorded: {done}/{total}")
        print(f"Successful: {success_count}/{done} ({100*success_count/max(1, done):.1f}%)")
        if summary:
            for item in summary:
                print(
                    f'{item["filter_method"]:14s} | Noise {item["noise_std"]:3.1f} | '
                    f'Success {item["success_count"]:2d}/{item["trials_completed"]:2d} | '
                    f'True {item["mean_true_error_px"]:.3f} px | '
                    f'Filtered {item["mean_filtered_error_px"]:.3f} px | '
                    f'Time {item["mean_time_seconds"]:.3f} s'
                )
        print("Detail CSV:", TRIAL_CSV)
        print("Summary CSV:", SUMMARY_CSV)
        print("Report:", REPORT_TXT)
        print("Dashboard:", DASH_PNG)

        while not interrupted:
            cv2.imshow(window_name, final_dashboard)
            key = cv2.waitKey(100) & 0xFF
            if key in (ord("q"), 27):
                break
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
