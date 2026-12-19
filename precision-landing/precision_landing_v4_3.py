
#!/usr/bin/env python3
# ================================================================
# PRECISION LANDING V4.3
# ADVANCED 3D PRESENTATION SIMULATION
# 3D QUADCOPTER + ARUCO POSE ESTIMATION (SOLVEPNP)
# VISUAL POSITION ESTIMATION + ADAPTIVE LANDING
# ================================================================

import os
import time
import math
import csv
import cv2
import numpy as np
import pybullet as p
import pybullet_data

# ================================================================
# 1. CONFIGURATION
# ================================================================

VERSION = "V4.3 - ADVANCED 3D SIMULATION"

DT = 1.0 / 240.0
MAX_TIME = 24.0
TOTAL_TRIALS = 3
GUI_SLEEP_FACTOR = 0.35  # presentation pacing; 1.0 = real-time
# GUI aktif secara default agar simulasi terlihat.
# Untuk mode tanpa jendela (headless): PRECISION_LANDING_GUI=0 python3 precision_landing_v4_3.py
GUI = os.environ.get("PRECISION_LANDING_GUI", "1") == "1"
# OpenCV HighGUI may fail on some Ubuntu/WSL setups due to Qt xcb dependencies.
# Enable its separate camera window only when explicitly requested.
CAMERA_WINDOW = os.environ.get("PRECISION_LANDING_CAMERA_WINDOW", "0") == "1"

# Controlled environmental disturbances. Values are deliberately modest
# so the baseline mission remains testable while recovery is observable.
WIND_FORCE_MAX = 0.45                 # Newtons, horizontal resultant limit
WIND_GUST_PERIOD = 5.0                # seconds
CAMERA_CORNER_NOISE_STD_PX = 0.35     # Gaussian noise added to image corners
DROPOUT_PERIOD = 5.0                  # seconds between dropout windows
DROPOUT_DURATION = 0.50               # seconds; longer than LOST_TIMEOUT
RANDOM_SEED_BASE = 42500

IMAGE_W = 480
IMAGE_H = 360

CAMERA_FOV = 90.0
CAMERA_NEAR = 0.05
CAMERA_FAR = 8.0

# Intrinsic camera model derived from the virtual camera FOV.
FOCAL_LENGTH_PX = IMAGE_H / (2.0 * math.tan(math.radians(CAMERA_FOV / 2.0)))
CAMERA_MATRIX = np.array([
    [FOCAL_LENGTH_PX, 0.0, IMAGE_W / 2.0],
    [0.0, FOCAL_LENGTH_PX, IMAGE_H / 2.0],
    [0.0, 0.0, 1.0]
], dtype=np.float64)
DIST_COEFFS = np.zeros((5, 1), dtype=np.float64)

MARKER_ID = 0
MARKER_SIZE = 0.30
DICT_NAME = "DICT_4X4_50"

PAD_X = 0.0
PAD_Y = 0.0
PAD_TOP_Z = 0.16

TARGET_Z = 1.25
LANDING_Z = 0.27

XY_TOL = 0.12
Z_TOL = 0.10

STABLE_REQUIRED = 50
ALIGN_TIMEOUT = 8.0
LOST_TIMEOUT = 0.40

# Sepuluh trial memakai kondisi awal identik agar demonstrasi repeatable
# dan perbandingan hasil antar-trial adil. Dunia PyBullet di-reset tiap trial.
BASE_START = (-2.0, -1.2, 0.25)
STARTS = [BASE_START for _ in range(TOTAL_TRIALS)]

SEARCH_WAYPOINTS = [
    (-1.35, -0.80),
    (-0.65, -0.38),
    (0.0, 0.0),
]

# ================================================================
# 2. QUADCOPTER PHYSICAL MODEL
# ================================================================

MASS = 1.20
GRAVITY = 9.81

ARM = 0.19

MAX_MOTOR_THRUST = 9.0
MIN_MOTOR_THRUST = 0.0

YAW_COEFF = 0.018

INERTIA = (0.018, 0.018, 0.032)

# ================================================================
# 3. CONTROLLER PARAMETERS
# ================================================================

KP_XY = 2.0
KD_XY = 2.2

KP_Z = 7.0
KD_Z = 3.8

KP_ATT = 0.35
KD_ATT = 0.09

KP_YAW = 0.08
KD_YAW = 0.025

MAX_TILT = math.radians(18.0)
MAX_XY_ACCEL = 2.0

MAX_HORIZONTAL_SPEED = 1.2
MAX_VERTICAL_SPEED = 0.8

# ================================================================
# 4. OUTPUT FILES
# ================================================================

OUTPUT_DIR = os.path.dirname(
    os.path.abspath(__file__)
)

TRIAL_CSV = os.path.join(
    OUTPUT_DIR,
    "precision_landing_v4_3_trials.csv"
)

SUMMARY_CSV = os.path.join(
    OUTPUT_DIR,
    "precision_landing_v4_3_summary.csv"
)

DEBUG_IMAGE = os.path.join(
    OUTPUT_DIR,
    "precision_landing_v4_3_camera_debug.png"
)

FRAME_LOG_CSV = os.path.join(
    OUTPUT_DIR,
    "precision_landing_v4_3_frame_log.csv"
)

# ================================================================
# 5. ARUCO FUNCTIONS
# ================================================================

def get_aruco_dictionary():

    aruco = cv2.aruco

    dictionary_id = getattr(
        aruco,
        DICT_NAME
    )

    return aruco.getPredefinedDictionary(
        dictionary_id
    )


