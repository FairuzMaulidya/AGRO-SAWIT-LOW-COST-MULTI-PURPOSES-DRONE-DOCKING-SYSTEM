
"""
PRECISION LANDING V4.1.1
CAMERA + ARUCO VISUAL SERVOING

Based on V4.0.4:
- 3D rigid-body quadcopter
- Four independent motor thrusts
- Position PD + attitude PD controller
- Quad-X motor mixer
- Downward PyBullet virtual camera
- OpenCV ArUco ID 0 detection
- Geometric black/white marker (NO PyBullet textures)

Simulation only. Not a validated real-drone flight controller.
"""

import csv
import math
import time
from pathlib import Path

import cv2
import numpy as np
import pybullet as p
import pybullet_data


# ============================================================
# PARAMETERS
# ============================================================

DT = 1.0 / 240.0
GRAVITY = 9.81
MASS = 1.20
ARM_LENGTH = 0.23

INERTIA = np.array([0.025, 0.025, 0.045], dtype=float)

ROTOR_POSITIONS = np.array([
    [ ARM_LENGTH,  ARM_LENGTH, 0.0],
    [-ARM_LENGTH,  ARM_LENGTH, 0.0],
    [-ARM_LENGTH, -ARM_LENGTH, 0.0],
    [ ARM_LENGTH, -ARM_LENGTH, 0.0],
], dtype=float)

ROTOR_SPIN = np.array([1.0, -1.0, 1.0, -1.0], dtype=float)
YAW_TORQUE_RATIO = 0.018

STARTS = [
    [-2.0, -1.2, 0.25],
    [ 1.8, -1.4, 0.25],
    [-1.7,  1.3, 0.25],
]

PAD_TOP_Z = 0.16
DRONE_LANDING_CENTER_Z = 0.225
TARGET_Z = 1.50

# Position controller
POS_KP = np.array([2.0, 2.0, 4.0], dtype=float)
POS_KD = np.array([2.2, 2.2, 3.0], dtype=float)

MAX_XY_ACCEL = 2.5
MAX_Z_ACCEL = 2.5

# Attitude controller
ATT_KP = np.array([2.2, 2.2, 0.8], dtype=float)
ATT_KD = np.array([0.22, 0.22, 0.12], dtype=float)

MAX_TILT_RAD = math.radians(20.0)

MAX_THRUST_PER_ROTOR = 12.0
MIN_THRUST_PER_ROTOR = 0.0

# Landing conditions
XY_TOL = 0.13
Z_TOL = 0.08
SPEED_TOL = 0.30

ALIGN_STABLE_SECONDS = 0.80
HOVER_SECONDS = 0.8
TRIAL_TIMEOUT = 35.0

# Camera configuration
IMAGE_WIDTH = 320
IMAGE_HEIGHT = 240

CAMERA_FOV_DEG = 70.0
CAMERA_NEAR = 0.05
CAMERA_FAR = 8.0

CAMERA_UPDATE_EVERY = 4

# ArUco configuration
MARKER_ID = 0
MARKER_SIZE_M = 0.30
MARKER_PIXELS = 512

TRIAL_CSV = "precision_landing_v4_1_1_trials.csv"
SUMMARY_CSV = "precision_landing_v4_1_1_summary.csv"


# ============================================================
# UTILITIES
# ============================================================

def clamp(value, low, high):
    return max(low, min(high, value))


def wrap_angle(angle):
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def rotation_matrix(quaternion):
    return np.array(
        p.getMatrixFromQuaternion(quaternion),
        dtype=float
    ).reshape(3, 3)


def create_box(position, half_extents, rgba, mass=0.0):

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


# ============================================================
# ARUCO
# ============================================================

def get_aruco_api():

    if not hasattr(cv2, "aruco"):
        raise RuntimeError(
            "cv2.aruco tidak ditemukan. "
            "Install opencv-contrib-python."
        )

    aruco = cv2.aruco

    dictionary_id = aruco.DICT_4X4_50

    if hasattr(aruco, "getPredefinedDictionary"):
        dictionary = aruco.getPredefinedDictionary(
            dictionary_id
        )
    else:
        dictionary = aruco.Dictionary_get(
            dictionary_id
        )

    if hasattr(aruco, "DetectorParameters"):
        parameters = aruco.DetectorParameters()
    else:
        parameters = aruco.DetectorParameters_create()

    return aruco, dictionary, parameters


