
#!/usr/bin/env python3
# PRECISION LANDING V4.1.2
# PyBullet quadcopter + virtual downward camera + OpenCV ArUco acquisition

import os
import time
import math
import csv
import cv2
import numpy as np
import pybullet as p
import pybullet_data

# ----------------------------- CONFIGURATION -----------------------------

VERSION = "V4.1.2"
DT = 1.0 / 240.0
MAX_TIME = 42.0
GUI = True

IMAGE_W, IMAGE_H = 480, 360
CAMERA_FOV = 90.0
CAMERA_NEAR, CAMERA_FAR = 0.05, 8.0
MARKER_ID = 0
MARKER_SIZE = 0.30
DICT_NAME = "DICT_4X4_50"

PAD_X, PAD_Y = 0.0, 0.0
PAD_TOP_Z = 0.16
TARGET_Z = 1.50
LANDING_Z = 0.27

XY_TOL = 0.12
Z_TOL = 0.10
STABLE_REQUIRED = 100

STARTS = [
    (-2.0, -1.2, 0.25),
    (1.8, -1.4, 0.25),
    (-1.7, 1.3, 0.25),
]

SEARCH_WAYPOINTS = [
    (0.0, 0.0),
    (-0.45, 0.0),
    (0.45, 0.0),
    (0.0, -0.45),
    (0.0, 0.45),
    (-0.35, -0.35),
    (0.35, -0.35),
    (-0.35, 0.35),
    (0.35, 0.35),
]

# Quadcopter physical model
MASS = 1.20
GRAVITY = 9.81
ARM = 0.19
MAX_MOTOR_THRUST = 9.0
MIN_MOTOR_THRUST = 0.0
YAW_COEFF = 0.018
INERTIA = (0.018, 0.018, 0.032)

# PD controller
KP_XY, KD_XY = 2.0, 1.8
KP_Z, KD_Z = 8.0, 3.2
KP_ATT, KD_ATT = 0.11, 0.035
KP_YAW, KD_YAW = 0.05, 0.018

MAX_TILT = math.radians(22.0)
MAX_XY_ACCEL = 3.0

OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))

TRIAL_CSV = os.path.join(
    OUTPUT_DIR, "precision_landing_v4_1_2_trials.csv"
)

SUMMARY_CSV = os.path.join(
    OUTPUT_DIR, "precision_landing_v4_1_2_summary.csv"
)

DEBUG_IMAGE = os.path.join(
    OUTPUT_DIR, "precision_landing_v4_1_2_camera_debug.png"
)


# ----------------------------- ARUCO HELPERS -----------------------------

def get_aruco_dictionary():
    aruco = cv2.aruco
    name = getattr(aruco, DICT_NAME)
    return aruco.getPredefinedDictionary(name)


def make_aruco_detector(dictionary):
    aruco = cv2.aruco

    if hasattr(aruco, "DetectorParameters"):
        params = aruco.DetectorParameters()
    else:
        params = aruco.DetectorParameters_create()

    if hasattr(aruco, "ArucoDetector"):
        detector = aruco.ArucoDetector(dictionary, params)
        return lambda image: detector.detectMarkers(image)

    return lambda image: aruco.detectMarkers(
        image, dictionary, parameters=params
    )


def make_marker_bitmap(dictionary, marker_id, pixels=300):
    aruco = cv2.aruco

    if hasattr(aruco, "generateImageMarker"):
        return aruco.generateImageMarker(
            dictionary, marker_id, pixels
        )

    marker = np.zeros((pixels, pixels), dtype=np.uint8)

    aruco.drawMarker(
        dictionary, marker_id, pixels, marker, 1
    )

    return marker


def make_aruco_bitmap(dictionary, marker_id, cells=6):
    marker = make_marker_bitmap(
        dictionary, marker_id, pixels=600
    )

    h, w = marker.shape[:2]

    result = np.zeros(
        (cells, cells), dtype=np.uint8
    )

    for r in range(cells):
        for c in range(cells):
            yy = int((r + 0.5) * h / cells)
            xx = int((c + 0.5) * w / cells)

            result[r, c] = marker[yy, xx]

    return result


# ----------------------------- WORLD BUILD -----------------------------

