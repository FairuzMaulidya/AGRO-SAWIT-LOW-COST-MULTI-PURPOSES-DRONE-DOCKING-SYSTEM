"""
precision_landing_stress.py
Stress test simulasi 2D Precision Landing + grafik (PNG).

Empat eksperimen (satu faktor diubah, faktor lain tetap):
  noise   : std noise pengukuran
  bias    : bias pengukuran sistematis (misal distorsi lensa / salah kalibrasi)
  wind    : drift konstan posisi drone (px per frame, arah acak per run)
  dropout : lama marker hilang, dengan wind 2.0 px/frame

Tiga konfigurasi (semua memakai controller V3.1 yang sama):
  nofilter_obs : tanpa filter, validasi dari error pengukuran       (realistis)
  filter_obs   : moving average, validasi dari filtered error       (realistis)
  v31_oracle   : V3.1 saat ini, validasi memakai true error SIMULASI (oracle)

CATATAN METODOLOGI PENTING:
  true_error = ground truth simulasi. Pada drone sungguhan TIDAK tersedia.
  Karena itu konfigurasi "v31_oracle" tidak bisa direalisasikan di hardware,
  dan false authorization-nya 0 secara konstruksi. Dua konfigurasi
  "realistis" hanya memakai data yang tersedia pada drone nyata; true error
  dipakai HANYA untuk mengevaluasi, bukan untuk memutuskan mendarat.

Backend pengukuran:
  analytic (default): cepat. Dikalibrasi terhadap deteksi ArUco OpenCV
      (offset sudut -0.5 px). Marker dianggap hilang bila sisa margin ke
      tepi gambar <= 10 px (deteksi OpenCV tidak andal di sana).
  vision: render + deteksi ArUco sungguhan (lambat, lebih setia).
"""

import argparse
import csv
import math
import os
import random
import time
from collections import deque

import numpy as np

import matplotlib
matplotlib.use("Agg")  # tanpa jendela, hanya simpan file
import matplotlib.pyplot as plt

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
EDGE_MARGIN = 10          # dipakai backend analytic (lihat catatan di atas)
CORNER_OFFSET = -0.5      # hasil kalibrasi terhadap deteksi OpenCV

LANDING_TOLERANCE = 12.0
CONTROL_DEADBAND = 2.0
LANDING_STABILITY = 30
FILTER_WINDOW = 5

SIMULATION_FPS = 30
MAX_FRAMES = 600          # batas waktu per trial (20 detik)

SCENARIOS = [
    (120, 90),
    (-150, 100),
    (150, -120),
    (-180, -150),
    (80, -170),
]

BASE = {
    "noise_std": 1.5,
    "bias_px": 0.0,
    "wind": 0.0,
    "dropouts": [(15, 22), (45, 50)],
}

EXPERIMENTS = {
    "noise": {
        "title": "Noise pengukuran",
        "xlabel": "Std noise (px)",
        "levels": [1.5, 3, 5, 6.5, 8, 12, 16],
    },
    "bias": {
        "title": "Bias pengukuran sistematis",
        "xlabel": "Besar bias (px)",
        "levels": [0, 4, 8, 10, 12, 14],
    },
    "wind": {
        "title": "Drift (angin)",
        "xlabel": "Drift (px/frame)",
        "levels": [0, 1, 2, 2.5, 3, 4],
    },
    "dropout": {
        "title": "Lama marker hilang (+ drift 2 px/frame)",
        "xlabel": "Lama dropout (frame)",
        "levels": [0, 30, 60, 90, 120, 150],
    },
}

CONFIGS = {
    "nofilter_obs": {
        "label": "Tanpa filter, validasi pengukuran (realistis)",
        "filter": False,
        "validate": "observed",
        "color": "tab:red",
        "marker": "s",
    },
    "filter_obs": {
        "label": "Moving average, validasi filtered (realistis)",
        "filter": True,
        "validate": "filtered",
        "color": "tab:blue",
        "marker": "o",
    },
    "v31_oracle": {
        "label": "V3.1 + true error (oracle, tidak realistis)",
        "filter": True,
        "validate": "true_and_filtered",
        "color": "tab:green",
        "marker": "^",
    },
}


def params_for(experiment, level):
    p = dict(BASE)
    if experiment == "noise":
        p["noise_std"] = float(level)
    elif experiment == "bias":
        p["bias_px"] = float(level)
    elif experiment == "wind":
        p["wind"] = float(level)
    elif experiment == "dropout":
        p["wind"] = 2.0
        p["dropouts"] = [(15, 15 + int(level) - 1)] if level > 0 else []
    return p


# ==================================================
# PENGUKURAN MARKER
# ==================================================