def make_aruco_detector(dictionary):

    aruco = cv2.aruco

    if hasattr(aruco, "DetectorParameters"):
        params = aruco.DetectorParameters()
    else:
        params = aruco.DetectorParameters_create()

    # Parameter dibuat lebih toleran untuk marker yang kecil/jauh.
    # Properti dicek satu per satu agar kompatibel dengan beberapa versi OpenCV.
    detector_settings = {
        "adaptiveThreshWinSizeMin": 3,
        "adaptiveThreshWinSizeMax": 35,
        "adaptiveThreshWinSizeStep": 4,
        "minMarkerPerimeterRate": 0.015,
        "maxMarkerPerimeterRate": 4.0,
        "polygonalApproxAccuracyRate": 0.05,
        "minCornerDistanceRate": 0.03,
        "minDistanceToBorder": 2,
        "cornerRefinementMethod": getattr(
            aruco, "CORNER_REFINE_SUBPIX", 1
        ),
        "cornerRefinementWinSize": 5,
        "cornerRefinementMaxIterations": 30,
        "cornerRefinementMinAccuracy": 0.05,
    }

    for name, value in detector_settings.items():
        if hasattr(params, name):
            setattr(params, name, value)

    if hasattr(aruco, "ArucoDetector"):
        detector = aruco.ArucoDetector(dictionary, params)
        return lambda image: detector.detectMarkers(image)

    return lambda image: aruco.detectMarkers(
        image,
        dictionary,
        parameters=params
    )


def make_marker_bitmap(dictionary):

    aruco = cv2.aruco

    if hasattr(aruco, "generateImageMarker"):

        return aruco.generateImageMarker(
            dictionary,
            MARKER_ID,
            600
        )

    marker = np.zeros(
        (600, 600),
        dtype=np.uint8
    )

    aruco.drawMarker(
        dictionary,
        MARKER_ID,
        600,
        marker,
        1
    )

    return marker


def make_aruco_bitmap(dictionary):

    marker = make_marker_bitmap(dictionary)

    result = np.zeros(
        (6, 6),
        dtype=np.uint8
    )

    for row in range(6):

        for col in range(6):

            yy = int(
                (row + 0.5) * 600 / 6
            )

            xx = int(
                (col + 0.5) * 600 / 6
            )

            result[row, col] = marker[yy, xx]

    return result


# ================================================================
# 6. WORLD BUILDING
# ================================================================

def create_box(
    position,
    half_extents,
    mass=0.0,
    rgba=(0.5, 0.5, 0.5, 1.0)
):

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

    bitmap = make_aruco_bitmap(dictionary)

    cell = MARKER_SIZE / 6.0

    thickness = 0.003

    create_box(
        (
            PAD_X,
            PAD_Y,
            PAD_TOP_Z + thickness / 2
        ),
        (
            MARKER_SIZE / 2,
            MARKER_SIZE / 2,
            thickness / 2
        ),
        0.0,
        (1, 1, 1, 1)
    )

    for row in range(6):

        for col in range(6):

            if bitmap[row, col] < 128:

                x = PAD_X + (
                    col - 2.5
                ) * cell

                y = PAD_Y + (
                    2.5 - row
                ) * cell

                create_box(
                    (
                        x,
                        y,
                        PAD_TOP_Z + thickness + 0.0015
                    ),
                    (
                        cell * 0.499,
                        cell * 0.499,
                        0.0015
                    ),
                    0.0,
                    (0.01, 0.01, 0.01, 1)
                )