def create_box(position, half_extents, mass=0.0,
               rgba=(0.5, 0.5, 0.5, 1.0)):

    collision = p.createCollisionShape(
        p.GEOM_BOX,
        halfExtents=half_extents
    )

    visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=half_extents,
        rgbaColor=rgba
    )

    return p.createMultiBody(
        baseMass=mass,
        baseCollisionShapeIndex=collision,
        baseVisualShapeIndex=visual,
        basePosition=position
    )


def create_marker_as_tiles(dictionary):

    bitmap = make_aruco_bitmap(
        dictionary, MARKER_ID, cells=6
    )

    cell = MARKER_SIZE / 6.0
    backing_thickness = 0.003

    create_box(
        (PAD_X, PAD_Y,
         PAD_TOP_Z + backing_thickness / 2),

        (
            MARKER_SIZE / 2,
            MARKER_SIZE / 2,
            backing_thickness / 2
        ),

        0.0,
        (1, 1, 1, 1)
    )

    for row in range(6):
        for col in range(6):

            if bitmap[row, col] < 128:

                x = PAD_X + (col - 2.5) * cell
                y = PAD_Y + (2.5 - row) * cell

                create_box(
                    (
                        x,
                        y,
                        PAD_TOP_Z + backing_thickness + 0.0015
                    ),

                    (
                        cell * 0.499,
                        cell * 0.499,
                        0.0015
                    ),

                    0.0,
                    (0.015, 0.015, 0.015, 1)
                )


def build_world(dictionary):

    p.resetSimulation()

    p.setAdditionalSearchPath(
        pybullet_data.getDataPath()
    )

    p.setGravity(0, 0, -GRAVITY)
    p.setTimeStep(DT)

    p.setPhysicsEngineParameter(
        numSolverIterations=80
    )

    p.loadURDF("plane.urdf")

    # Docking platform
    create_box(
        (PAD_X, PAD_Y, 0.08),
        (0.75, 0.75, 0.08),
        0.0,
        (0.16, 0.18, 0.20, 1)
    )

    create_marker_as_tiles(dictionary)

    # Platform border
    create_box(
        (PAD_X, PAD_Y - 0.78, 0.085),
        (0.78, 0.025, 0.008),
        0.0,
        (0.1, 0.65, 0.2, 1)
    )

    create_box(
        (PAD_X, PAD_Y + 0.78, 0.085),
        (0.78, 0.025, 0.008),
        0.0,
        (0.1, 0.65, 0.2, 1)
    )

    create_box(
        (PAD_X - 0.78, PAD_Y, 0.085),
        (0.025, 0.78, 0.008),
        0.0,
        (0.1, 0.65, 0.2, 1)
    )

    create_box(
        (PAD_X + 0.78, PAD_Y, 0.085),
        (0.025, 0.78, 0.008),
        0.0,
        (0.1, 0.65, 0.2, 1)
    )


# ----------------------------- DRONE MODEL -----------------------------

def create_drone(start):

    body_collision = p.createCollisionShape(
        p.GEOM_BOX,
        halfExtents=(0.17, 0.17, 0.055)
    )

    body_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=(0.17, 0.17, 0.055),
        rgbaColor=(0.08, 0.22, 0.85, 1)
    )

    drone = p.createMultiBody(
        baseMass=MASS,
        baseCollisionShapeIndex=body_collision,
        baseVisualShapeIndex=body_visual,
        basePosition=start
    )

    p.changeDynamics(
        drone,
        -1,
        lateralFriction=0.7,
        linearDamping=0.04,
        angularDamping=0.08,
        localInertiaDiagonal=INERTIA
    )

    motor_positions = [
        (ARM, ARM, 0),
        (-ARM, ARM, 0),
        (-ARM, -ARM, 0),
        (ARM, -ARM, 0)
    ]

    for x, y, z in motor_positions:

        visual = p.createVisualShape(
            p.GEOM_CYLINDER,
            radius=0.055,
            length=0.018,
            rgbaColor=(0.9, 0.25, 0.08, 1)
        )

        p.createMultiBody(
            baseMass=0,
            baseCollisionShapeIndex=-1,
            baseVisualShapeIndex=visual,
            basePosition=(
                start[0] + x,
                start[1] + y,
                start[2] + 0.02
            )
        )

    return drone, motor_positions


# ----------------------------- CAMERA / VISION -----------------------------