def make_marker_bitmap():

    """
    Membuat marker ArUco ID 0 dalam bentuk bitmap.
    Bitmap ini kemudian diterjemahkan menjadi geometri.
    Tidak menggunakan loadTexture PyBullet.
    """

    aruco, dictionary, _ = get_aruco_api()

    if hasattr(aruco, "generateImageMarker"):

        marker = aruco.generateImageMarker(
            dictionary,
            MARKER_ID,
            MARKER_PIXELS,
            borderBits=1
        )

    else:

        marker = np.zeros(
            (MARKER_PIXELS, MARKER_PIXELS),
            dtype=np.uint8
        )

        aruco.drawMarker(
            dictionary,
            MARKER_ID,
            MARKER_PIXELS,
            marker,
            1
        )

    return marker


class ArucoCamera:

    def __init__(self):

        self.aruco, self.dictionary, self.parameters = (
            get_aruco_api()
        )

        self.fx = (
            (IMAGE_WIDTH / 2.0) /
            math.tan(math.radians(CAMERA_FOV_DEG) / 2.0)
        )

        self.fy = self.fx

        self.cx = IMAGE_WIDTH / 2.0
        self.cy = IMAGE_HEIGHT / 2.0

        self.last_seen = False
        self.last_center = None

        self.last_relative = np.zeros(
            2,
            dtype=float
        )

        self.detect_count = 0
        self.frame_count = 0

    def detect(self, drone_position, quaternion):

        rot = rotation_matrix(quaternion)

        body_x = rot[:, 0]
        body_y = rot[:, 1]
        body_z = rot[:, 2]

        eye = np.array(
            drone_position,
            dtype=float
        )

        target = eye - body_z
        up = body_y

        view = p.computeViewMatrix(
            cameraEyePosition=eye.tolist(),
            cameraTargetPosition=target.tolist(),
            cameraUpVector=up.tolist()
        )

        projection = p.computeProjectionMatrixFOV(
            fov=CAMERA_FOV_DEG,
            aspect=IMAGE_WIDTH / IMAGE_HEIGHT,
            nearVal=CAMERA_NEAR,
            farVal=CAMERA_FAR
        )

        image = p.getCameraImage(
            IMAGE_WIDTH,
            IMAGE_HEIGHT,
            viewMatrix=view,
            projectionMatrix=projection,
            renderer=p.ER_TINY_RENDERER,
            flags=p.ER_NO_SEGMENTATION_MASK
        )

        rgba = np.reshape(
            image[2],
            (IMAGE_HEIGHT, IMAGE_WIDTH, 4)
        )

        gray = cv2.cvtColor(
            rgba[:, :, :3],
            cv2.COLOR_RGB2GRAY
        )

        # Support OpenCV new and old ArUco APIs.
        if hasattr(self.aruco, "ArucoDetector"):

            detector = self.aruco.ArucoDetector(
                self.dictionary,
                self.parameters
            )

            corners, ids, _ = detector.detectMarkers(gray)

        else:

            corners, ids, _ = self.aruco.detectMarkers(
                gray,
                self.dictionary,
                parameters=self.parameters
            )

        self.frame_count += 1

        self.last_seen = False
        self.last_center = None

        if ids is not None and len(ids) > 0:

            ids_flat = ids.flatten().tolist()

            if MARKER_ID in ids_flat:

                index = ids_flat.index(MARKER_ID)

                pts = corners[index][0]

                u = float(np.mean(pts[:, 0]))
                v = float(np.mean(pts[:, 1]))

                altitude = max(
                    float(drone_position[2]) - PAD_TOP_Z,
                    0.10
                )

                rel_x_camera = (
                    (u - self.cx) * altitude / self.fx
                )

                rel_y_camera = (
                    (self.cy - v) * altitude / self.fy
                )

                relative_world = (
                    body_x[:2] * rel_x_camera
                    +
                    body_y[:2] * rel_y_camera
                )

                self.last_relative = (
                    relative_world.astype(float)
                )

                self.last_center = (u, v)
                self.last_seen = True

                self.detect_count += 1

        return (
            self.last_seen,
            self.last_relative.copy(),
            gray
        )


