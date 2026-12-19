"""
precision_landing_batch.py
Pengujian statistik (banyak run) untuk simulasi 2D Precision Landing.

- Headless: tidak membuka jendela, tidak perlu cv2.imshow.
- Pengukuran posisi tetap lewat deteksi ArUco pada gambar sintetis
  (sama seperti V3.1: marker + quiet zone putih, tanpa overlay).
- Seed dibuat sama untuk semua konfigurasi (paired comparison).
- Semua konfigurasi memakai kriteria berhenti yang sama:
  LANDING_STABILITY frame berturut-turut memenuhi syarat validasi.

CATATAN METODOLOGI:
  true_error adalah ground truth simulasi, hanya untuk EVALUASI.
  Konfigurasi "V2style" dan "V3style" adalah rekonstruksi berdasarkan
  parameter yang dicatat, BUKAN kode asli V2/V3.
"""

import argparse
import csv
import math
import random
import time
from collections import deque

import cv2
import cv2.aruco as aruco
import numpy as np

# ==================================================
# PARAMETER (sama dengan V3.1)
# ==================================================

WIDTH = 800
HEIGHT = 600
CENTER_X = WIDTH // 2
CENTER_Y = HEIGHT // 2

MARKER_ID = 0
MARKER_SIZE = 120
QUIET_ZONE = 20

LANDING_TOLERANCE = 12.0
CONTROL_DEADBAND = 2.0
LANDING_STABILITY = 30

NOISE_STD = 1.5
FILTER_WINDOW = 5

SIMULATION_FPS = 30
MAX_FRAMES = 900  # batas waktu per trial (30 detik)

SCENARIOS = [
    (120, 90),
    (-150, 100),
    (150, -120),
    (-180, -150),
    (80, -170),
]

DROPOUT_INTERVALS = [
    (15, 22),
    (45, 50),
]

# ==================================================
# KONFIGURASI YANG DIBANDINGKAN
# ==================================================

CONFIGS = {
    # Acuan: controller radial gaya V2, tanpa noise dan tanpa dropout.
    "V2style": {
        "controller": "v2",
        "noise": False,
        "dropout": False,
        "filter": False,
        "validate": "observed",
    },
    # Gaya V3: noise + dropout, tanpa filter, validasi hanya dari
    # pengukuran. Controller diasumsikan sama dengan V2.
    "V3style": {
        "controller": "v2",
        "noise": True,
        "dropout": True,
        "filter": False,
        "validate": "observed",
    },
    # V3.1 tanpa filter (isolasi efek moving average).
    "V3.1_nofilter": {
        "controller": "v31",
        "noise": True,
        "dropout": True,
        "filter": False,
        "validate": "true_and_filtered",
    },
    # V3.1 lengkap.
    "V3.1": {
        "controller": "v31",
        "noise": True,
        "dropout": True,
        "filter": True,
        "validate": "true_and_filtered",
    },
}

# ==================================================
# ARUCO (kompatibel OpenCV lama & baru)
# ==================================================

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
        return aruco.generateImageMarker(
            dictionary, MARKER_ID, MARKER_SIZE
        )
    return aruco.drawMarker(dictionary, MARKER_ID, MARKER_SIZE)


def detect_markers(gray):
    if detector is not None:
        return detector.detectMarkers(gray)
    return aruco.detectMarkers(gray, dictionary, parameters=parameters)


MARKER_IMAGE = create_marker()


def measure_marker(true_x, true_y):
    """Render marker lalu deteksi. Return (x, y) relatif pusat, atau None."""
    marker_center_x = int(CENTER_X + true_x)
    marker_center_y = int(CENTER_Y + true_y)

    half = MARKER_SIZE // 2
    quiet = QUIET_ZONE

    x1 = marker_center_x - half
    y1 = marker_center_y - half
    x2 = x1 + MARKER_SIZE
    y2 = y1 + MARKER_SIZE

    if not (
        x1 - quiet >= 0 and y1 - quiet >= 0
        and x2 + quiet <= WIDTH and y2 + quiet <= HEIGHT
    ):
        return None

    gray = np.full((HEIGHT, WIDTH), 35, dtype=np.uint8)
    gray[y1 - quiet:y2 + quiet, x1 - quiet:x2 + quiet] = 255
    gray[y1:y2, x1:x2] = MARKER_IMAGE

    corners, ids, _ = detect_markers(gray)

    if ids is None or MARKER_ID not in ids.flatten():
        return None

    idx = int(np.where(ids.flatten() == MARKER_ID)[0][0])
    pts = corners[idx][0]

    return (
        float(np.mean(pts[:, 0]) - CENTER_X),
        float(np.mean(pts[:, 1]) - CENTER_Y),
    )


# ==================================================
# CONTROLLER
# ==================================================