def camera_image(drone):

    pos, orn = p.getBasePositionAndOrientation(drone)

    rot = np.array(
        p.getMatrixFromQuaternion(orn)
    ).reshape(3, 3)

    body_x = rot[:, 0]
    body_y = rot[:, 1]
    body_z = rot[:, 2]

    eye = np.array(pos) - body_z * 0.055
    target = eye - body_z * 5.0
    up = body_y

    view = p.computeViewMatrix(
        eye.tolist(),
        target.tolist(),
        up.tolist()
    )

    projection = p.computeProjectionMatrixFOV(
        fov=CAMERA_FOV,
        aspect=IMAGE_W / IMAGE_H,
        nearVal=CAMERA_NEAR,
        farVal=CAMERA_FAR
    )

    _, _, rgba, _, _ = p.getCameraImage(
        IMAGE_W,
        IMAGE_H,
        viewMatrix=view,
        projectionMatrix=projection,
        renderer=p.ER_TINY_RENDERER
    )

    rgba = np.asarray(
        rgba, dtype=np.uint8
    ).reshape(IMAGE_H, IMAGE_W, 4)

    return cv2.cvtColor(
        rgba[:, :, :3],
        cv2.COLOR_RGB2BGR
    )


def detect_marker(frame, detector):

    gray = cv2.cvtColor(
        frame, cv2.COLOR_BGR2GRAY
    )

    corners, ids, rejected = detector(gray)

    if ids is None:
        return None, frame

    ids_flat = ids.flatten()

    for index, found_id in enumerate(ids_flat):

        if int(found_id) == MARKER_ID:

            pts = corners[index][0]
            center = pts.mean(axis=0)

            annotated = frame.copy()

            cv2.aruco.drawDetectedMarkers(
                annotated,
                [corners[index]],
                np.array([[MARKER_ID]], dtype=np.int32)
            )

            cv2.circle(
                annotated,
                tuple(center.astype(int)),
                5,
                (0, 0, 255),
                -1
            )

            return center, annotated

    return None, frame


def pixel_error_to_body_xy(center):

    if center is None:
        return None

    pos, _ = p.getBasePositionAndOrientation(
        drone_id_for_vision
    )

    height = max(
        0.25,
        pos[2] - (PAD_TOP_Z + 0.006)
    )

    span_x = (
        2.0 * height *
        math.tan(math.radians(CAMERA_FOV / 2))
    )

    span_y = span_x * IMAGE_H / IMAGE_W

    dx_camera = (
        (center[0] - IMAGE_W / 2) /
        IMAGE_W * span_x
    )

    dy_camera = (
        (center[1] - IMAGE_H / 2) /
        IMAGE_H * span_y
    )

    _, orn = p.getBasePositionAndOrientation(
        drone_id_for_vision
    )

    yaw = p.getEulerFromQuaternion(orn)[2]

    body_dx = dx_camera
    body_dy = -dy_camera

    world_dx = (
        math.cos(yaw) * body_dx -
        math.sin(yaw) * body_dy
    )

    world_dy = (
        math.sin(yaw) * body_dx +
        math.cos(yaw) * body_dy
    )

    return world_dx, world_dy


# ----------------------------- CONTROL -----------------------------

def wrap_angle(angle):

    return (
        (angle + math.pi) % (2 * math.pi)
    ) - math.pi