def build_world(dictionary):

    p.resetSimulation()

    p.setAdditionalSearchPath(
        pybullet_data.getDataPath()
    )

    p.setGravity(
        0,
        0,
        -GRAVITY
    )

    p.setTimeStep(DT)

    p.setPhysicsEngineParameter(
        numSolverIterations=100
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

    # High-contrast landing-zone graphics (visual-only).
    # Four corner beacons and a perimeter ring make the pad easier to read.
    beacon_positions = [
        (-0.62, -0.62), (-0.62, 0.62),
        (0.62, -0.62), (0.62, 0.62)
    ]
    for bx, by in beacon_positions:
        beacon = p.createVisualShape(
            p.GEOM_CYLINDER, radius=0.045, length=0.025,
            rgbaColor=(0.10, 0.95, 0.72, 1.0)
        )
        p.createMultiBody(
            baseMass=0, baseCollisionShapeIndex=-1,
            baseVisualShapeIndex=beacon,
            basePosition=(PAD_X + bx, PAD_Y + by, 0.18)
        )

    # Directional landing-zone chevrons outside the marker footprint.
    for side in (-1, 1):
        create_box(
            (PAD_X + side * 0.48, PAD_Y, 0.171),
            (0.012, 0.20, 0.004),
            0.0, (0.95, 0.62, 0.08, 1.0)
        )

    # Platform borders

    borders = [
        (
            (PAD_X, PAD_Y - 0.78, 0.085),
            (0.78, 0.025, 0.008)
        ),
        (
            (PAD_X, PAD_Y + 0.78, 0.085),
            (0.78, 0.025, 0.008)
        ),
        (
            (PAD_X - 0.78, PAD_Y, 0.085),
            (0.025, 0.78, 0.008)
        ),
        (
            (PAD_X + 0.78, PAD_Y, 0.085),
            (0.025, 0.78, 0.008)
        )
    ]

    for position, size in borders:

        create_box(
            position,
            size,
            0.0,
            (0.1, 0.65, 0.2, 1)
        )


# ================================================================
# 7. QUADCOPTER MODEL
# ================================================================

def create_drone(start):

    collision = p.createCollisionShape(
        p.GEOM_BOX,
        halfExtents=(0.17, 0.17, 0.055)
    )

    visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=(0.17, 0.17, 0.055),
        rgbaColor=(0.08, 0.22, 0.85, 1)
    )

    drone = p.createMultiBody(
        baseMass=MASS,
        baseCollisionShapeIndex=collision,
        baseVisualShapeIndex=visual,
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

    # Arm and rotor graphics are drawn relative to the live body pose
    # by draw_drone_visual(); they are presentation-only and do not
    # change the validated rigid-body dynamics or motor controller.
    return drone, motor_positions


# ================================================================
# 8. ADVANCED 3D PRESENTATION VISUALS (VISUAL-ONLY)
# ================================================================

def draw_drone_visual(drone, sim_time):
    """Draw live quad arms and spinning propellers using world-space debug lines."""
    pos, orn = p.getBasePositionAndOrientation(drone)
    rotation = np.asarray(p.getMatrixFromQuaternion(orn), dtype=float).reshape(3, 3)

    body = np.asarray(pos, dtype=float)
    motor_xy = [(ARM, ARM), (-ARM, ARM), (-ARM, -ARM), (ARM, -ARM)]

    for index, (mx, my) in enumerate(motor_xy):
        local_motor = np.array([mx, my, 0.015], dtype=float)
        motor_world = body + rotation @ local_motor
        body_anchor = body + rotation @ np.array([mx * 0.52, my * 0.52, 0.0])

        p.addUserDebugLine(
            body_anchor.tolist(), motor_world.tolist(),
            [0.10, 0.12, 0.16], 6.0, lifeTime=0.14
        )
        p.addUserDebugLine(
            (motor_world - rotation @ np.array([0, 0, 0.012])).tolist(),
            (motor_world + rotation @ np.array([0, 0, 0.012])).tolist(),
            [1.0, 0.42, 0.08], 3.0, lifeTime=0.14
        )

        # Two rotating propeller blades; graphics only, no effect on physics.
        angle = sim_time * (34.0 if index % 2 == 0 else -34.0) + index * math.pi / 2
        blade = 0.105
        for offset in (0.0, math.pi / 2):
            a = angle + offset
            dx = math.cos(a) * blade
            dy = math.sin(a) * blade
            axis_x = rotation @ np.array([dx, dy, 0.025])
            axis_y = rotation @ np.array([-dx, -dy, 0.025])
            p.addUserDebugLine(
                (motor_world + axis_x).tolist(),
                (motor_world + axis_y).tolist(),
                [0.25, 0.85, 1.0], 2.0, lifeTime=0.14
            )


def update_telemetry_overlay(drone, phase, sim_time, target_xy,
                             last_detection_time, recovery_events):
    """World-anchored compact telemetry panel for the PyBullet presentation."""
    pos, _ = p.getBasePositionAndOrientation(drone)
    velocity, _ = p.getBaseVelocity(drone)
    pad_error = math.hypot(pos[0] - PAD_X, pos[1] - PAD_Y)
    vision = "DETECTED" if sim_time - last_detection_time < 0.2 else "SEARCHING/LOST"
    lines = [
        "PRECISION LANDING | V4.3",
        f"PHASE: {phase}",
        f"ALTITUDE: {pos[2]:.2f} m   XY ERROR: {pad_error:.3f} m",
        f"XY SPEED: {math.hypot(velocity[0], velocity[1]):.2f} m/s",
        f"ARUCO: {vision}   RECOVERY: {recovery_events}",
        f"TARGET: ({target_xy[0]:+.2f}, {target_xy[1]:+.2f}) m"
    ]
    for row, label in enumerate(lines):
        p.addUserDebugText(
            label, [-2.75, 1.85, 2.15 - row * 0.16],
            textColorRGB=[0.10, 0.95, 0.82] if row == 0 else [0.95, 0.97, 1.0],
            textSize=1.15 if row == 0 else 0.95,
            lifeTime=0.20
        )


def show_onboard_camera(frame, phase, sim_time):
    """Optional OpenCV preview; disabled by default for Qt/xcb compatibility."""
    if not GUI or not CAMERA_WINDOW:
        return
    view = frame.copy()
    cv2.drawMarker(
        view, (IMAGE_W // 2, IMAGE_H // 2), (0, 220, 255),
        markerType=cv2.MARKER_CROSS, markerSize=18, thickness=1
    )
    cv2.putText(
        view, f"ONBOARD CAMERA | {phase}", (10, 22),
        cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 220, 180), 1, cv2.LINE_AA
    )
    cv2.putText(
        view, f"T={sim_time:.1f}s | ARUCO ID {MARKER_ID}", (10, IMAGE_H - 12),
        cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1, cv2.LINE_AA
    )
    cv2.imshow("V4.3 - DRONE ONBOARD CAMERA", view)
    cv2.waitKey(1)


# ================================================================
# 9. VIRTUAL DOWNWARD CAMERA
# ================================================================

def camera_image(drone):

    pos, orn = p.getBasePositionAndOrientation(
        drone
    )

    rotation = np.array(
        p.getMatrixFromQuaternion(orn)
    ).reshape(3, 3)

    body_y = rotation[:, 1]
    body_z = rotation[:, 2]

    eye = np.array(pos) - body_z * 0.055

    target = eye - body_z * 5.0

    view = p.computeViewMatrix(
        eye.tolist(),
        target.tolist(),
        body_y.tolist()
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
        rgba,
        dtype=np.uint8
    ).reshape(
        IMAGE_H,
        IMAGE_W,
        4
    )

    frame = cv2.cvtColor(
        rgba[:, :, :3],
        cv2.COLOR_RGB2BGR
    )
    return frame


# ================================================================
# 9. ARUCO DETECTION
# ================================================================

def detect_marker(frame, detector):

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    # Percobaan pertama memakai citra asli.
    corners, ids, rejected = detector(gray)

    # Jika gagal, coba tingkatkan kontras lokal. Ini membantu ketika
    # marker kecil atau kontrasnya berkurang akibat sudut/jarak kamera.
    if ids is None:
        clahe = cv2.createCLAHE(
            clipLimit=2.0,
            tileGridSize=(8, 8)
        )
        enhanced = clahe.apply(gray)
        corners, ids, rejected = detector(enhanced)

    if ids is None:
        return None, frame, None

    for index, found_id in enumerate(ids.flatten()):
        if int(found_id) == MARKER_ID:
            points = corners[index][0]
            center = points.mean(axis=0)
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

            return center, annotated, corners[index][0]

    return None, frame, None


def detect_marker_with_dropout(frame, detector, sim_time):
    """Simulate temporary camera/marker detection loss at fixed intervals."""
    cycle_time = sim_time % DROPOUT_PERIOD
    dropout_active = cycle_time < DROPOUT_DURATION
    if dropout_active:
        return None, frame, None, True
    center, annotated, corners = detect_marker(frame, detector)
    return center, annotated, corners, False


# ================================================================
# 10. VISUAL POSITION ESTIMATION
# ================================================================

def estimate_marker_pose_world(marker_corners, drone):
    """Robust ArUco pose estimate; reject invalid/implausible solvePnP output."""
    if marker_corners is None:
        return None, None

    half = MARKER_SIZE / 2.0
    object_points = np.array([
        [-half,  half, 0.0],
        [ half,  half, 0.0],
        [ half, -half, 0.0],
        [-half, -half, 0.0]
    ], dtype=np.float64)
    image_points = np.asarray(marker_corners, dtype=np.float64).reshape(4, 2)
    if CAMERA_CORNER_NOISE_STD_PX > 0.0:
        image_points = image_points + np.random.normal(
            0.0, CAMERA_CORNER_NOISE_STD_PX, image_points.shape
        )

    if not np.all(np.isfinite(image_points)):
        return None, None
    if np.max(np.ptp(image_points, axis=0)) < 3.0:
        return None, None

    flag = getattr(cv2, "SOLVEPNP_IPPE_SQUARE", cv2.SOLVEPNP_ITERATIVE)
    try:
        ok, rvec, tvec = cv2.solvePnP(
            object_points, image_points, CAMERA_MATRIX, DIST_COEFFS,
            flags=flag
        )
    except (cv2.error, ValueError, TypeError):
        return None, None

    if not ok or rvec is None or tvec is None:
        return None, None
    if not np.all(np.isfinite(rvec)) or not np.all(np.isfinite(tvec)):
        return None, None

    # OpenCV camera convention: a visible marker must be in front of camera (+Z).
    marker_range = float(np.linalg.norm(tvec))
    if not np.isfinite(marker_range) or float(tvec[2, 0]) <= 0.05 or marker_range > CAMERA_FAR:
        return None, None

    try:
        projected, _ = cv2.projectPoints(
            object_points, rvec, tvec, CAMERA_MATRIX, DIST_COEFFS
        )
        reprojection_error = float(np.mean(np.linalg.norm(
            projected.reshape(4, 2) - image_points, axis=1
        )))
        rotation_vector, _ = cv2.Rodrigues(rvec)
    except cv2.error:
        return None, None

    if (not np.isfinite(reprojection_error) or reprojection_error > 4.0
            or not np.all(np.isfinite(rotation_vector))):
        return None, None

    pos, orn = p.getBasePositionAndOrientation(drone)
    if not np.all(np.isfinite(pos)) or not np.all(np.isfinite(orn)):
        return None, None

    body_rotation = np.asarray(
        p.getMatrixFromQuaternion(orn), dtype=float
    ).reshape(3, 3)
    if not np.all(np.isfinite(body_rotation)):
        return None, None

    body_x = body_rotation[:, 0]
    body_y = body_rotation[:, 1]
    body_z = body_rotation[:, 2]
    camera_origin = np.asarray(pos, dtype=float) - body_z * 0.055
    camera_to_marker_camera = np.array([
        float(tvec[0, 0]), -float(tvec[1, 0]), -float(tvec[2, 0])
    ], dtype=float)
    camera_to_marker_world = (
        body_x * camera_to_marker_camera[0]
        + body_y * camera_to_marker_camera[1]
        + body_z * camera_to_marker_camera[2]
    )
    marker_world = camera_origin + camera_to_marker_world

    if not np.all(np.isfinite(marker_world)):
        return None, None

    return (float(marker_world[0]), float(marker_world[1])), reprojection_error


# ================================================================
# 11. CONTROL HELPERS
# ================================================================

def wrap_angle(angle):

    return (
        (angle + math.pi)
        % (2.0 * math.pi)
    ) - math.pi


def limit_vector(x, y, maximum):

    magnitude = math.hypot(x, y)

    if magnitude > maximum:

        scale = maximum / magnitude

        return (
            x * scale,
            y * scale
        )

    return x, y


# ================================================================
# 12. FOUR MOTOR CONTROLLER
# ================================================================

def motor_controller(
    drone,
    motor_positions,
    target_xy,
    target_z,
    yaw_target=0.0
):

    pos, orn = p.getBasePositionAndOrientation(
        drone
    )

    velocity, angular_velocity = p.getBaseVelocity(
        drone
    )

    if (not np.all(np.isfinite(pos)) or not np.all(np.isfinite(orn))
            or not np.all(np.isfinite(velocity))
            or not np.all(np.isfinite(angular_velocity))
            or not np.all(np.isfinite(target_xy))
            or not np.isfinite(target_z)):
        return False

    roll, pitch, yaw = p.getEulerFromQuaternion(
        orn
    )

    # Position errors

    ex = target_xy[0] - pos[0]
    ey = target_xy[1] - pos[1]

    ez = target_z - pos[2]

    # Horizontal PD controller

    ax = (
        KP_XY * ex
        - KD_XY * velocity[0]
    )

    ay = (
        KP_XY * ey
        - KD_XY * velocity[1]
    )

    ax, ay = limit_vector(
        ax,
        ay,
        MAX_XY_ACCEL
    )

    # Desired roll and pitch.
    # Signs are selected for positive world acceleration.

    desired_roll = np.clip(
        -ay / GRAVITY,
        -MAX_TILT,
        MAX_TILT
    )

    desired_pitch = np.clip(
        ax / GRAVITY,
        -MAX_TILT,
        MAX_TILT
    )

    # Vertical PD controller

    desired_vertical_speed = np.clip(
        KP_Z * ez,
        -MAX_VERTICAL_SPEED,
        MAX_VERTICAL_SPEED
    )

    vertical_accel = (
        4.0 * (desired_vertical_speed - velocity[2])
    )

    total_thrust = MASS * (
        GRAVITY + vertical_accel
    )

    cos_roll = max(
        0.75,
        math.cos(roll) * math.cos(pitch)
    )

    total_thrust /= cos_roll

    total_thrust = float(
        np.clip(
            total_thrust,
            0.0,
            4.0 * MAX_MOTOR_THRUST
        )
    )

    # Attitude PD controller

    tau_roll = (
        KP_ATT * (desired_roll - roll)
        - KD_ATT * angular_velocity[0]
    )

    tau_pitch = (
        KP_ATT * (desired_pitch - pitch)
        - KD_ATT * angular_velocity[1]
    )

    tau_yaw = (
        KP_YAW * wrap_angle(yaw_target - yaw)
        - KD_YAW * angular_velocity[2]
    )

    # Corrected allocation matrix.
    # Motor positions:
    # 1: (+ARM,+ARM)
    # 2: (-ARM,+ARM)
    # 3: (-ARM,-ARM)
    # 4: (+ARM,-ARM)

    allocation = np.array([
        [1, 1, 1, 1],
        [ARM, ARM, -ARM, -ARM],
        [-ARM, ARM, ARM, -ARM],
        [
            YAW_COEFF,
            -YAW_COEFF,
            YAW_COEFF,
            -YAW_COEFF
        ]
    ], dtype=float)

    desired = np.array([
        total_thrust,
        tau_roll,
        tau_pitch,
        tau_yaw
    ], dtype=float)

    if not np.all(np.isfinite(desired)):
        return False

    thrusts = np.linalg.pinv(allocation) @ desired
    if not np.all(np.isfinite(thrusts)):
        return False

    thrusts = np.clip(
        thrusts,
        MIN_MOTOR_THRUST,
        MAX_MOTOR_THRUST
    )

    # Apply four independent motor forces

    for i, (x, y, z) in enumerate(motor_positions):

        p.applyExternalForce(
            drone,
            -1,
            (0, 0, float(thrusts[i])),
            (x, y, z),
            p.LINK_FRAME
        )

        spin_direction = (
            1 if i in (0, 2) else -1
        )

        p.applyExternalTorque(
            drone,
            -1,
            (
                0,
                0,
                float(
                    spin_direction
                    * YAW_COEFF
                    * thrusts[i]
                )
            ),
            p.LINK_FRAME
        )

    return True


# ================================================================
# 13. TRIAL EXECUTION
# ================================================================

def run_trial(
    index,
    start,
    dictionary,
    detector,
    gui
):

    np.random.seed(RANDOM_SEED_BASE + index)
    build_world(dictionary)

    drone, motor_positions = create_drone(
        start
    )

    if gui:

        p.resetDebugVisualizerCamera(
            cameraDistance=6.8,
            cameraYaw=42,
            cameraPitch=-48,
            cameraTargetPosition=[0, 0, 0.65]
        )

    print("\n" + "=" * 68)

    print(
        f"TRIAL {index}: "
        f"start=({start[0]:.2f},{start[1]:.2f})"
    )

    print("=" * 68)

    t = 0.0

    phase = "TAKEOFF"

    target_xy = [
        float(start[0]),
        float(start[1])
    ]

    target_z = TARGET_Z

    search_index = 0

    last_detection_time = -100.0
    last_valid_pose_time = -100.0
    last_valid_visual_error = float("inf")
    pose_invalid_since = None
    last_valid_target_xy = [float(start[0]), float(start[1])]

    alignment_start = None

    stable_frames = 0
    recovery_events = 0

    detection_frames = 0
    total_frames = 0

    landing_success = False
    simulation_invalid = False

    camera_debug_saved = False

    final_xy_error = float("inf")
    max_xy_error = 0.0

    log_rows = []
    dropout_active = False

    while t < MAX_TIME:

        pos, orn = p.getBasePositionAndOrientation(
            drone
        )

        velocity, angular_velocity = p.getBaseVelocity(
            drone
        )

        if (not np.all(np.isfinite(pos)) or not np.all(np.isfinite(orn))
                or not np.all(np.isfinite(velocity))
                or not np.all(np.isfinite(angular_velocity))):
            print("SAFETY STOP: NON-FINITE DRONE STATE")
            simulation_invalid = True
            break

        # --------------------------------------------------------
        # TAKEOFF
        # --------------------------------------------------------

        if phase == "TAKEOFF":

            target_xy = [
                float(start[0]),
                float(start[1])
            ]

            target_z = TARGET_Z

            if (
                pos[2] >= TARGET_Z - 0.08
                and abs(velocity[2]) < 0.25
            ):

                phase = "SEARCH"

                search_index = 0

                print("TAKEOFF COMPLETE -> SEARCH")

        # --------------------------------------------------------
        # SEARCH AND VISUAL ACQUISITION
        # --------------------------------------------------------

        if phase == "SEARCH":

            frame = camera_image(drone)
            show_onboard_camera(frame, phase, t)

            center, annotated, marker_corners, dropout_active = detect_marker_with_dropout(
                frame, detector, t
            )

            total_frames += 1

            if center is not None:

                detection_frames += 1

                last_detection_time = t

                estimated_target, reprojection_error = estimate_marker_pose_world(
                    marker_corners, drone
                )

                if (estimated_target is not None
                        and reprojection_error is not None
                        and np.all(np.isfinite(estimated_target))
                        and np.isfinite(reprojection_error)):

                    target_xy = [
                        float(estimated_target[0]),
                        float(estimated_target[1])
                    ]

                    phase = "VISUAL_ALIGN"

                    alignment_start = t

                    stable_frames = 0

                    print("ARUCO DETECTED -> VISUAL ALIGN")

                    if not camera_debug_saved:

                        cv2.imwrite(
                            DEBUG_IMAGE,
                            annotated
                        )

                        camera_debug_saved = True

            else:

                waypoint = SEARCH_WAYPOINTS[
                    search_index
                ]

                target_xy = [
                    float(waypoint[0]),
                    float(waypoint[1])
                ]

                distance = math.hypot(
                    pos[0] - waypoint[0],
                    pos[1] - waypoint[1]
                )

                if distance < 0.22:

                    search_index = (
                        search_index + 1
                    ) % len(SEARCH_WAYPOINTS)

                if not camera_debug_saved:

                    cv2.imwrite(
                        DEBUG_IMAGE,
                        frame
                    )

                    camera_debug_saved = True

        # --------------------------------------------------------
        # VISUAL ALIGNMENT
        # --------------------------------------------------------

        elif phase == "VISUAL_ALIGN":

            frame = camera_image(drone)
            show_onboard_camera(frame, phase, t)

            center, annotated, marker_corners, dropout_active = detect_marker_with_dropout(
                frame, detector, t
            )

            total_frames += 1

            if center is not None:

                detection_frames += 1

                last_detection_time = t

                estimated_target, reprojection_error = estimate_marker_pose_world(
                    marker_corners, drone
                )

                pose_valid = (
                    estimated_target is not None
                    and reprojection_error is not None
                    and np.all(np.isfinite(estimated_target))
                    and np.isfinite(reprojection_error)
                    and reprojection_error <= 4.0
                )

                if pose_valid:

                    # Smooth target update

                    target_xy[0] = (
                        0.65 * target_xy[0]
                        + 0.35 * estimated_target[0]
                    )

                    target_xy[1] = (
                        0.65 * target_xy[1]
                        + 0.35 * estimated_target[1]
                    )
                    last_valid_target_xy = list(target_xy)
                    last_valid_pose_time = t
                    last_valid_visual_error = math.hypot(
                        estimated_target[0] - PAD_X,
                        estimated_target[1] - PAD_Y
                    )
                    pose_invalid_since = None

                if not camera_debug_saved:

                    cv2.imwrite(
                        DEBUG_IMAGE,
                        annotated
                    )

                    camera_debug_saved = True

                image_error = math.hypot(
                    center[0] - IMAGE_W / 2,
                    center[1] - IMAGE_H / 2
                )

                if pose_valid and image_error < 18:
                    stable_frames += 1
                else:
                    stable_frames = 0

                # V4.2.0: descend gate uses the marker pose estimated from
                # image corners (solvePnP), not the ground-truth pad distance.
                visual_xy_error = (
                    math.hypot(
                        estimated_target[0] - PAD_X,
                        estimated_target[1] - PAD_Y
                    )
                    if pose_valid else float("inf")
                )

                if (
                    stable_frames >= STABLE_REQUIRED
                    and visual_xy_error <= XY_TOL
                    and reprojection_error is not None
                    and reprojection_error <= 3.0
                    and abs(velocity[0]) < 0.15
                    and abs(velocity[1]) < 0.15
                ):

                    phase = "DESCEND"

                    print(
                        "ALIGNMENT STABLE -> DESCEND"
                    )

            elif (
                t - last_detection_time > LOST_TIMEOUT
            ):

                phase = "SEARCH"

                search_index = 0

                stable_frames = 0

                recovery_events += 1
                print(
                    "MARKER LOST -> RECOVERY SEARCH"
                )

            if (
                alignment_start is not None
                and t - alignment_start > ALIGN_TIMEOUT
            ):

                phase = "SEARCH"

                search_index = 0

                stable_frames = 0

                alignment_start = None

                print(
                    "ALIGNMENT TIMEOUT -> SEARCH"
                )

        # --------------------------------------------------------
        # DESCENT: tolerate brief pose failures; never bounce to takeoff altitude
        # --------------------------------------------------------

        elif phase == "DESCEND":

            target_z = LANDING_Z
            frame = camera_image(drone)
            show_onboard_camera(frame, phase, t)
            center, annotated, marker_corners, dropout_active = detect_marker_with_dropout(
                frame, detector, t
            )
            total_frames += 1
            descent_visual_error = last_valid_visual_error

            if center is not None:
                detection_frames += 1
                last_detection_time = t
                descent_target, reprojection_error = estimate_marker_pose_world(
                    marker_corners, drone
                )

                pose_valid = (
                    descent_target is not None
                    and reprojection_error is not None
                    and np.all(np.isfinite(descent_target))
                    and np.isfinite(reprojection_error)
                    and reprojection_error <= 4.0
                )

                if pose_valid:
                    candidate_xy = np.asarray(descent_target, dtype=float)
                    # Reject implausible one-frame jumps instead of feeding them to the controller.
                    jump = math.hypot(
                        candidate_xy[0] - last_valid_target_xy[0],
                        candidate_xy[1] - last_valid_target_xy[1]
                    )
                    if jump < 0.75:
                        target_xy[0] = 0.80 * target_xy[0] + 0.20 * float(candidate_xy[0])
                        target_xy[1] = 0.80 * target_xy[1] + 0.20 * float(candidate_xy[1])
                        last_valid_target_xy = list(target_xy)
                        last_valid_pose_time = t
                        pose_invalid_since = None
                        last_valid_visual_error = math.hypot(
                            candidate_xy[0] - PAD_X,
                            candidate_xy[1] - PAD_Y
                        )
                        descent_visual_error = last_valid_visual_error
                    else:
                        pose_valid = False

                if not pose_valid and pose_invalid_since is None:
                    pose_invalid_since = t

            else:
                if pose_invalid_since is None:
                    pose_invalid_since = t

            # Short visual interruptions do not cancel descent.
            # If vision is unavailable for too long, hold current altitude and reacquire.
            if pose_invalid_since is not None and t - pose_invalid_since > 0.75:
                target_z = max(LANDING_Z + 0.18, float(pos[2]))
                phase = "VISUAL_ALIGN"
                stable_frames = 0
                alignment_start = t
                target_xy = list(last_valid_target_xy)
                pose_invalid_since = None
                recovery_events += 1
                print("VISION TIMEOUT -> HOLD ALTITUDE AND REALIGN")

            # Keep descending only while the latest trusted visual estimate is near the pad.
            elif descent_visual_error > XY_TOL * 2.0:
                target_z = max(LANDING_Z + 0.18, float(pos[2]))
                phase = "VISUAL_ALIGN"
                stable_frames = 0
                alignment_start = t
                target_xy = list(last_valid_target_xy)
                recovery_events += 1
                print("VISUAL DEVIATION -> HOLD ALTITUDE AND REALIGN")

            elif (
                pos[2] <= LANDING_Z + 0.055
                and abs(velocity[2]) < 0.22
                and descent_visual_error <= XY_TOL * 1.5
                and abs(velocity[0]) < 0.18
                and abs(velocity[1]) < 0.18
            ):
                phase = "LANDED"
                landing_success = True
                print("LANDING SUCCESS")

        elif phase == "LANDED":
            break

        # --------------------------------------------------------
        # ALTITUDE CONTROL
        # --------------------------------------------------------

        if phase in ("TAKEOFF", "SEARCH"):
            target_z = TARGET_Z
        elif phase == "VISUAL_ALIGN":
            # Keep current safe altitude during reacquisition; only initial alignment uses TARGET_Z.
            if alignment_start is None:
                target_z = TARGET_Z
            else:
                target_z = max(LANDING_Z + 0.18, min(TARGET_Z, float(pos[2])))

        elif phase == "DESCEND":

            target_z = LANDING_Z

        # --------------------------------------------------------
        # MOTOR CONTROL
        # --------------------------------------------------------

        if not motor_controller(
            drone,
            motor_positions,
            target_xy,
            target_z
        ):
            print("SAFETY STOP: INVALID CONTROLLER INPUT")
            simulation_invalid = True
            break

        # Environmental wind disturbance: smooth, deterministic horizontal gust.
        gust_phase = (2.0 * math.pi * t / WIND_GUST_PERIOD) + index * 0.37
        wind_x = WIND_FORCE_MAX * math.sin(gust_phase)
        wind_y = WIND_FORCE_MAX * 0.65 * math.cos(gust_phase * 0.83)
        wind_norm = math.hypot(wind_x, wind_y)
        if wind_norm > WIND_FORCE_MAX:
            wind_scale = WIND_FORCE_MAX / wind_norm
            wind_x *= wind_scale
            wind_y *= wind_scale
        p.applyExternalForce(
            drone, -1, (wind_x, wind_y, 0.0),
            (pos[0], pos[1], pos[2]), p.WORLD_FRAME
        )

        p.stepSimulation()

        # Presentation-only graphics: live rotor animation and telemetry.
        if gui and int(t / DT) % 3 == 0:
            draw_drone_visual(drone, t)
            update_telemetry_overlay(
                drone, phase, t, target_xy,
                last_detection_time, recovery_events
            )

        # --------------------------------------------------------
        # MEASUREMENT
        # --------------------------------------------------------

        current_pos, current_orn = p.getBasePositionAndOrientation(
            drone
        )
        if (not np.all(np.isfinite(current_pos))
                or not np.all(np.isfinite(current_orn))):
            print("SAFETY STOP: PHYSICS STATE BECAME NON-FINITE")
            simulation_invalid = True
            break

        actual_xy_error = math.hypot(
            current_pos[0] - PAD_X,
            current_pos[1] - PAD_Y
        )

        max_xy_error = max(
            max_xy_error,
            actual_xy_error
        )

        final_xy_error = actual_xy_error

        if int(t * 10) != int((t - DT) * 10):

            vision_state = (
                "DETECTED"
                if t - last_detection_time < 0.2
                else "LOST"
            )

            print(
                f"t={t:5.1f}s | "
                f"phase={phase:12s} | "
                f"pos=({current_pos[0]:+.2f},"
                f"{current_pos[1]:+.2f},"
                f"{current_pos[2]:.2f}) | "
                f"pad_error={actual_xy_error:.3f}m | "
                f"vision={vision_state}"
            )

        log_rows.append({
            "trial": index,
            "time_s": round(t, 4),
            "phase": phase,
            "x_m": current_pos[0],
            "y_m": current_pos[1],
            "z_m": current_pos[2],
            "pad_xy_error_m": actual_xy_error,
            "vision_detected": int(
                t - last_detection_time < 0.2
            ),
            "wind_force_x_n": round(wind_x, 5),
            "wind_force_y_n": round(wind_y, 5),
            "camera_noise_std_px": CAMERA_CORNER_NOISE_STD_PX,
            "dropout_active": int(dropout_active),
            "recovery_events": recovery_events
        })

        if gui:
            # No artificial sleep: run as fast as PyBullet rendering allows.
            if GUI_SLEEP_FACTOR > 0.0:
                time.sleep(DT * GUI_SLEEP_FACTOR)

        t += DT

        if phase == "LANDED":

            landing_success = True

            break

        # Stop runaway trials if the drone falls off the platform

        if current_pos[2] < 0.08:

            print("SAFETY STOP: DRONE FELL")

            break

    # Simpan rekaman setiap langkah simulasi untuk evaluasi lintasan.
    if log_rows:
        write_header = not os.path.exists(FRAME_LOG_CSV) or index == 1
        with open(FRAME_LOG_CSV, "w" if write_header else "a", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(log_rows[0].keys()))
            if write_header:
                writer.writeheader()
            writer.writerows(log_rows)

    # ============================================================
    # FINAL TRIAL RESULTS
    # ============================================================

    final_pos, _ = p.getBasePositionAndOrientation(
        drone
    )

    final_xy_error = math.hypot(
        final_pos[0] - PAD_X,
        final_pos[1] - PAD_Y
    )

    print("-" * 68)

    print(
        f"TRIAL {index} RESULT: "
        f"{'SUCCESS' if landing_success else 'FAILED'}"
    )

    print(
        f"Final position: "
        f"({final_pos[0]:+.3f},"
        f"{final_pos[1]:+.3f},"
        f"{final_pos[2]:.3f}) m"
    )

    print(
        f"Actual pad XY error: "
        f"{final_xy_error:.4f} m"
    )

    detection_rate = (
        100.0 * detection_frames
        / max(1, total_frames)
    )

    print(
        f"ArUco detection rate: "
        f"{detection_rate:.1f}%"
    )

    print(
        f"Elapsed time: {t:.2f} s"
    )

    print("-" * 68)

    return {
        "trial": index,
        "start_x_m": start[0],
        "start_y_m": start[1],
        "success": int(landing_success),
        "simulation_invalid": int(simulation_invalid),
        "elapsed_s": round(t, 3),
        "final_x_m": round(final_pos[0], 4),
        "final_y_m": round(final_pos[1], 4),
        "final_z_m": round(final_pos[2], 4),
        "final_xy_error_m": round(final_xy_error, 5),
        "detection_rate_pct": round(detection_rate, 2),
        "recovery_events": recovery_events,
        "max_xy_error_m": round(max_xy_error, 4),
        "final_phase": phase
    }


# ================================================================
# 14. MAIN PROGRAM
# ================================================================

def main():

    if not hasattr(cv2, "aruco"):

        raise RuntimeError(
            "cv2.aruco tidak tersedia. "
            "Gunakan opencv-contrib-python."
        )

    dictionary = get_aruco_dictionary()

    detector = make_aruco_detector(
        dictionary
    )

    connection_mode = (
        p.GUI if GUI else p.DIRECT
    )

    client = p.connect(connection_mode)

    if client < 0:

        raise RuntimeError(
            "Gagal menghubungkan PyBullet."
        )

    try:

        p.configureDebugVisualizer(
            p.COV_ENABLE_GUI,
            0
        )
        if GUI:
            p.configureDebugVisualizer(p.COV_ENABLE_SHADOWS, 1)
            p.configureDebugVisualizer(p.COV_ENABLE_RENDERING, 1)

        p.setRealTimeSimulation(0)

        print("=" * 72)

        print(
            f"PRECISION LANDING {VERSION}"
        )

        print(
            "ADVANCED 3D VIEW + ARUCO VISION + ENVIRONMENTAL DISTURBANCES"
        )

        print(
            f"Physics mode: {'GUI' if GUI else 'DIRECT (headless)'}"
        )

        print("=" * 72)

        print(
            "Model      : 3D quadcopter with animated arms and propellers"
        )

        print(
            "Controller : position PD + attitude PD + Quad-X"
        )

        print(
            "Vision      : virtual onboard camera + ArUco + solvePnP"
        )

        print(
            f"Test       : {TOTAL_TRIALS} automatic disturbance trials"
        )
        print(
            "Visuals    : landing-zone beacons + live telemetry + camera window"
        )
        print(
            "Disturbance: wind gust + image-corner noise + scheduled dropout"
        )
        print(
            "Recovery   : marker reacquisition + altitude hold + realignment"
        )

        print(
            "Landing    : validated visual pose + marker-tracked descent"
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


        # Save trial results

        fields = list(results[0].keys())

        with open(
            TRIAL_CSV,
            "w",
            newline=""
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=fields
            )

            writer.writeheader()

            writer.writerows(results)

        # Calculate summary

        success_count = sum(
            item["success"]
            for item in results
        )

        total_trials = len(results)

        success_rate = (
            100.0 * success_count / total_trials
        )

        avg_time = float(
            np.mean([
                item["elapsed_s"]
                for item in results
            ])
        )

        avg_error = float(
            np.mean([
                item["final_xy_error_m"]
                for item in results
            ])
        )

        avg_detection = float(
            np.mean([
                item["detection_rate_pct"]
                for item in results
            ])
        )

        summary = {
            "version": VERSION,
            "total_trials": total_trials,
            "successful_trials": success_count,
            "success_rate_pct": round(success_rate, 2),
            "average_elapsed_s": round(avg_time, 3),
            "average_final_xy_error_m": round(avg_error, 5),
            "average_detection_rate_pct": round(avg_detection, 2),
            "failed_trials": total_trials - success_count
        }

        with open(
            SUMMARY_CSV,
            "w",
            newline=""
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=list(summary.keys())
            )

            writer.writeheader()

            writer.writerow(summary)

        # Final report

        print("\n" + "=" * 72)

        print(
            f"PRECISION LANDING {VERSION} - FINAL SUMMARY"
        )

        print("=" * 72)

        print(
            f"Successful trials: "
            f"{success_count}/{total_trials}"
        )

        print(
            f"Success rate: {success_rate:.1f}%"
        )

        print(f"Average elapsed time: {avg_time:.2f} s/trial")
        print(f"Average final XY error: {avg_error:.4f} m")
        print(f"Average ArUco detection rate: {avg_detection:.1f}%")
        print(f"Failed trials: {total_trials - success_count}")

        print(f"Trial CSV: {TRIAL_CSV}")

        print(f"Summary CSV: {SUMMARY_CSV}")

        print(f"Camera debug: {DEBUG_IMAGE}")

        print(f"Frame log: {FRAME_LOG_CSV}")

        print("=" * 72)

        if GUI:
            input("Jendela simulasi tetap terbuka. Tekan ENTER untuk menutup GUI... ")

    finally:
        # Disconnect hanya client PyBullet yang dibuat oleh program ini.
        try:
            if GUI and CAMERA_WINDOW:
                cv2.destroyAllWindows()
            if p.isConnected(physicsClientId=client):
                p.disconnect(physicsClientId=client)
        except Exception as shutdown_error:
            print(
                f"PyBullet shutdown warning: {shutdown_error}"
            )


# ================================================================
# 15. ENTRY POINT
# ================================================================

if __name__ == "__main__":

    main()