def controller_v2(error_x, error_y):
    distance = math.hypot(error_x, error_y)

    if distance == 0:
        return 0.0, 0.0

    if distance <= 40:
        correction = 0.20 * distance
    elif distance <= 100:
        correction = 0.30 * distance
    else:
        correction = 0.40 * distance

    correction = min(correction, 12.0)

    return (
        (error_x / distance) * correction,
        (error_y / distance) * correction,
    )


def controller_v31(error_x, error_y):
    distance = math.hypot(error_x, error_y)

    if distance <= CONTROL_DEADBAND:
        return 0.0, 0.0

    if distance <= 30:
        correction = 0.25 * distance
    elif distance <= 80:
        correction = 0.30 * distance
    else:
        correction = 0.40 * distance

    correction = min(correction, 10.0)

    return (
        (error_x / distance) * correction,
        (error_y / distance) * correction,
    )


CONTROLLERS = {"v2": controller_v2, "v31": controller_v31}

# ==================================================
# SATU TRIAL
# ==================================================

def run_trial(cfg, init_x, init_y, seed):
    rng = random.Random(seed)
    control = CONTROLLERS[cfg["controller"]]

    true_x, true_y = float(init_x), float(init_y)

    history = deque(maxlen=FILTER_WINDOW)
    observed_x = observed_y = 0.0
    filtered_x = filtered_y = 0.0

    stable = 0
    recoveries = 0
    was_lost = False
    t_enter = None
    authorized = False
    frame = 0

    for frame in range(1, MAX_FRAMES + 1):

        lost = cfg["dropout"] and any(
            s <= frame <= e for s, e in DROPOUT_INTERVALS
        )

        measurement = None if lost else measure_marker(true_x, true_y)

        if measurement is not None:

            if was_lost:
                recoveries += 1
                history.clear()

            was_lost = False

            measured_x, measured_y = measurement

            if cfg["noise"]:
                observed_x = measured_x + rng.gauss(0, NOISE_STD)
                observed_y = measured_y + rng.gauss(0, NOISE_STD)
            else:
                observed_x, observed_y = measured_x, measured_y

            if cfg["filter"]:
                history.append((observed_x, observed_y))
                filtered_x = float(np.mean([h[0] for h in history]))
                filtered_y = float(np.mean([h[1] for h in history]))
            else:
                filtered_x, filtered_y = observed_x, observed_y

            control_x, control_y = control(filtered_x, filtered_y)

            true_x -= control_x
            true_y -= control_y

            true_error = math.hypot(true_x, true_y)
            filtered_error = math.hypot(filtered_x, filtered_y)
            observed_error = math.hypot(observed_x, observed_y)

            if cfg["validate"] == "observed":
                ok = observed_error <= LANDING_TOLERANCE
            else:
                ok = (
                    true_error <= LANDING_TOLERANCE
                    and filtered_error <= LANDING_TOLERANCE
                )

            stable = stable + 1 if ok else 0

        else:
            was_lost = True
            stable = 0

        if t_enter is None and math.hypot(true_x, true_y) <= LANDING_TOLERANCE:
            t_enter = frame

        if stable >= LANDING_STABILITY:
            authorized = True
            break

    final_true = math.hypot(true_x, true_y)

    return {
        "authorized": authorized,
        "success": authorized and final_true <= LANDING_TOLERANCE,
        "false_authorization": authorized and final_true > LANDING_TOLERANCE,
        "frames": frame,
        "time_s": frame / SIMULATION_FPS,
        "t_enter_s": None if t_enter is None else t_enter / SIMULATION_FPS,
        "final_true_error": final_true,
        "final_observed_error": math.hypot(observed_x, observed_y),
        "final_filtered_error": math.hypot(filtered_x, filtered_y),
        "recoveries": recoveries,
    }


# ==================================================
# STATISTIK
# ==================================================

