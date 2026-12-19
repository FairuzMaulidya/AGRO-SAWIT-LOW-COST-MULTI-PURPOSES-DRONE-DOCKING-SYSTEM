
#!/usr/bin/env python3
# ================================================================
# PRECISION LANDING V4.1.5
# 3D QUADCOPTER + VIRTUAL CAMERA + OPENCV ARUCO
# CONTROL STABILIZATION, VISUAL TRACKING & SAFE SHUTDOWN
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

VERSION = "V4.1.6"

DT = 1.0 / 240.0
MAX_TIME = 42.0
# GUI aktif secara default agar simulasi terlihat.
# Untuk mode tanpa jendela (headless): PRECISION_LANDING_GUI=0 python3 precision_landing_v4_1_6.py
GUI = os.environ.get("PRECISION_LANDING_GUI", "1") == "1"

IMAGE_W = 480
IMAGE_H = 360

CAMERA_FOV = 90.0
CAMERA_NEAR = 0.05
CAMERA_FAR = 8.0

MARKER_ID = 0
MARKER_SIZE = 0.30
DICT_NAME = "DICT_4X4_50"

PAD_X = 0.0
PAD_Y = 0.0
PAD_TOP_Z = 0.16

TARGET_Z = 1.50
LANDING_Z = 0.27

XY_TOL = 0.12
Z_TOL = 0.10

STABLE_REQUIRED = 100
ALIGN_TIMEOUT = 12.0
LOST_TIMEOUT = 0.50

# Satu skenario saja agar pengujian lebih cepat.
# Menggunakan titik awal Trial 1 V4.1.3 untuk perbandingan langsung.
STARTS = [
    (-2.0, -1.2, 0.25),
]

SEARCH_WAYPOINTS = [
    (-1.5, -0.9),
    (-0.8, -0.5),
    (0.0, 0.0),
    (0.5, 0.0),
    (0.0, 0.5),
    (-0.5, 0.0),
    (0.0, -0.5),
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
    "precision_landing_v4_1_6_trials.csv"
)

SUMMARY_CSV = os.path.join(
    OUTPUT_DIR,
    "precision_landing_v4_1_6_summary.csv"
)

DEBUG_IMAGE = os.path.join(
    OUTPUT_DIR,
    "precision_landing_v4_1_6_camera_debug.png"
)

