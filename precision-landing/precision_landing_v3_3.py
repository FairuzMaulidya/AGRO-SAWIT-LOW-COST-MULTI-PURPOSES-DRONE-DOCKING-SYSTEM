import cv2
import cv2.aruco as aruco
import numpy as np
import csv
import os
import time
import random
from collections import deque

# ============================================================
# PRECISION LANDING V3.3 - MULTI-NOISE ROBUSTNESS EVALUATION
# Based on V3.2: ArUco detection, proportional/fuzzy-style
# controller, moving-average filter, dropout and stability check.
# ============================================================

SIM_W, SIM_H = 800, 600
DASH_W, DASH_H = 1400, 900
CENTER_X, CENTER_Y = SIM_W // 2, SIM_H // 2
FPS = 30
FRAME_DELAY = max(1, int(1000 / FPS))
MARKER_ID, MARKER_SIZE, QUIET_ZONE = 0, 120, 20
LANDING_TOLERANCE = 12.0
CONTROL_DEADBAND = 2.0
LANDING_STABILITY = 30
FILTER_WINDOW = 5
NOISE_LEVELS = [0.0, 1.5, 3.0, 5.0]
RANDOM_SEED = 33
DROPOUT_INTERVALS = [(15, 22), (45, 50)]
SCENARIOS = [
    (120, 90), (-150, 100), (150, -120), (-180, -150), (80, -170),
    (170, 130), (-130, -170), (190, 60), (-70, 190), (40, -190),
    (200, -100), (-200, 80), (110, 180), (-160, -80), (60, 150),
    (-90, 130), (180, -180), (-190, -120), (140, -40), (-40, -140)
]

OUT_DIR = 'results'
GRAPH_DIR = os.path.join(OUT_DIR, 'graphs')
os.makedirs(GRAPH_DIR, exist_ok=True)
TRIAL_CSV = os.path.join(OUT_DIR, 'precision_landing_v3_3_trials.csv')
SUMMARY_CSV = os.path.join(OUT_DIR, 'precision_landing_v3_3_summary.csv')
REPORT_TXT = os.path.join(OUT_DIR, 'precision_landing_v3_3_report.txt')
DASH_PNG = os.path.join(GRAPH_DIR, 'v3_3_final_dashboard.png')

random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

# OpenCV ArUco compatibility
aruco_dict = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)
if hasattr(aruco, 'DetectorParameters'):
    aruco_params = aruco.DetectorParameters()
else:
    aruco_params = aruco.DetectorParameters_create()
if hasattr(aruco, 'ArucoDetector'):
    aruco_detector = aruco.ArucoDetector(aruco_dict, aruco_params)
else:
    aruco_detector = None

if hasattr(aruco, 'generateImageMarker'):
    MARKER = aruco.generateImageMarker(aruco_dict, MARKER_ID, MARKER_SIZE)
else:
    MARKER = aruco.drawMarker(aruco_dict, MARKER_ID, MARKER_SIZE)

BG = (25, 30, 38)
PANEL = (48, 58, 70)
WHITE = (240, 244, 248)
MUTED = (165, 177, 190)
GREEN = (70, 220, 130)
BLUE = (255, 175, 70)
ORANGE = (0, 165, 255)
YELLOW = (0, 220, 255)
GRID = (75, 87, 101)


def detect(gray):
    if aruco_detector is not None:
        return aruco_detector.detectMarkers(gray)
    return aruco.detectMarkers(gray, aruco_dict, parameters=aruco_params)


def controller(ex, ey):
    distance = float(np.hypot(ex, ey))
    if distance <= CONTROL_DEADBAND:
        return 0.0, 0.0
    if distance <= 30:
        correction = 0.25 * distance
    elif distance <= 80:
        correction = 0.30 * distance
    else:
        correction = 0.40 * distance
    correction = min(correction, 10.0)
    return (ex / distance) * correction, (ey / distance) * correction


def put_text(img, text, pos, scale=0.55, color=WHITE, thick=1):
    cv2.putText(img, str(text), pos, cv2.FONT_HERSHEY_SIMPLEX,
                scale, color, thick, cv2.LINE_AA)


def panel(img, x, y, w, h, title):
    cv2.rectangle(img, (x, y), (x+w, y+h), PANEL, -1)
    cv2.rectangle(img, (x, y), (x+w, y+h), GRID, 1)
    put_text(img, title, (x+14, y+25), 0.52, WHITE, 2)