# ============================================================
# ENVIRONMENT
# ============================================================

def create_landing_pad():

    # Main landing platform
    create_box(
        [0.0, 0.0, PAD_TOP_Z / 2.0],
        [0.65, 0.65, PAD_TOP_Z / 2.0],
        [0.16, 0.40, 0.22, 1.0]
    )

    # White backing behind the marker
    backing_size = MARKER_SIZE_M + 0.06

    backing_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[
            backing_size / 2.0,
            backing_size / 2.0,
            0.0015
        ],
        rgbaColor=[1.0, 1.0, 1.0, 1.0]
    )

    p.createMultiBody(
        baseMass=0,
        baseCollisionShapeIndex=-1,
        baseVisualShapeIndex=backing_visual,
        basePosition=[
            0.0,
            0.0,
            PAD_TOP_Z + 0.0015
        ]
    )

    # ArUco marker bitmap
    marker = make_marker_bitmap()

    # DICT_4X4_50:
    # 4x4 payload + 1-cell border on each side = 6x6
    grid_size = 6

    cell = MARKER_SIZE_M / grid_size

    black_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[
            cell * 0.485,
            cell * 0.485,
            0.0015
        ],
        rgbaColor=[0.0, 0.0, 0.0, 1.0]
    )

    for row in range(grid_size):

        for col in range(grid_size):

            px = int(
                (col + 0.5) *
                MARKER_PIXELS /
                grid_size
            )

            py = int(
                (row + 0.5) *
                MARKER_PIXELS /
                grid_size
            )

            if marker[py, px] < 128:

                x = (
                    col - (grid_size - 1) / 2.0
                ) * cell

                y = (
                    (grid_size - 1) / 2.0 - row
                ) * cell

                p.createMultiBody(
                    baseMass=0,
                    baseCollisionShapeIndex=-1,
                    baseVisualShapeIndex=black_visual,
                    basePosition=[
                        x,
                        y,
                        PAD_TOP_Z + 0.0045
                    ]
                )

    p.addUserDebugText(
        "ARUCO LANDING PAD - ID 0",
        [0.0, -0.85, 0.25],
        textColorRGB=[0.05, 0.25, 0.08],
        textSize=1.2
    )


def create_quadcopter(start_position):

    body_collision = p.createCollisionShape(
        p.GEOM_BOX,
        halfExtents=[0.15, 0.12, 0.045]
    )

    body_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[0.15, 0.12, 0.045],
        rgbaColor=[0.12, 0.22, 0.36, 1.0]
    )

    rotor_visual = p.createVisualShape(
        p.GEOM_CYLINDER,
        radius=0.105,
        length=0.018,
        rgbaColor=[0.10, 0.10, 0.10, 0.9]
    )

    arm_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[
            ARM_LENGTH * 0.72,
            0.018,
            0.014
        ],
        rgbaColor=[0.72, 0.75, 0.80, 1.0]
    )

    link_positions = [
        [ ARM_LENGTH,  ARM_LENGTH, 0.015],
        [-ARM_LENGTH,  ARM_LENGTH, 0.015],
        [-ARM_LENGTH, -ARM_LENGTH, 0.015],
        [ ARM_LENGTH, -ARM_LENGTH, 0.015],
        [0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0]
    ]

    link_visuals = (
        [rotor_visual] * 4
        +
        [arm_visual] * 2
    )

    drone = p.createMultiBody(
        baseMass=MASS,
        baseCollisionShapeIndex=body_collision,
        baseVisualShapeIndex=body_visual,

        basePosition=start_position,

        linkMasses=[0.0] * 6,
        linkCollisionShapeIndices=[-1] * 6,
        linkVisualShapeIndices=link_visuals,

        linkPositions=link_positions,
        linkOrientations=[[0, 0, 0, 1]] * 6,

        linkInertialFramePositions=[[0, 0, 0]] * 6,
        linkInertialFrameOrientations=[[0, 0, 0, 1]] * 6,

        linkParentIndices=[0] * 6,
        linkJointTypes=[p.JOINT_FIXED] * 6,
        linkJointAxis=[[0, 0, 1]] * 6
    )

    p.changeDynamics(
        drone,
        -1,
        mass=MASS,
        localInertiaDiagonal=INERTIA.tolist(),
        lateralFriction=0.65,
        linearDamping=0.015,
        angularDamping=0.015,
        restitution=0.0
    )

    return drone