_vision = {}


def _setup_vision():
    import cv2
    import cv2.aruco as aruco

    dictionary = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)
    if hasattr(aruco, "DetectorParameters"):
        parameters = aruco.DetectorParameters()
    else:
        parameters = aruco.DetectorParameters_create()
    detector = (
        aruco.ArucoDetector(dictionary, parameters)
        if hasattr(aruco, "ArucoDetector") else None
    )
    if hasattr(aruco, "generateImageMarker"):
        marker = aruco.generateImageMarker(dictionary, MARKER_ID, MARKER_SIZE)
    else:
        marker = aruco.drawMarker(dictionary, MARKER_ID, MARKER_SIZE)

    _vision.update(
        aruco=aruco, dictionary=dictionary, parameters=parameters,
        detector=detector, marker=marker,
    )


def measure_vision(true_x, true_y):
    cx = int(CENTER_X + true_x)
    cy = int(CENTER_Y + true_y)
    half = MARKER_SIZE // 2
    q = QUIET_ZONE
    x1, y1 = cx - half, cy - half
    x2, y2 = x1 + MARKER_SIZE, y1 + MARKER_SIZE

    if not (x1 - q >= 0 and y1 - q >= 0
            and x2 + q <= WIDTH and y2 + q <= HEIGHT):
        return None

    gray = np.full((HEIGHT, WIDTH), 35, dtype=np.uint8)
    gray[y1 - q:y2 + q, x1 - q:x2 + q] = 255
    gray[y1:y2, x1:x2] = _vision["marker"]

    if _vision["detector"] is not None:
        corners, ids, _ = _vision["detector"].detectMarkers(gray)
    else:
        corners, ids, _ = _vision["aruco"].detectMarkers(
            gray, _vision["dictionary"], parameters=_vision["parameters"]
        )

    if ids is None or MARKER_ID not in ids.flatten():
        return None

    idx = int(np.where(ids.flatten() == MARKER_ID)[0][0])
    pts = corners[idx][0]
    return (
        float(np.mean(pts[:, 0]) - CENTER_X),
        float(np.mean(pts[:, 1]) - CENTER_Y),
    )


def measure_analytic(true_x, true_y):
    cx = int(CENTER_X + true_x)
    cy = int(CENTER_Y + true_y)
    half = MARKER_SIZE // 2
    margin = EDGE_MARGIN + QUIET_ZONE

    x1, y1 = cx - half, cy - half
    x2, y2 = x1 + MARKER_SIZE, y1 + MARKER_SIZE

    if not (x1 - margin >= 0 and y1 - margin >= 0
            and x2 + margin <= WIDTH and y2 + margin <= HEIGHT):
        return None

    return (
        float(cx - CENTER_X + CORNER_OFFSET),
        float(cy - CENTER_Y + CORNER_OFFSET),
    )


# ==================================================
# CONTROLLER V3.1
# ==================================================

def controller(error_x, error_y):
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


# ==================================================
# SATU TRIAL
# ==================================================

def run_trial(cfg, params, init_x, init_y, seed, measure):
    rng = random.Random(seed)
    rng_wind = random.Random(seed ^ 0x5F5F5F)

    angle = rng_wind.uniform(0, 2 * math.pi)
    wind_x = params["wind"] * math.cos(angle)
    wind_y = params["wind"] * math.sin(angle)

    bias_x = bias_y = params["bias_px"] / math.sqrt(2)
    noise_std = params["noise_std"]

    true_x, true_y = float(init_x), float(init_y)
    history = deque(maxlen=FILTER_WINDOW)

    stable = 0
    was_lost = False
    authorized = False
    frame = 0

    for frame in range(1, MAX_FRAMES + 1):

        true_x += wind_x
        true_y += wind_y

        lost = any(s <= frame <= e for s, e in params["dropouts"])
        measurement = None if lost else measure(true_x, true_y)

        if measurement is not None:

            if was_lost:
                history.clear()
            was_lost = False

            observed_x = (
                measurement[0] + bias_x + rng.gauss(0, noise_std)
            )
            observed_y = (
                measurement[1] + bias_y + rng.gauss(0, noise_std)
            )

            if cfg["filter"]:
                history.append((observed_x, observed_y))
                n = len(history)
                filtered_x = sum(h[0] for h in history) / n
                filtered_y = sum(h[1] for h in history) / n
            else:
                filtered_x, filtered_y = observed_x, observed_y

            control_x, control_y = controller(filtered_x, filtered_y)
            true_x -= control_x
            true_y -= control_y

            validate = cfg["validate"]
            if validate == "observed":
                ok = math.hypot(observed_x, observed_y) <= LANDING_TOLERANCE
            elif validate == "filtered":
                ok = math.hypot(filtered_x, filtered_y) <= LANDING_TOLERANCE
            else:
                ok = (
                    math.hypot(true_x, true_y) <= LANDING_TOLERANCE
                    and math.hypot(filtered_x, filtered_y)
                    <= LANDING_TOLERANCE
                )

            stable = stable + 1 if ok else 0

        else:
            was_lost = True
            stable = 0

        if stable >= LANDING_STABILITY:
            authorized = True
            break

    final_true = math.hypot(true_x, true_y)

    return {
        "authorized": authorized,
        "success": authorized and final_true <= LANDING_TOLERANCE,
        "false_auth": authorized and final_true > LANDING_TOLERANCE,
        "time_s": frame / SIMULATION_FPS,
        "final_true_error": final_true,
    }