def chart(img, rect, title, series, colors):
    x, y, w, h = rect
    panel(img, x, y, w, h, title)
    left, right, top, bottom = x+48, x+w-15, y+45, y+h-30
    for i in range(5):
        yy = top + i*(bottom-top)//4
        cv2.line(img, (left, yy), (right, yy), GRID, 1)
    vals = [v for _, arr in series for v in arr]
    if not vals:
        return
    lo, hi = min(0.0, min(vals)), max(1.0, max(vals))
    if hi-lo < 1e-9:
        hi = lo + 1
    for j, (label, arr) in enumerate(series):
        if len(arr) < 2:
            continue
        pts = []
        for i, v in enumerate(arr):
            px = left + i*(right-left)//max(1, len(arr)-1)
            py = bottom - int((v-lo)/(hi-lo)*(bottom-top))
            pts.append((px, py))
        cv2.polylines(img, [np.asarray(pts, np.int32)], False, colors[j], 2, cv2.LINE_AA)
        lx = left + j*145
        cv2.line(img, (lx, y+h-12), (lx+18, y+h-12), colors[j], 2)
        put_text(img, label, (lx+24, y+h-8), 0.34, MUTED, 1)


def make_dashboard(state):
    img = np.full((DASH_H, DASH_W, 3), BG, np.uint8)
    put_text(img, 'PRECISION LANDING V3.3', (24, 42), 1.0, WHITE, 2)
    put_text(img, 'MULTI-NOISE ROBUSTNESS TEST  |  4 NOISE LEVELS x 20 TRIALS',
             (26, 72), 0.48, MUTED, 1)
    panel(img, 20, 100, 650, 535, 'POSITION TRAJECTORY (RELATIVE TO LANDING TARGET)')
    sim = np.full((SIM_H, SIM_W, 3), (35, 35, 35), np.uint8)
    cv2.circle(sim, (CENTER_X, CENTER_Y), int(LANDING_TOLERANCE), GREEN, 2)
    cv2.circle(sim, (CENTER_X, CENTER_Y), 4, GREEN, -1)
    if len(state['trajectory']) > 1:
        pts = [(int(np.clip(CENTER_X+x, 0, SIM_W-1)),
                int(np.clip(CENTER_Y+y, 0, SIM_H-1))) for x, y in state['trajectory']]
        cv2.polylines(sim, [np.asarray(pts, np.int32)], False, BLUE, 2, cv2.LINE_AA)
    if state['trajectory']:
        x, y = state['trajectory'][-1]
        cv2.circle(sim, (int(np.clip(CENTER_X+x, 0, SIM_W-1)),
                         int(np.clip(CENTER_Y+y, 0, SIM_H-1))), 10, BLUE, -1)
    sim = cv2.resize(sim, (630, 470))
    img[142:612, 30:660] = sim

    done = len(state['results'])
    total = len(NOISE_LEVELS)*len(SCENARIOS)
    success = sum(r['status'] == 'SUCCESS' for r in state['results'])
    cards = [
        ('TOTAL TRIAL', f'{done}/{total}', BLUE),
        ('STATUS', state['status'], GREEN),
        ('NOISE LEVEL', f"{state['noise']:.1f} px", YELLOW),
        ('TRUE ERROR', f"{state['true_error']:.2f} px", YELLOW),
        ('FILTERED ERROR', f"{state['filtered_error']:.2f} px", BLUE),
        ('RECOVERY', str(state['recovery']), ORANGE)
    ]
    for i, (label, value, color) in enumerate(cards):
        x, y = 690+(i%3)*228, 100+(i//3)*117
        panel(img, x, y, 216, 105, label)
        put_text(img, value, (x+13, y+76), 0.65 if len(value)<12 else 0.48, color, 2)

    chart(img, (690, 345, 684, 210), 'POSITION ERROR X / Y',
          [('X error', state['xhist']), ('Y error', state['yhist'])], [BLUE, ORANGE])
    chart(img, (690, 570, 684, 210), 'TRUE ERROR / FILTERED ERROR',
          [('True', state['thist']), ('Filtered', state['fhist'])], [GREEN, YELLOW])
    panel(img, 20, 650, 650, 145, 'EXPERIMENT PROGRESS')
    put_text(img, f"Noise STD: {state['noise']:.1f} px    Filter window: {FILTER_WINDOW}",
             (38, 700), 0.48, MUTED)
    put_text(img, f"Landing tolerance: {LANDING_TOLERANCE:.1f} px    Stability: {LANDING_STABILITY} frames",
             (38, 735), 0.45, MUTED)
    put_text(img, f'Completed: {done}/{total}    Success: {success}    Success rate: {100*success/max(1,done):.1f}%',
             (38, 770), 0.45, WHITE)
    put_text(img, 'Press Q or ESC to stop after current frame; completed results are saved.',
             (24, 850), 0.43, MUTED)
    put_text(img, f'CSV: {TRIAL_CSV}', (24, 875), 0.40, MUTED)
    return img


def save_outputs(rows):
    if not rows:
        return
    fields = list(rows[0].keys())
    with open(TRIAL_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    summary = []
    for noise in NOISE_LEVELS:
        group = [r for r in rows if r['noise_std'] == noise]
        if not group:
            continue
        success = [r for r in group if r['status'] == 'SUCCESS']
        te = [r['true_error'] for r in group]
        fe = [r['filtered_error'] for r in group]
        times = [r['time_seconds'] for r in group]
        summary.append({
            'noise_std': noise, 'trials_completed': len(group),
            'success_count': len(success),
            'success_rate_percent': round(100*len(success)/len(group), 2),
            'mean_true_error_px': round(float(np.mean(te)), 3),
            'std_true_error_px': round(float(np.std(te, ddof=1)) if len(te)>1 else 0.0, 3),
            'max_true_error_px': round(float(np.max(te)), 3),
            'mean_filtered_error_px': round(float(np.mean(fe)), 3),
            'std_filtered_error_px': round(float(np.std(fe, ddof=1)) if len(fe)>1 else 0.0, 3),
            'max_filtered_error_px': round(float(np.max(fe)), 3),
            'mean_time_seconds': round(float(np.mean(times)), 3),
            'mean_recovery_count': round(float(np.mean([r['recovery_count'] for r in group])), 3)
        })
    with open(SUMMARY_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        writer.writeheader()
        writer.writerows(summary)
    with open(REPORT_TXT, 'w', encoding='utf-8') as f:
        f.write('LAPORAN EVALUASI PRECISION LANDING V3.3\n')
        f.write('Pengujian simulasi dengan variasi noise Gaussian.\n')
        f.write(f'Total trial selesai: {len(rows)} dari {len(NOISE_LEVELS)*len(SCENARIOS)}\n\n')
        for s in summary:
            f.write(f"Noise {s['noise_std']:.1f} px: {s['success_count']}/{s['trials_completed']} sukses; "
                    f"success rate {s['success_rate_percent']:.2f}%; "
                    f"mean true error {s['mean_true_error_px']:.3f} px; "
                    f"mean filtered error {s['mean_filtered_error_px']:.3f} px; "
                    f"mean time {s['mean_time_seconds']:.3f} s.\n")
        f.write('\nCatatan: hasil ini berlaku untuk model simulasi dan skenario yang diuji, bukan validasi penerbangan nyata.\n')
    return summary


def main():
    rows = []
    window_name = 'Precision Landing V3.3 - Robustness Dashboard'
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, 1400, 900)
    interrupted = False
    total = len(NOISE_LEVELS)*len(SCENARIOS)
    print('='*62)
    print('PRECISION LANDING V3.3 - MULTI-NOISE EVALUATION')
    print(f'Noise levels: {NOISE_LEVELS} px | Trials per level: {len(SCENARIOS)}')
    print(f'Total planned trials: {total}')
    print('='*62)

    try:
        for noise_idx, noise in enumerate(NOISE_LEVELS):
            for scenario_idx, (start_x, start_y) in enumerate(SCENARIOS):
                trial_start = time.time()
                x, y = float(start_x), float(start_y)
                history = deque(maxlen=FILTER_WINDOW)
                fx = fy = ox = oy = 0.0
                stable = recovery = 0
                marker_was_lost = False
                trajectory = [(x, y)]
                xhist, yhist, thist, fhist = [], [], [], []
                frame = 0
                status = 'TRACKING'
                while stable < LANDING_STABILITY:
                    frame += 1
                    lost = any(a <= frame <= b for a, b in DROPOUT_INTERVALS)
                    detect_img = np.zeros((SIM_H, SIM_W), np.uint8)
                    canvas = np.full((SIM_H, SIM_W, 3), (35, 35, 35), np.uint8)
                    if not lost:
                        cx, cy = int(CENTER_X+x), int(CENTER_Y+y)
                        half = MARKER_SIZE//2
                        x1, y1, x2, y2 = cx-half, cy-half, cx+half, cy+half
                        if x1-QUIET_ZONE >= 0 and y1-QUIET_ZONE >= 0 and x2+QUIET_ZONE <= SIM_W and y2+QUIET_ZONE <= SIM_H:
                            detect_img[y1-QUIET_ZONE:y2+QUIET_ZONE, x1-QUIET_ZONE:x2+QUIET_ZONE] = 255
                            detect_img[y1:y2, x1:x2] = MARKER
                            canvas[y1:y2, x1:x2] = cv2.cvtColor(MARKER, cv2.COLOR_GRAY2BGR)
                    corners, ids, _ = detect(detect_img)
                    detected = ids is not None and MARKER_ID in ids.flatten()
                    if detected:
                        if marker_was_lost:
                            recovery += 1
                            history.clear()
                        marker_was_lost = False
                        idx = int(np.where(ids.flatten() == MARKER_ID)[0][0])
                        pts = corners[idx][0]
                        mx = float(np.mean(pts[:, 0])-CENTER_X)
                        my = float(np.mean(pts[:, 1])-CENTER_Y)
                        ox = mx + random.gauss(0, noise)
                        oy = my + random.gauss(0, noise)
                        history.append((ox, oy))
                        fx = float(np.mean([v[0] for v in history]))
                        fy = float(np.mean([v[1] for v in history]))
                        ux, uy = controller(fx, fy)
                        x -= ux
                        y -= uy
                        true_err = float(np.hypot(x, y))
                        filt_err = float(np.hypot(fx, fy))
                        if true_err <= LANDING_TOLERANCE and filt_err <= LANDING_TOLERANCE:
                            stable += 1
                        else:
                            stable = 0
                        status = 'LANDING VERIFY' if stable else 'TRACKING'
                    else:
                        if not marker_was_lost:
                            stable = 0
                        marker_was_lost = True
                        stable = 0
                        status = 'MARKER LOST - HOLD'
                        true_err = float(np.hypot(x, y))
                        filt_err = float(np.hypot(fx, fy))
                    trajectory.append((x, y))
                    xhist.append(x); yhist.append(y)
                    thist.append(float(np.hypot(x, y)))
                    fhist.append(float(np.hypot(fx, fy)))
                    if frame > 600:
                        status = 'TIMEOUT'
                        break
                    state = {
                        'results': rows, 'trajectory': trajectory,
                        'xhist': xhist, 'yhist': yhist, 'thist': thist, 'fhist': fhist,
                        'noise': noise, 'true_error': float(np.hypot(x, y)),
                        'filtered_error': float(np.hypot(fx, fy)), 'recovery': recovery,
                        'status': status
                    }
                    dash = make_dashboard(state)
                    cv2.imshow(window_name, dash)
                    key = cv2.waitKey(FRAME_DELAY) & 0xFF
                    if key == ord('q') or key == 27:
                        interrupted = True
                        break
                elapsed = frame / FPS
                final_true = float(np.hypot(x, y))
                final_filtered = float(np.hypot(fx, fy))
                final_status = 'SUCCESS' if stable >= LANDING_STABILITY else 'FAILED'
                row = {
                    'noise_std': noise, 'trial': scenario_idx+1,
                    'initial_x': start_x, 'initial_y': start_y,
                    'true_error': round(final_true, 3),
                    'filtered_error': round(final_filtered, 3),
                    'time_seconds': round(elapsed, 3), 'frames': frame,
                    'recovery_count': recovery, 'stable_frames': stable,
                    'status': final_status
                }
                rows.append(row)
                print(f"Noise {noise:.1f} | Trial {scenario_idx+1:02d}/{len(SCENARIOS)} | {final_status} | "
                      f"True {final_true:.2f}px | Filtered {final_filtered:.2f}px | {elapsed:.2f}s")
                save_outputs(rows)
                if interrupted:
                    break
            if interrupted:
                break

        summary = save_outputs(rows)
        # Final dashboard snapshot
        final_state = {
            'results': rows, 'trajectory': trajectory if rows else [],
            'xhist': xhist if rows else [], 'yhist': yhist if rows else [],
            'thist': thist if rows else [], 'fhist': fhist if rows else [],
            'noise': noise if rows else 0.0,
            'true_error': float(np.hypot(x, y)) if rows else 0.0,
            'filtered_error': float(np.hypot(fx, fy)) if rows else 0.0,
            'recovery': recovery if rows else 0,
            'status': 'COMPLETED' if not interrupted and len(rows)==total else 'INTERRUPTED'
        }
        final_img = make_dashboard(final_state)
        cv2.imwrite(DASH_PNG, final_img)
        print('\n=== RINGKASAN V3.3 ===')
        print(f'Trial selesai: {len(rows)}/{total}')
        if summary:
            for s in summary:
                print(f"Noise {s['noise_std']:.1f}px: success {s['success_count']}/{s['trials_completed']} "
                      f"({s['success_rate_percent']:.1f}%), mean true error {s['mean_true_error_px']:.2f}px, "
                      f"mean filtered error {s['mean_filtered_error_px']:.2f}px")
        print(f'Detail CSV: {TRIAL_CSV}')
        print(f'Ringkasan CSV: {SUMMARY_CSV}')
        print(f'Laporan: {REPORT_TXT}')
        print(f'Dashboard: {DASH_PNG}')
        while not interrupted:
            cv2.imshow(window_name, final_img)
            key = cv2.waitKey(100) & 0xFF
            if key == ord('q') or key == 27:
                break
    finally:
        cv2.destroyAllWindows()


if __name__ == '__main__':
    main()