def motor_controller(
    drone,
    motor_positions,
    target_xy,
    target_z,
    yaw_target=0.0
):

    pos, orn = p.getBasePositionAndOrientation(drone)

    lin_vel, ang_vel = p.getBaseVelocity(drone)

    roll, pitch, yaw = p.getEulerFromQuaternion(orn)

    ex = target_xy[0] - pos[0]
    ey = target_xy[1] - pos[1]
    ez = target_z - pos[2]

    ax = np.clip(
        KP_XY * ex - KD_XY * lin_vel[0],
        -MAX_XY_ACCEL,
        MAX_XY_ACCEL
    )

    ay = np.clip(
        KP_XY * ey - KD_XY * lin_vel[1],
        -MAX_XY_ACCEL,
        MAX_XY_ACCEL
    )

    desired_roll = np.clip(
        ay / GRAVITY,
        -MAX_TILT,
        MAX_TILT
    )

    desired_pitch = np.clip(
        -ax / GRAVITY,
        -MAX_TILT,
        MAX_TILT
    )

    total = MASS * (
        GRAVITY +
        KP_Z * ez -
        KD_Z * lin_vel[2]
    )

    total = float(
        np.clip(
            total,
            0.0,
            4 * MAX_MOTOR_THRUST
        )
    )

    tau_roll = (
        KP_ATT * (desired_roll - roll) -
        KD_ATT * ang_vel[0]
    )

    tau_pitch = (
        KP_ATT * (desired_pitch - pitch) -
        KD_ATT * ang_vel[1]
    )

    tau_yaw = (
        KP_YAW * wrap_angle(yaw_target - yaw) -
        KD_YAW * ang_vel[2]
    )

    allocation = np.array([
        [1, 1, 1, 1],
        [ARM, -ARM, -ARM, ARM],
        [-ARM, -ARM, ARM, ARM],
        [
            YAW_COEFF,
            -YAW_COEFF,
            YAW_COEFF,
            -YAW_COEFF
        ],
    ], dtype=float)

    desired = np.array([
        total,
        tau_roll,
        tau_pitch,
        tau_yaw
    ], dtype=float)

    thrusts = np.linalg.pinv(
        allocation
    ) @ desired

    thrusts = np.clip(
        thrusts,
        MIN_MOTOR_THRUST,
        MAX_MOTOR_THRUST
    )

    for i, (x, y, z) in enumerate(motor_positions):

        p.applyExternalForce(
            drone,
            -1,
            (0, 0, float(thrusts[i])),
            (x, y, z),
            p.LINK_FRAME
        )

        p.applyExternalTorque(
            drone,
            -1,
            (
                0,
                0,
                float(
                    (1 if i in (0, 2) else -1) *
                    YAW_COEFF * thrusts[i]
                )
            ),
            p.LINK_FRAME
        )


# ----------------------------- TRIAL -----------------------------

drone_id_for_vision = None