# ============================================================
# FLIGHT CONTROL
# ============================================================

def desired_attitude_from_acceleration(acc_world):

    thrust_vector = np.array(
        [
            acc_world[0],
            acc_world[1],
            GRAVITY + acc_world[2]
        ],
        dtype=float
    )

    norm = max(
        float(np.linalg.norm(thrust_vector)),
        1e-6
    )

    z_axis = thrust_vector / norm

    roll = math.asin(
        clamp(-z_axis[1], -1.0, 1.0)
    )

    pitch = math.atan2(
        z_axis[0],
        z_axis[2]
    )

    roll = clamp(
        roll,
        -MAX_TILT_RAD,
        MAX_TILT_RAD
    )

    pitch = clamp(
        pitch,
        -MAX_TILT_RAD,
        MAX_TILT_RAD
    )

    return (
        roll,
        pitch,
        0.0,
        MASS * norm
    )


def allocate_motor_thrusts(collective, torque_body):

    allocation = np.zeros(
        (4, 4),
        dtype=float
    )

    for i, (x, y, _) in enumerate(ROTOR_POSITIONS):

        allocation[0, i] = 1.0
        allocation[1, i] = y
        allocation[2, i] = -x

        allocation[3, i] = (
            -ROTOR_SPIN[i] *
            YAW_TORQUE_RATIO
        )

    if np.linalg.matrix_rank(allocation) < 4:
        raise ValueError("Mixer matrix singular.")

    desired = np.array(
        [
            collective,
            torque_body[0],
            torque_body[1],
            torque_body[2]
        ],
        dtype=float
    )

    return np.clip(
        np.linalg.solve(allocation, desired),
        MIN_THRUST_PER_ROTOR,
        MAX_THRUST_PER_ROTOR
    )


def apply_motor_forces(drone, quaternion, thrusts):

    rot = rotation_matrix(quaternion)

    body_z_world = rot[:, 2]

    base_position = np.array(
        p.getBasePositionAndOrientation(drone)[0],
        dtype=float
    )

    for i, body_position in enumerate(ROTOR_POSITIONS):

        rotor_world_position = (
            base_position
            +
            rot @ body_position
        )

        p.applyExternalForce(
            drone,
            -1,
            (
                body_z_world *
                float(thrusts[i])
            ).tolist(),
            rotor_world_position.tolist(),
            p.WORLD_FRAME
        )

        reaction = (
            -ROTOR_SPIN[i] *
            YAW_TORQUE_RATIO *
            float(thrusts[i])
        )

        p.applyExternalTorque(
            drone,
            -1,
            (body_z_world * reaction).tolist(),
            p.WORLD_FRAME
        )


def controller_step(drone, target_position):

    position, quaternion = (
        p.getBasePositionAndOrientation(drone)
    )

    linear_velocity, angular_velocity = (
        p.getBaseVelocity(drone)
    )

    position = np.array(
        position,
        dtype=float
    )

    velocity = np.array(
        linear_velocity,
        dtype=float
    )

    omega_world = np.array(
        angular_velocity,
        dtype=float
    )

    error = target_position - position

    desired_acc = (
        POS_KP * error
        -
        POS_KD * velocity
    )

    desired_acc[:2] = np.clip(
        desired_acc[:2],
        -MAX_XY_ACCEL,
        MAX_XY_ACCEL
    )

    desired_acc[2] = clamp(
        desired_acc[2],
        -MAX_Z_ACCEL,
        MAX_Z_ACCEL
    )

    (
        roll_des,
        pitch_des,
        yaw_des,
        collective
    ) = desired_attitude_from_acceleration(
        desired_acc
    )

    current_euler = np.array(
        p.getEulerFromQuaternion(quaternion)
    )

    desired_euler = np.array(
        [roll_des, pitch_des, yaw_des]
    )

    angle_error = np.array([
        wrap_angle(
            desired_euler[i] - current_euler[i]
        )
        for i in range(3)
    ])

    omega_body = (
        rotation_matrix(quaternion).T
        @ omega_world
    )

    torque_body = (
        ATT_KP * angle_error
        -
        ATT_KD * omega_body
    )

    torque_body = np.clip(
        torque_body,
        [-0.45, -0.45, -0.12],
        [0.45, 0.45, 0.12]
    )

    motors = allocate_motor_thrusts(
        collective,
        torque_body
    )

    apply_motor_forces(
        drone,
        quaternion,
        motors
    )

    return position, velocity, error, motors