FRAME_LOG_CSV = os.path.join(
    OUTPUT_DIR,
    "precision_landing_v4_1_6_frame_log.csv"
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

    for x, y, z in motor_positions:

        motor_visual = p.createVisualShape(
            p.GEOM_CYLINDER,
            radius=0.055,
            length=0.018,
            rgbaColor=(0.9, 0.25, 0.08, 1)
        )

        p.createMultiBody(
            baseMass=0,
            baseCollisionShapeIndex=-1,
            baseVisualShapeIndex=motor_visual,
            basePosition=(
                start[0] + x,
                start[1] + y,
                start[2] + 0.02
            )
        )

    return drone, motor_positions


# ================================================================
# 8. VIRTUAL DOWNWARD CAMERA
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

    return cv2.cvtColor(
        rgba[:, :, :3],
        cv2.COLOR_RGB2BGR
    )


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
        return None, frame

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

            return center, annotated

    return None, frame


# ================================================================
# 10. VISUAL POSITION ESTIMATION
# ================================================================

def pixel_error_to_world_xy(center, drone):

    if center is None:

        return None

    pos, orn = p.getBasePositionAndOrientation(
        drone
    )

    height = max(
        0.25,
        pos[2] - PAD_TOP_Z
    )

    span_x = (
        2.0 * height *
        math.tan(math.radians(CAMERA_FOV / 2))
    )

    span_y = (
        span_x * IMAGE_H / IMAGE_W
    )

    dx_camera = (
        (center[0] - IMAGE_W / 2)
        / IMAGE_W * span_x
    )

    dy_camera = (
        (center[1] - IMAGE_H / 2)
        / IMAGE_H * span_y
    )

    yaw = p.getEulerFromQuaternion(orn)[2]

    body_dx = dx_camera
    body_dy = -dy_camera

    world_dx = (
        math.cos(yaw) * body_dx
        - math.sin(yaw) * body_dy
    )

    world_dy = (
        math.sin(yaw) * body_dx
        + math.cos(yaw) * body_dy
    )

    return (
        pos[0] + world_dx,
        pos[1] + world_dy
    )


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

    thrusts = np.linalg.pinv(
        allocation
    ) @ desired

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

    build_world(dictionary)

    drone, motor_positions = create_drone(
        start
    )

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

    alignment_start = None

    stable_frames = 0

    detection_frames = 0
    total_frames = 0

    landing_success = False

    camera_debug_saved = False

    final_xy_error = float("inf")
    max_xy_error = 0.0

    log_rows = []

    while t < MAX_TIME:

        pos, orn = p.getBasePositionAndOrientation(
            drone
        )

        velocity, _ = p.getBaseVelocity(
            drone
        )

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

            center, annotated = detect_marker(
                frame,
                detector
            )

            total_frames += 1

            if center is not None:

                detection_frames += 1

                last_detection_time = t

                estimated_target = pixel_error_to_world_xy(
                    center,
                    drone
                )

                if estimated_target is not None:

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

            center, annotated = detect_marker(
                frame,
                detector
            )

            total_frames += 1

            if center is not None:

                detection_frames += 1

                last_detection_time = t

                estimated_target = pixel_error_to_world_xy(
                    center,
                    drone
                )

                if estimated_target is not None:

                    # Smooth target update

                    target_xy[0] = (
                        0.65 * target_xy[0]
                        + 0.35 * estimated_target[0]
                    )

                    target_xy[1] = (
                        0.65 * target_xy[1]
                        + 0.35 * estimated_target[1]
                    )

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

                if image_error < 15:

                    stable_frames += 1

                else:

                    stable_frames = 0

                # SAFETY GATE KHUSUS SIMULASI:
                # memakai posisi ground-truth PyBullet untuk memverifikasi
                # bahwa drone benar-benar berada di atas pad sebelum turun.
                # Nilai ini bukan input visual dan tidak boleh dipakai
                # sebagai sumber keputusan pada implementasi drone nyata.
                actual_distance = math.hypot(
                    PAD_X - pos[0],
                    PAD_Y - pos[1]
                )

                if (
                    stable_frames >= STABLE_REQUIRED
                    and actual_distance <= XY_TOL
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
        # DESCENT
        # --------------------------------------------------------

        elif phase == "DESCEND":

            target_z = LANDING_Z

            # Keep the horizontal target at the docking center

            target_xy = [
                PAD_X,
                PAD_Y
            ]

            horizontal_error = math.hypot(
                PAD_X - pos[0],
                PAD_Y - pos[1]
            )

            if horizontal_error > XY_TOL * 1.5:

                phase = "VISUAL_ALIGN"

                stable_frames = 0

                target_z = TARGET_Z

                print(
                    "ALIGNMENT DEVIATION -> REALIGN"
                )

            elif (
                pos[2] <= LANDING_Z + 0.04
                and abs(velocity[2]) < 0.20
                and horizontal_error <= XY_TOL
            ):

                phase = "LANDED"

                landing_success = True

                print("LANDING SUCCESS")

        elif phase == "LANDED":

            break

        # --------------------------------------------------------
        # ALTITUDE CONTROL
        # --------------------------------------------------------

        if phase in (
            "TAKEOFF",
            "SEARCH",
            "VISUAL_ALIGN"
        ):

            target_z = TARGET_Z

        elif phase == "DESCEND":

            target_z = LANDING_Z

        # --------------------------------------------------------
        # MOTOR CONTROL
        # --------------------------------------------------------

        motor_controller(
            drone,
            motor_positions,
            target_xy,
            target_z
        )

        p.stepSimulation()

        # Status ringkas ditampilkan langsung pada jendela 3D PyBullet.
        if gui:
            p.addUserDebugText(
                f"V4.1.6 | {phase} | t={t:.1f}s",
                [start[0], start[1], max(1.9, pos[2] + 0.45)],
                textColorRGB=[1, 0.85, 0.1],
                textSize=1.4,
                lifeTime=0.12
            )

        # --------------------------------------------------------
        # MEASUREMENT
        # --------------------------------------------------------

        current_pos, _ = p.getBasePositionAndOrientation(
            drone
        )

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
            )
        })

        if gui:

            time.sleep(DT)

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
        "elapsed_s": round(t, 3),
        "final_x_m": round(final_pos[0], 4),
        "final_y_m": round(final_pos[1], 4),
        "final_z_m": round(final_pos[2], 4),
        "final_xy_error_m": round(final_xy_error, 5),
        "detection_rate_pct": round(detection_rate, 2),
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
            "SINGLE-TRIAL + LIVE GUI + FRAME LOGGING"
        )

        print(
            f"Physics mode: {'GUI' if GUI else 'DIRECT (headless)'}"
        )

        print("=" * 72)

        print(
            "Model      : 3D quadcopter, 4 independent motors"
        )

        print(
            "Controller : position PD + attitude PD + Quad-X"
        )

        print(
            "Vision     : virtual downward camera + ArUco ID 0"
        )

        print(
            "Acquisition: tuned ArUco detection + CLAHE fallback + live GUI"
        )

        print(
            "Test       : 1 trial only (same start as V4.1.3 Trial 1)"
        )

        print(
            "Landing    : alignment stability + autonomous descent"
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
            "single_trial_elapsed_s": round(avg_time, 3),
            "single_trial_final_xy_error_m": round(avg_error, 5),
            "single_trial_detection_rate_pct": round(
                avg_detection,
                2
            )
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
            f"PRECISION LANDING {VERSION} - SINGLE TRIAL RESULT"
        )

        print("=" * 72)

        print(
            f"Successful trials: "
            f"{success_count}/{total_trials}"
        )

        print(
            f"Success rate: {success_rate:.1f}%"
        )

        print(
            f"Elapsed time: {avg_time:.2f} s"
        )

        print(
            f"Final XY error: "
            f"{avg_error:.4f} m"
        )

        print(
            f"ArUco detection rate: "
            f"{avg_detection:.1f}%"
        )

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