def run_trial(index, start, dictionary, detector, gui):

    global drone_id_for_vision

    build_world(dictionary)

    drone, motor_positions = create_drone(start)

    drone_id_for_vision = drone

    if gui:

        p.resetDebugVisualizerCamera(
            cameraDistance=5.2,
            cameraYaw=45,
            cameraPitch=-35,
            cameraTargetPosition=[0, 0, 0.6]
        )

    print("\n" + "=" * 68)
    print(
        f"TRIAL {index}: "
        f"start=({start[0]:.2f}, {start[1]:.2f})"
    )
    print("=" * 68)

    t = 0.0
    phase = "TAKEOFF"

    search_index = 0
    search_target = SEARCH_WAYPOINTS[search_index]

    last_detection_time = -1.0

    detection_frames = 0
    total_frames = 0

    stable_frames = 0

    landing_success = False

    max_xy_error = 0.0
    final_xy_error = float("inf")

    camera_debug_saved = False

    target_xy = [
        float(start[0]),
        float(start[1])
    ]

    last_seen_target = None

    log_rows = []

    while t < MAX_TIME:

        pos, orn = p.getBasePositionAndOrientation(drone)

        lin_vel, _ = p.getBaseVelocity(drone)

        # TAKEOFF
        if phase == "TAKEOFF":

            target_xy = [
                start[0],
                start[1]
            ]

            target_z = TARGET_Z

            if (
                pos[2] > TARGET_Z - 0.08
                and abs(lin_vel[2]) < 0.25
            ):

                phase = "ACQUIRE"

        # ACQUIRE / SEARCH
        if phase in ("ACQUIRE", "SEARCH"):

            frame = camera_image(drone)

            center, annotated = detect_marker(
                frame, detector
            )

            total_frames += 1

            if center is not None:

                detection_frames += 1

                last_detection_time = t

                offset = pixel_error_to_body_xy(center)

                target_xy = [
                    pos[0] + offset[0],
                    pos[1] + offset[1]
                ]

                last_seen_target = target_xy.copy()

                phase = "VISUAL_ALIGN"

                if not camera_debug_saved:

                    cv2.imwrite(
                        DEBUG_IMAGE,
                        annotated
                    )

                    camera_debug_saved = True

            else:

                if phase != "SEARCH":

                    phase = "SEARCH"
                    search_index = 0

                search_target = SEARCH_WAYPOINTS[
                    search_index
                ]

                target_xy = [
                    search_target[0],
                    search_target[1]
                ]

                if math.hypot(
                    pos[0] - search_target[0],
                    pos[1] - search_target[1]
                ) < 0.18:

                    search_index = (
                        search_index + 1
                    ) % len(SEARCH_WAYPOINTS)

                if (
                    t - last_detection_time > 1.0
                    and not camera_debug_saved
                ):

                    cv2.imwrite(
                        DEBUG_IMAGE,
                        frame
                    )

                    camera_debug_saved = True

        # VISUAL ALIGNMENT
        elif phase == "VISUAL_ALIGN":

            frame = camera_image(drone)

            center, annotated = detect_marker(
                frame, detector
            )

            total_frames += 1

            if center is not None:

                detection_frames += 1

                last_detection_time = t

                offset = pixel_error_to_body_xy(center)

                target_xy = [
                    pos[0] + offset[0],
                    pos[1] + offset[1]
                ]

                last_seen_target = target_xy.copy()

                if not camera_debug_saved:

                    cv2.imwrite(
                        DEBUG_IMAGE,
                        annotated
                    )

                    camera_debug_saved = True

            elif t - last_detection_time > 0.35:

                phase = "SEARCH"
                search_index = 0

                target_xy = [
                    pos[0],
                    pos[1]
                ]

            if center is not None:

                image_error = math.hypot(
                    center[0] - IMAGE_W / 2,
                    center[1] - IMAGE_H / 2
                )

                if image_error < 15:
                    stable_frames += 1
                else:
                    stable_frames = 0

                if stable_frames >= STABLE_REQUIRED:
                    phase = "DESCEND"

        # DESCENT
        elif phase == "DESCEND":

            target_z = LANDING_Z

            if last_seen_target is not None:
                target_xy = last_seen_target

            if (
                pos[2] <= LANDING_Z + 0.04
                and abs(lin_vel[2]) < 0.20
            ):

                phase = "LANDED"

        elif phase == "LANDED":

            landing_success = True
            break

        # Target altitude
        if phase in (
            "TAKEOFF",
            "ACQUIRE",
            "SEARCH",
            "VISUAL_ALIGN"
        ):

            target_z = TARGET_Z

        elif phase == "DESCEND":

            target_z = LANDING_Z

        motor_controller(
            drone,
            motor_positions,
            target_xy,
            target_z
        )

        p.stepSimulation()

        # Actual error relative to known docking pad center
        actual_xy_error = math.hypot(
            pos[0] - PAD_X,
            pos[1] - PAD_Y
        )

        max_xy_error = max(
            max_xy_error,
            actual_xy_error
        )

        final_xy_error = actual_xy_error

        if int(t * 10) != int((t - DT) * 10):

            vision_state = (
                "DETECTED"
                if (t - last_detection_time) < 0.2
                else "LOST"
            )

            print(
                f"t={t:5.1f}s | "
                f"phase={phase:12s} | "
                f"pos=({pos[0]:+.2f},"
                f"{pos[1]:+.2f},{pos[2]:.2f}) | "
                f"pad_error={actual_xy_error:.3f}m | "
                f"vision={vision_state}"
            )

        log_rows.append({
            "trial": index,
            "time_s": round(t, 4),
            "phase": phase,
            "x_m": pos[0],
            "y_m": pos[1],
            "z_m": pos[2],
            "pad_xy_error_m": actual_xy_error,
            "vision_detected": int(
                (t - last_detection_time) < 0.2
            ),
        })

        if gui:
            time.sleep(DT)

        t += DT

    # Final measurement against actual pad center
    final_pos, _ = p.getBasePositionAndOrientation(
        drone
    )

    final_xy_error = math.hypot(
        final_pos[0] - PAD_X,
        final_pos[1] - PAD_Y
    )

    if phase == "LANDED":
        landing_success = True

    print("-" * 68)

    print(
        f"TRIAL {index} RESULT: "
        f"{'SUCCESS' if landing_success else 'FAILED'}"
    )

    print(
        f"Final position: "
        f"({final_pos[0]:+.3f}, "
        f"{final_pos[1]:+.3f}, "
        f"{final_pos[2]:.3f}) m"
    )

    print(
        f"Actual pad XY error: "
        f"{final_xy_error:.4f} m"
    )

    print(
        f"ArUco detection rate: "
        f"{100.0 * detection_frames / max(1, total_frames):.1f}%"
    )

    print(f"Elapsed time: {t:.2f} s")

    print("-" * 68)

    return {
        "trial": index,
        "start_x_m": start[0],
        "start_y_m": start[1],
        "success": int(landing_success),
        "elapsed_s": round(t, 3),
        "final_x_m": round(final_pos[0], 4),
        "final_y_m": round(final_pos[1], 4),
        "final_z_m": round(final_pos[2], 4),
        "final_xy_error_m": round(final_xy_error, 5),
        "detection_rate_pct": round(
            100.0 * detection_frames /
            max(1, total_frames), 2
        ),
        "max_xy_error_m": round(max_xy_error, 4),
        "final_phase": phase,
    }