# ============================================================
# TRIAL
# ============================================================

def run_trial(trial_number, start_position):

    p.resetSimulation()

    p.setAdditionalSearchPath(
        pybullet_data.getDataPath()
    )

    print(
        f"[INIT] Trial {trial_number}: "
        "building geometric ArUco marker...",
        flush=True
    )

    p.setGravity(
        0,
        0,
        -GRAVITY
    )

    p.setTimeStep(DT)
    p.setRealTimeSimulation(0)

    p.loadURDF("plane.urdf")

    create_landing_pad()

    drone = create_quadcopter(
        start_position
    )

    camera = ArucoCamera()

    p.resetDebugVisualizerCamera(
        cameraDistance=5.5,
        cameraYaw=42,
        cameraPitch=-25,
        cameraTargetPosition=[0.0, 0.0, 0.8]
    )

    sim_time = 0.0

    stage = "TAKEOFF"
    stage_start = 0.0

    stable_time = 0.0
    hover_start = None

    target_estimate = np.array(
        [
            start_position[0],
            start_position[1],
            TARGET_Z
        ],
        dtype=float
    )

    last_gray = None
    last_seen = False

    last_relative = np.zeros(
        2,
        dtype=float
    )

    rows = []

    last_print = -1.0

    landed = False
    final_status = "TIMEOUT"

    max_xy_error = 0.0
    alignment_time = ""

    detect_frames = 0
    total_camera_frames = 0

    print(
        f"\n--- TRIAL {trial_number}/{len(STARTS)} "
        f"| start={start_position[:2]} ---",
        flush=True
    )

    while sim_time < TRIAL_TIMEOUT:

        position, quaternion = (
            p.getBasePositionAndOrientation(drone)
        )

        # Camera update
        if int(sim_time / DT) % CAMERA_UPDATE_EVERY == 0:

            last_seen, last_relative, last_gray = (
                camera.detect(
                    position,
                    quaternion
                )
            )

            total_camera_frames += 1

            if last_seen:

                detect_frames += 1

                target_xy = (
                    np.array(position[:2], dtype=float)
                    +
                    last_relative
                )

                target_estimate = np.array(
                    [
                        target_xy[0],
                        target_xy[1],
                        TARGET_Z
                    ],
                    dtype=float
                )

        # Mission state machine
        if stage == "TAKEOFF":

            control_target = np.array(
                [
                    start_position[0],
                    start_position[1],
                    TARGET_Z
                ],
                dtype=float
            )

        elif stage in ("ALIGN", "HOVER"):

            control_target = target_estimate.copy()

        elif stage == "DESCEND":

            control_target = np.array(
                [
                    target_estimate[0],
                    target_estimate[1],
                    DRONE_LANDING_CENTER_Z
                ],
                dtype=float
            )

        else:

            control_target = target_estimate.copy()

        position, velocity, _, motors = (
            controller_step(
                drone,
                control_target
            )
        )

        p.stepSimulation()

        sim_time += DT

        position, quaternion = (
            p.getBasePositionAndOrientation(drone)
        )

        position = np.array(
            position,
            dtype=float
        )

        velocity = np.array(
            p.getBaseVelocity(drone)[0],
            dtype=float
        )

        xy_error = float(
            np.linalg.norm(
                target_estimate[:2] -
                position[:2]
            )
        )

        max_xy_error = max(
            max_xy_error,
            xy_error
        )

        euler = p.getEulerFromQuaternion(
            quaternion
        )

        tilt = math.degrees(
            max(
                abs(euler[0]),
                abs(euler[1])
            )
        )

        rows.append([
            trial_number,
            sim_time,
            stage,
            *position.tolist(),
            target_estimate[0],
            target_estimate[1],
            xy_error,
            int(last_seen),
            last_relative[0],
            last_relative[1],
            tilt,
            *motors.tolist()
        ])

        # Progress display
        if sim_time - last_print >= 1.0:

            print(
                f"[T{trial_number} {sim_time:5.1f}s] "
                f"{stage:8s} "
                f"pos=({position[0]:+.2f},"
                f"{position[1]:+.2f},"
                f"{position[2]:.2f}) "
                f"| vision={'FOUND' if last_seen else 'LOST'} "
                f"| XY={xy_error:.3f}m "
                f"| tilt={tilt:.1f}deg",
                flush=True
            )

            last_print = sim_time

        # TAKEOFF -> ALIGN
        if (
            stage == "TAKEOFF"
            and position[2] >= 1.35
        ):

            stage = "ALIGN"
            stage_start = sim_time
            stable_time = 0.0

            print(
                f"[T{trial_number} {sim_time:.2f}s] "
                "ALIGN - visual target tracking",
                flush=True
            )

        # ALIGN -> HOVER
        elif stage == "ALIGN":

            if (
                last_seen
                and xy_error <= XY_TOL
                and abs(position[2] - TARGET_Z) <= Z_TOL
            ):

                stable_time += DT

            else:

                stable_time = 0.0

            if stable_time >= ALIGN_STABLE_SECONDS:

                stage = "HOVER"
                stage_start = sim_time
                hover_start = sim_time

                alignment_time = round(
                    sim_time,
                    3
                )

                print(
                    f"[T{trial_number} {sim_time:.2f}s] "
                    "ALIGNMENT LOCKED",
                    flush=True
                )

        # HOVER -> DESCEND
        elif (
            stage == "HOVER"
            and sim_time - stage_start >= HOVER_SECONDS
        ):

            stage = "DESCEND"
            stage_start = sim_time

            print(
                f"[T{trial_number} {sim_time:.2f}s] "
                "DESCEND",
                flush=True
            )

        # DESCEND -> LAND
        elif stage == "DESCEND":

            if (
                last_seen
                and xy_error <= XY_TOL
                and position[2] <= (
                    DRONE_LANDING_CENTER_Z + 0.035
                )
                and np.linalg.norm(velocity) <= SPEED_TOL
            ):

                landed = True
                final_status = "SUCCESS"

                print(
                    f"[T{trial_number} {sim_time:.2f}s] "
                    "LANDING SUCCESS",
                    flush=True
                )

                break

        # Unexpected ground contact
        if position[2] < 0.05:

            final_status = "CRASH/CONTACT"

            print(
                f"[T{trial_number} {sim_time:.2f}s] "
                "Unexpected ground contact.",
                flush=True
            )

            break

        time.sleep(DT * 0.35)

    final_position = np.array(
        p.getBasePositionAndOrientation(drone)[0]
    )

    final_error = float(
        np.linalg.norm(
            target_estimate[:2] -
            final_position[:2]
        )
    )

    detection_rate = (
        100.0 * detect_frames / total_camera_frames
        if total_camera_frames
        else 0.0
    )

    result = {
        "trial": trial_number,
        "status": final_status,
        "simulation_time_s": round(sim_time, 3),
        "final_x_m": round(float(final_position[0]), 4),
        "final_y_m": round(float(final_position[1]), 4),
        "final_z_m": round(float(final_position[2]), 4),
        "final_xy_error_m": round(final_error, 4),
        "max_xy_error_m": round(max_xy_error, 4),
        "aruco_detection_rate_pct": round(detection_rate, 2),
        "alignment_time_s": alignment_time
    }

    print(
        f"TRIAL {trial_number} RESULT: {final_status} | "
        f"final XY={final_error:.3f}m | "
        f"ArUco detection={detection_rate:.1f}% | "
        f"alignment={alignment_time}s",
        flush=True
    )

    return rows, result


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 76, flush=True)

    print(
        "PRECISION LANDING V4.1.1 - "
        "CAMERA & ARUCO (NO TEXTURES)",
        flush=True
    )

    print("=" * 76, flush=True)

    print(
        "Model      : 3D rigid-body quadcopter, four independent motors",
        flush=True
    )

    print(
        "Controller : Position PD + attitude PD + quad-X mixer",
        flush=True
    )

    print(
        "Vision     : PyBullet downward camera + OpenCV ArUco ID 0",
        flush=True
    )

    print(
        "Mission    : TAKEOFF -> CAMERA ALIGN -> HOVER -> DESCEND -> LAND",
        flush=True
    )

    print(
        "Rendering  : black/white geometry tiles; no texture upload.",
        flush=True
    )

    print(
        "Important  : camera-based simulation; not physical hardware.",
        flush=True
    )

    print(
        "[INIT] Connecting to PyBullet GUI...",
        flush=True
    )

    physics_client = p.connect(p.GUI)

    if physics_client < 0:

        raise RuntimeError(
            "PyBullet GUI connection failed."
        )

    try:

        print(
            "[INIT] PyBullet GUI connected.",
            flush=True
        )

        p.setAdditionalSearchPath(
            pybullet_data.getDataPath()
        )

        all_rows = []
        summaries = []

        for trial_number, start in enumerate(
            STARTS,
            start=1
        ):

            print(
                f"[INIT] Starting trial "
                f"{trial_number}/{len(STARTS)}",
                flush=True
            )

            trial_rows, result = run_trial(
                trial_number,
                start
            )

            all_rows.extend(trial_rows)
            summaries.append(result)

        # Save detailed trial data
        trial_path = (
            Path.cwd() / TRIAL_CSV
        )

        with trial_path.open(
            "w",
            newline=""
        ) as f:

            writer = csv.writer(f)

            writer.writerow([
                "trial",
                "time_s",
                "stage",
                "x_m",
                "y_m",
                "z_m",
                "estimated_target_x_m",
                "estimated_target_y_m",
                "xy_error_m",
                "aruco_detected",
                "relative_x_m",
                "relative_y_m",
                "tilt_deg",
                "motor1_N",
                "motor2_N",
                "motor3_N",
                "motor4_N"
            ])

            writer.writerows(all_rows)

        # Save summary
        summary_path = (
            Path.cwd() / SUMMARY_CSV
        )

        with summary_path.open(
            "w",
            newline=""
        ) as f:

            writer = csv.DictWriter(
                f,
                fieldnames=list(summaries[0].keys())
            )

            writer.writeheader()
            writer.writerows(summaries)

        success = sum(
            item["status"] == "SUCCESS"
            for item in summaries
        )

        mean_detection = float(
            np.mean([
                item["aruco_detection_rate_pct"]
                for item in summaries
            ])
        )

        mean_final_error = float(
            np.mean([
                item["final_xy_error_m"]
                for item in summaries
            ])
        )

        print("\n" + "=" * 76, flush=True)

        print(
            "V4.1.1 TEST SUMMARY",
            flush=True
        )

        print("=" * 76, flush=True)

        print(
            f"Successful landing : {success}/{len(summaries)}",
            flush=True
        )

        print(
            f"Success rate       : "
            f"{100.0 * success / len(summaries):.1f}%",
            flush=True
        )

        print(
            f"Mean ArUco detect  : "
            f"{mean_detection:.1f}%",
            flush=True
        )

        print(
            f"Mean final XY error: "
            f"{mean_final_error:.4f} m",
            flush=True
        )

        print(
            f"Trial CSV          : {trial_path}",
            flush=True
        )

        print(
            f"Summary CSV        : {summary_path}",
            flush=True
        )

        print(
            "Tutup jendela PyBullet untuk mengakhiri program.",
            flush=True
        )

        while p.isConnected():
            time.sleep(0.2)

    finally:

        if p.isConnected():
            p.disconnect()


if __name__ == "__main__":
    main()