def wilson_interval(successes, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = successes / n
    denom = 1 + z ** 2 / n
    center = (p + z ** 2 / (2 * n)) / denom
    margin = (
        z * math.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / denom
    )
    return max(0.0, center - margin), min(1.0, center + margin)


def mean_std(values):
    values = [v for v in values if v is not None]
    if not values:
        return float("nan"), float("nan")
    mean = float(np.mean(values))
    std = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
    return mean, std


def summarize(rows):
    n = len(rows)
    n_success = sum(r["success"] for r in rows)
    n_false = sum(r["false_authorization"] for r in rows)
    n_auth = sum(r["authorized"] for r in rows)
    low, high = wilson_interval(n_success, n)

    authorized_rows = [r for r in rows if r["authorized"]]

    time_mean, time_std = mean_std([r["time_s"] for r in authorized_rows])
    enter_mean, enter_std = mean_std([r["t_enter_s"] for r in rows])
    err_mean, err_std = mean_std(
        [r["final_true_error"] for r in authorized_rows]
    )
    err_max = (
        max(r["final_true_error"] for r in authorized_rows)
        if authorized_rows else float("nan")
    )

    return {
        "n_runs": n,
        "authorized": n_auth,
        "success": n_success,
        "success_rate": n_success / n if n else 0.0,
        "success_ci_low": low,
        "success_ci_high": high,
        "false_authorizations": n_false,
        "timeouts": n - n_auth,
        "time_mean_s": time_mean,
        "time_std_s": time_std,
        "t_enter_mean_s": enter_mean,
        "t_enter_std_s": enter_std,
        "final_true_error_mean": err_mean,
        "final_true_error_std": err_std,
        "final_true_error_max": err_max,
    }


def fmt(x, digits=2):
    return "n/a" if x != x else f"{x:.{digits}f}"


# ==================================================
# MAIN
# ==================================================

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=30,
                        help="jumlah run per skenario per konfigurasi")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--configs", nargs="+", default=list(CONFIGS),
                        choices=list(CONFIGS))
    parser.add_argument("--prefix", default="precision_landing_batch")
    args = parser.parse_args()

    print(f"OpenCV {cv2.__version__} | runs/skenario: {args.runs} | "
          f"seed dasar: {args.seed}")
    print(f"Toleransi: {LANDING_TOLERANCE} px | "
          f"Stabilitas: {LANDING_STABILITY} frame | "
          f"Batas waktu: {MAX_FRAMES / SIMULATION_FPS:.0f} detik")

    run_rows = []
    summary_rows = []
    start = time.time()

    for name in args.configs:
        cfg = CONFIGS[name]
        config_rows = []

        for s_idx, (ix, iy) in enumerate(SCENARIOS):
            scenario_rows = []

            for run in range(args.runs):
                seed = args.seed * 1_000_000 + s_idx * 1_000 + run
                result = run_trial(cfg, ix, iy, seed)

                row = {
                    "config": name,
                    "scenario": s_idx + 1,
                    "initial_x": ix,
                    "initial_y": iy,
                    "run": run + 1,
                    "seed": seed,
                    **result,
                }
                scenario_rows.append(row)

            config_rows.extend(scenario_rows)
            run_rows.extend(scenario_rows)

            summary_rows.append({
                "config": name,
                "scenario": s_idx + 1,
                **summarize(scenario_rows),
            })
            print(f"  [{name}] skenario {s_idx + 1}/{len(SCENARIOS)} selesai")

        summary_rows.append({
            "config": name,
            "scenario": "ALL",
            **summarize(config_rows),
        })

    # ---- simpan CSV ----
    run_file = f"{args.prefix}_runs.csv"
    with open(run_file, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=run_rows[0].keys())
        writer.writeheader()
        writer.writerows(run_rows)

    summary_file = f"{args.prefix}_summary.csv"
    with open(summary_file, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=summary_rows[0].keys())
        writer.writeheader()
        writer.writerows(summary_rows)

    # ---- cetak ringkasan keseluruhan ----
    print("\n" + "=" * 100)
    print("RINGKASAN (semua skenario digabung)")
    print("=" * 100)
    print(
        f"{'Konfigurasi':<15}{'N':>5}{'Sukses':>9}{'CI95% sukses':>16}"
        f"{'FalseAuth':>11}{'Timeout':>9}{'Waktu (s)':>16}"
        f"{'Masuk tol (s)':>16}{'Err akhir (px)':>18}{'Err maks':>10}"
    )

    for row in summary_rows:
        if row["scenario"] != "ALL":
            continue
        ci = (f"{row['success_ci_low'] * 100:.0f}-"
              f"{row['success_ci_high'] * 100:.0f}%")
        print(
            f"{row['config']:<15}{row['n_runs']:>5}"
            f"{row['success']:>9}{ci:>16}"
            f"{row['false_authorizations']:>11}{row['timeouts']:>9}"
            f"{fmt(row['time_mean_s']) + '±' + fmt(row['time_std_s']):>16}"
            f"{fmt(row['t_enter_mean_s']) + '±' + fmt(row['t_enter_std_s']):>16}"
            f"{fmt(row['final_true_error_mean']) + '±' + fmt(row['final_true_error_std']):>18}"
            f"{fmt(row['final_true_error_max']):>10}"
        )

    print("\nKeterangan:")
    print("- Sukses     : otorisasi mendarat DAN true error <= toleransi.")
    print("- FalseAuth  : otorisasi mendarat padahal true error > toleransi.")
    print("- Waktu/Err akhir dihitung hanya dari run yang mendapat otorisasi.")
    print("- 'Masuk tol': waktu pertama true error <= toleransi (tidak "
          "terpengaruh reset stabilitas oleh dropout).")
    print(f"\nFile: {run_file}, {summary_file}")
    print(f"Durasi total: {time.time() - start:.1f} detik")


if __name__ == "__main__":
    main()