# ----------------------------- MAIN -----------------------------

def main():

    if not hasattr(cv2, "aruco"):

        raise RuntimeError(
            "cv2.aruco tidak tersedia. "
            "Install opencv-contrib-python, "
            "bukan opencv-python."
        )

    dictionary = get_aruco_dictionary()

    detector = make_aruco_detector(
        dictionary
    )

    connection_mode = (
        p.GUI if GUI else p.DIRECT
    )

    p.connect(connection_mode)

    p.configureDebugVisualizer(
        p.COV_ENABLE_GUI, 0
    )

    p.setRealTimeSimulation(0)

    print("=" * 72)
    print(
        f"PRECISION LANDING {VERSION} "
        "- VISUAL ACQUISITION & SEARCH"
    )
    print("=" * 72)

    print(
        "Model      : 3D quadcopter, "
        "4 independent rotor thrusts"
    )

    print(
        "Controller : position PD + "
        "attitude PD + Quad-X mixer"
    )

    print(
        "Vision     : virtual downward camera "
        "+ OpenCV ArUco ID 0"
    )

    print(
        "Acquisition: predefined search sweep, "
        "then visual alignment"
    )

    print(
        "Landing    : descend after marker "
        "centered and stable"
    )

    print("=" * 72)

    results = []

    for i, start in enumerate(STARTS, start=1):

        result = run_trial(
            i,
            start,
            dictionary,
            detector,
            GUI
        )

        results.append(result)

        if GUI:

            input(
                "Tekan ENTER untuk melanjutkan "
                "ke trial berikutnya..."
            )

    fields = list(results[0].keys())

    with open(
        TRIAL_CSV,
        "w",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=fields
        )

        writer.writeheader()
        writer.writerows(results)

    success_count = sum(
        r["success"] for r in results
    )

    success_rate = (
        100.0 * success_count / len(results)
    )

    avg_time = float(
        np.mean([
            r["elapsed_s"] for r in results
        ])
    )

    avg_error = float(
        np.mean([
            r["final_xy_error_m"] for r in results
        ])
    )

    avg_detection = float(
        np.mean([
            r["detection_rate_pct"] for r in results
        ])
    )

    summary = {
        "version": VERSION,
        "total_trials": len(results),
        "successful_trials": success_count,
        "success_rate_pct": round(success_rate, 2),
        "average_elapsed_s": round(avg_time, 3),
        "average_final_xy_error_m": round(avg_error, 5),
        "average_detection_rate_pct": round(
            avg_detection, 2
        ),
    }

    with open(
        SUMMARY_CSV,
        "w",
        newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=list(summary.keys())
        )

        writer.writeheader()
        writer.writerow(summary)

    print("\n" + "=" * 72)
    print(
        f"PRECISION LANDING {VERSION} - SUMMARY"
    )
    print("=" * 72)

    print(
        f"Successful trials: "
        f"{success_count}/{len(results)}"
    )

    print(
        f"Success rate: {success_rate:.1f}%"
    )

    print(
        f"Average time: {avg_time:.2f} s"
    )

    print(
        f"Average final XY error "
        f"(actual pad center): {avg_error:.4f} m"
    )

    print(
        f"Average detection rate: "
        f"{avg_detection:.1f}%"
    )

    print(f"Trial CSV: {TRIAL_CSV}")
    print(f"Summary CSV: {SUMMARY_CSV}")
    print(f"Camera debug image: {DEBUG_IMAGE}")

    print("=" * 72)

    p.disconnect()


if __name__ == "__main__":
    main()