# ==================================================
# STATISTIK
# ==================================================

def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z ** 2 / n
    c = (p + z ** 2 / (2 * n)) / d
    m = z * math.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / d
    return max(0.0, c - m), min(1.0, c + m)


def summarize(rows):
    n = len(rows)
    ok = sum(r["success"] for r in rows)
    fa = sum(r["false_auth"] for r in rows)
    au = sum(r["authorized"] for r in rows)
    to = n - au

    errs = [r["final_true_error"] for r in rows if r["authorized"]]
    times = [r["time_s"] for r in rows if r["authorized"]]

    def ms(v):
        if not v:
            return float("nan"), float("nan")
        return (float(np.mean(v)),
                float(np.std(v, ddof=1)) if len(v) > 1 else 0.0)

    err_m, err_s = ms(errs)
    t_m, t_s = ms(times)
    s_lo, s_hi = wilson(ok, n)
    f_lo, f_hi = wilson(fa, n)
    t_lo, t_hi = wilson(to, n)

    return {
        "n": n,
        "success_rate": ok / n, "success_lo": s_lo, "success_hi": s_hi,
        "false_auth_rate": fa / n, "false_auth_lo": f_lo, "false_auth_hi": f_hi,
        "timeout_rate": to / n, "timeout_lo": t_lo, "timeout_hi": t_hi,
        "final_err_mean": err_m, "final_err_std": err_s,
        "time_mean_s": t_m, "time_std_s": t_s,
    }


# ==================================================
# GRAFIK
# ==================================================

def _series(summary, exp, cfg_name, key):
    levels = EXPERIMENTS[exp]["levels"]
    return [summary[(exp, lv, cfg_name)][key] for lv in levels]


def _errorbar_panel(ax, summary, exp, rate, ylabel, title):
    levels = EXPERIMENTS[exp]["levels"]
    xs = np.arange(len(levels))
    names = list(CONFIGS)
    width = 0.12

    for i, name in enumerate(names):
        cfg = CONFIGS[name]
        y = np.array(_series(summary, exp, name, rate + "_rate")) * 100
        lo = np.array(_series(summary, exp, name, rate + "_lo")) * 100
        hi = np.array(_series(summary, exp, name, rate + "_hi")) * 100
        off = (i - (len(names) - 1) / 2) * width
        ax.errorbar(
            xs + off, y,
            yerr=[np.clip(y - lo, 0, None), np.clip(hi - y, 0, None)],
            color=cfg["color"], marker=cfg["marker"], capsize=3,
            linewidth=1.5, markersize=6, label=cfg["label"],
        )

    ax.set_xticks(xs)
    ax.set_xticklabels([str(lv) for lv in levels])
    ax.set_xlabel(EXPERIMENTS[exp]["xlabel"])
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=10)
    ax.set_ylim(-5, 105)
    ax.grid(alpha=0.3)


def plot_experiment(summary, exp, outdir):
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))

    _errorbar_panel(axes[0, 0], summary, exp, "success",
                    "Success rate (%)", "Success rate (± CI 95%)")
    _errorbar_panel(axes[0, 1], summary, exp, "false_auth",
                    "False authorization (%)",
                    "False authorization: izin mendarat saat true error > 12 px")
    _errorbar_panel(axes[1, 0], summary, exp, "timeout",
                    "Timeout (%)", "Timeout (tidak pernah mendapat izin)")

    ax = axes[1, 1]
    levels = EXPERIMENTS[exp]["levels"]
    xs = np.arange(len(levels))
    names = list(CONFIGS)
    width = 0.12
    for i, name in enumerate(names):
        cfg = CONFIGS[name]
        y = np.array(_series(summary, exp, name, "final_err_mean"))
        s = np.array(_series(summary, exp, name, "final_err_std"))
        off = (i - (len(names) - 1) / 2) * width
        ax.errorbar(xs + off, y, yerr=s, color=cfg["color"],
                    marker=cfg["marker"], capsize=3, linewidth=1.5,
                    markersize=6, label=cfg["label"])
    ax.axhline(LANDING_TOLERANCE, color="black", linestyle="--",
               linewidth=1, label="Toleransi 12 px")
    ax.set_xticks(xs)
    ax.set_xticklabels([str(lv) for lv in levels])
    ax.set_xlabel(EXPERIMENTS[exp]["xlabel"])
    ax.set_ylabel("True error saat izin (px)")
    ax.set_title("Error akhir sebenarnya (run yang mendapat izin, mean ± std)",
                 fontsize=10)
    ax.grid(alpha=0.3)

    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=2, fontsize=9,
               frameon=False)
    fig.suptitle(f"Stress test: {EXPERIMENTS[exp]['title']}", fontsize=13)
    fig.tight_layout(rect=[0, 0.08, 1, 0.96])

    path = os.path.join(outdir, f"stress_{exp}.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_overview(summary, experiments, outdir):
    fig, axes = plt.subplots(
        2, len(experiments), figsize=(4.2 * len(experiments), 7),
        squeeze=False,
    )

    for col, exp in enumerate(experiments):
        _errorbar_panel(axes[0, col], summary, exp, "success",
                        "Success rate (%)", EXPERIMENTS[exp]["title"])
        _errorbar_panel(axes[1, col], summary, exp, "false_auth",
                        "False authorization (%)", "")

    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=9,
               frameon=False)
    fig.suptitle("Ringkasan stress test: success rate (atas) dan "
                 "false authorization (bawah)", fontsize=13)
    fig.tight_layout(rect=[0, 0.07, 1, 0.95])

    path = os.path.join(outdir, "stress_overview.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


# ==================================================
# MAIN
# ==================================================

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=30,
                        help="run per skenario per level per konfigurasi")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--experiments", nargs="+",
                        default=list(EXPERIMENTS), choices=list(EXPERIMENTS))
    parser.add_argument("--backend", choices=["analytic", "vision"],
                        default="analytic")
    parser.add_argument("--outdir", default="stress_results")
    args = parser.parse_args()

    os.makedirs(args.outdir, exist_ok=True)

    if args.backend == "vision":
        _setup_vision()
        measure = measure_vision
    else:
        measure = measure_analytic

    n_per = args.runs * len(SCENARIOS)
    print(f"Backend: {args.backend} | {args.runs} run/skenario "
          f"= {n_per} run per level per konfigurasi | seed {args.seed}")

    summary = {}
    csv_rows = []
    start = time.time()

    for exp in args.experiments:
        print(f"\n=== Eksperimen: {EXPERIMENTS[exp]['title']} ===")
        print(f"{'level':>7} | " + " | ".join(
            f"{name:^26}" for name in CONFIGS))
        print(f"{'':>7} | " + " | ".join(
            f"{'sukses/falseAuth/timeout':^26}" for _ in CONFIGS))

        for level in EXPERIMENTS[exp]["levels"]:
            params = params_for(exp, level)
            cells = []

            for name, cfg in CONFIGS.items():
                rows = []
                for s_idx, (ix, iy) in enumerate(SCENARIOS):
                    for run in range(args.runs):
                        seed = args.seed * 1_000_000 + s_idx * 1_000 + run
                        rows.append(
                            run_trial(cfg, params, ix, iy, seed, measure)
                        )

                stats = summarize(rows)
                summary[(exp, level, name)] = stats
                csv_rows.append({
                    "experiment": exp, "level": level, "config": name,
                    **stats,
                })
                cells.append(
                    f"{stats['success_rate'] * 100:5.1f}% /"
                    f"{stats['false_auth_rate'] * 100:5.1f}% /"
                    f"{stats['timeout_rate'] * 100:5.1f}%"
                )

            print(f"{level:>7} | " + " | ".join(f"{c:^26}" for c in cells))

    csv_path = os.path.join(args.outdir, "stress_summary.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_rows[0].keys())
        writer.writeheader()
        writer.writerows(csv_rows)

    paths = [plot_experiment(summary, exp, args.outdir)
             for exp in args.experiments]
    paths.append(plot_overview(summary, args.experiments, args.outdir))

    print("\nFile hasil:")
    print(" ", csv_path)
    for p in paths:
        print(" ", p)
    print("\nCatatan: v31_oracle memakai true error (ground truth simulasi) "
          "untuk memutuskan mendarat, sehingga false authorization-nya 0 "
          "secara konstruksi dan tidak bisa direalisasikan di drone nyata.")
    print(f"Durasi total: {time.time() - start:.1f} detik")


if __name__ == "__main__":
    main()
