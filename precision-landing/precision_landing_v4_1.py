"""
PRECISION LANDING V4.1 - CAMERA + ARUCO VISUAL SERVOING
Based on the working V4.0.4 rigid-body quadcopter model.

V4.1 additions:
- Downward-facing simulated camera using PyBullet getCameraImage.
- Real DICT_4X4_50 ArUco marker ID 0 rendered as a texture on the landing pad.
- OpenCV marker detection (supports old and new OpenCV ArUco APIs).
- Camera-image lateral offset estimate feeds the existing position/attitude PD controller.
- CSV log includes marker visibility and camera-derived target estimate.

Scope:
This is a simplified simulation. It is not a validated real-drone flight controller.
No physical webcam, flight controller, ESC dynamics, propeller aerodynamics,
or fuzzy controller is included.
"""

import csv
import math
import time
from pathlib import Path

import cv2
import numpy as np
import pybullet as p
import pybullet_data


# ------------------------------ PARAMETERS ------------------------------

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

POS_KP = np.array([2.0, 2.0, 4.0], dtype=float)
POS_KD = np.array([2.2, 2.2, 3.0], dtype=float)
MAX_XY_ACCEL = 2.5
MAX_Z_ACCEL = 2.5
ATT_KP = np.array([2.2, 2.2, 0.8], dtype=float)
ATT_KD = np.array([0.22, 0.22, 0.12], dtype=float)
MAX_TILT_RAD = math.radians(20.0)
MAX_THRUST_PER_ROTOR = 12.0
MIN_THRUST_PER_ROTOR = 0.0

XY_TOL = 0.13
Z_TOL = 0.08
SPEED_TOL = 0.30
ALIGN_STABLE_SECONDS = 0.80
HOVER_SECONDS = 0.8
TRIAL_TIMEOUT = 35.0

# Camera model. Camera is mounted downward and aligned with the drone body.
IMAGE_WIDTH = 320
IMAGE_HEIGHT = 240
CAMERA_FOV_DEG = 70.0
CAMERA_NEAR = 0.05
CAMERA_FAR = 8.0
CAMERA_UPDATE_EVERY = 4  # 60 Hz camera update in a 240 Hz physics loop
MARKER_ID = 0
MARKER_SIZE_M = 0.30
MARKER_PIXELS = 512

TRIAL_CSV = "precision_landing_v4_1_trials.csv"
SUMMARY_CSV = "precision_landing_v4_1_summary.csv"


# ------------------------------ UTILITIES ------------------------------

def clamp(value, low, high):
    return max(low, min(high, value))


def wrap_angle(angle):
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def rotation_matrix(quaternion):
    return np.array(p.getMatrixFromQuaternion(quaternion), dtype=float).reshape(3, 3)


def create_box(position, half_extents, rgba, mass=0.0, texture_id=-1):
    visual_kwargs = {
        "shapeType": p.GEOM_BOX,
        "halfExtents": half_extents,
        "rgbaColor": rgba,
    }
    if texture_id >= 0:
        visual_kwargs["textureUniqueId"] = texture_id
    collision = p.createCollisionShape(p.GEOM_BOX, halfExtents=half_extents)
    visual = p.createVisualShape(**visual_kwargs)
    return p.createMultiBody(
        baseMass=mass,
        baseCollisionShapeIndex=collision,
        baseVisualShapeIndex=visual,
        basePosition=position,
    )


# ------------------------------ ARUCO ------------------------------

def get_aruco_api():
    if not hasattr(cv2, "aruco"):
        raise RuntimeError(
            "Modul cv2.aruco tidak ditemukan. Install opencv-contrib-python."
        )
    aruco = cv2.aruco
    dictionary_id = aruco.DICT_4X4_50
    dictionary = (
        aruco.getPredefinedDictionary(dictionary_id)
        if hasattr(aruco, "getPredefinedDictionary")
        else aruco.Dictionary_get(dictionary_id)
    )
    if hasattr(aruco, "DetectorParameters"):
        parameters = aruco.DetectorParameters()
    else:
        parameters = aruco.DetectorParameters_create()
    return aruco, dictionary, parameters


def make_marker_texture():
    aruco, dictionary, _ = get_aruco_api()
    if hasattr(aruco, "generateImageMarker"):
        marker = aruco.generateImageMarker(dictionary, MARKER_ID, MARKER_PIXELS)
    else:
        marker = np.zeros((MARKER_PIXELS, MARKER_PIXELS), dtype=np.uint8)
        aruco.drawMarker(dictionary, MARKER_ID, MARKER_PIXELS, marker, 1)

    # Add a small white border around the marker for clean texture edges.
    marker = cv2.copyMakeBorder(
        marker, 32, 32, 32, 32, cv2.BORDER_CONSTANT, value=255
    )
    marker_path = Path.cwd() / "precision_landing_v4_1_aruco.png"
    if not cv2.imwrite(str(marker_path), marker):
        raise RuntimeError("Gagal menyimpan tekstur ArUco.")
    texture_id = p.loadTexture(str(marker_path))
    if texture_id < 0:
        raise RuntimeError("PyBullet gagal memuat tekstur ArUco.")
    return texture_id, marker_path


class ArucoCamera:
    def __init__(self):
        self.aruco, self.dictionary, self.parameters = get_aruco_api()
        self.fx = (IMAGE_WIDTH / 2.0) / math.tan(
            math.radians(CAMERA_FOV_DEG) / 2.0
        )
        self.fy = self.fx
        self.cx = IMAGE_WIDTH / 2.0
        self.cy = IMAGE_HEIGHT / 2.0
        self.last_seen = False
        self.last_center = None
        self.last_relative = np.zeros(2, dtype=float)
        self.detect_count = 0
        self.frame_count = 0

    def detect(self, drone_position, quaternion):
        rot = rotation_matrix(quaternion)
        body_x = rot[:, 0]
        body_y = rot[:, 1]
        body_z = rot[:, 2]

        eye = np.array(drone_position, dtype=float)
        target = eye - body_z
        up = body_y

        view = p.computeViewMatrix(
            cameraEyePosition=eye.tolist(),
            cameraTargetPosition=target.tolist(),
            cameraUpVector=up.tolist(),
        )
        projection = p.computeProjectionMatrixFOV(
            fov=CAMERA_FOV_DEG,
            aspect=IMAGE_WIDTH / IMAGE_HEIGHT,
            nearVal=CAMERA_NEAR,
            farVal=CAMERA_FAR,
        )
        image = p.getCameraImage(
            IMAGE_WIDTH,
            IMAGE_HEIGHT,
            viewMatrix=view,
            projectionMatrix=projection,
            renderer=p.ER_TINY_RENDERER,
            flags=p.ER_NO_SEGMENTATION_MASK,
        )
        rgba = np.reshape(image[2], (IMAGE_HEIGHT, IMAGE_WIDTH, 4))
        gray = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2GRAY)

        if hasattr(self.aruco, "ArucoDetector"):
            detector = self.aruco.ArucoDetector(self.dictionary, self.parameters)
            corners, ids, _ = detector.detectMarkers(gray)
        else:
            corners, ids, _ = self.aruco.detectMarkers(
                gray, self.dictionary, parameters=self.parameters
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

                # Pinhole approximation: target offset on the ground plane.
                # Image-right corresponds to body +X; image-up corresponds to body +Y.
                altitude = max(float(drone_position[2]) - PAD_TOP_Z, 0.10)
                rel_x_camera = (u - self.cx) * altitude / self.fx
                rel_y_camera = (self.cy - v) * altitude / self.fy

                # Convert camera/body horizontal offsets to world coordinates.
                relative_world = body_x[:2] * rel_x_camera + body_y[:2] * rel_y_camera
                self.last_relative = relative_world.astype(float)
                self.last_center = (u, v)
                self.last_seen = True
                self.detect_count += 1

        return self.last_seen, self.last_relative.copy(), gray


# ------------------------------ ENVIRONMENT ------------------------------

def create_landing_pad(texture_id):
    create_box(
        [0.0, 0.0, PAD_TOP_Z / 2.0],
        [0.65, 0.65, PAD_TOP_Z / 2.0],
        [0.16, 0.40, 0.22, 1.0],
    )
    # Marker is a textured square on the top surface of the pad.
    marker_half = MARKER_SIZE_M / 2.0
    marker_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[marker_half, marker_half, 0.002],
        rgbaColor=[1, 1, 1, 1],
        textureUniqueId=texture_id,
    )
    marker_collision = p.createCollisionShape(
        p.GEOM_BOX, halfExtents=[marker_half, marker_half, 0.002]
    )
    p.createMultiBody(
        baseMass=0,
        baseCollisionShapeIndex=marker_collision,
        baseVisualShapeIndex=marker_visual,
        basePosition=[0.0, 0.0, PAD_TOP_Z + 0.002],
    )
    p.addUserDebugText(
        "ARUCO LANDING PAD - ID 0",
        [0.0, -0.85, 0.25],
        textColorRGB=[0.05, 0.25, 0.08],
        textSize=1.2,
    )


def create_quadcopter(start_position):
    body_collision = p.createCollisionShape(
        p.GEOM_BOX, halfExtents=[0.15, 0.12, 0.045]
    )
    body_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[0.15, 0.12, 0.045],
        rgbaColor=[0.12, 0.22, 0.36, 1.0],
    )
    rotor_visual = p.createVisualShape(
        p.GEOM_CYLINDER,
        radius=0.105,
        length=0.018,
        rgbaColor=[0.10, 0.10, 0.10, 0.9],
    )
    arm_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[ARM_LENGTH * 0.72, 0.018, 0.014],
        rgbaColor=[0.72, 0.75, 0.80, 1.0],
    )
    link_positions = [
        [ ARM_LENGTH,  ARM_LENGTH, 0.015],
        [-ARM_LENGTH,  ARM_LENGTH, 0.015],
        [-ARM_LENGTH, -ARM_LENGTH, 0.015],
        [ ARM_LENGTH, -ARM_LENGTH, 0.015],
        [0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0],
    ]
    link_visuals = [rotor_visual] * 4 + [arm_visual] * 2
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
        linkJointAxis=[[0, 0, 1]] * 6,
    )
    p.changeDynamics(
        drone, -1,
        mass=MASS,
        localInertiaDiagonal=INERTIA.tolist(),
        lateralFriction=0.65,
        linearDamping=0.015,
        angularDamping=0.015,
        restitution=0.0,
    )
    return drone


# ------------------------------ FLIGHT CONTROL ------------------------------

def desired_attitude_from_acceleration(acc_world):
    thrust_vector = np.array(
        [acc_world[0], acc_world[1], GRAVITY + acc_world[2]], dtype=float
    )
    norm = max(float(np.linalg.norm(thrust_vector)), 1e-6)
    z_axis = thrust_vector / norm
    roll = math.asin(clamp(-z_axis[1], -1.0, 1.0))
    pitch = math.atan2(z_axis[0], z_axis[2])
    roll = clamp(roll, -MAX_TILT_RAD, MAX_TILT_RAD)
    pitch = clamp(pitch, -MAX_TILT_RAD, MAX_TILT_RAD)
    return roll, pitch, 0.0, MASS * norm


def allocate_motor_thrusts(collective, torque_body):
    allocation = np.zeros((4, 4), dtype=float)
    for i, (x, y, _) in enumerate(ROTOR_POSITIONS):
        allocation[0, i] = 1.0
        allocation[1, i] = y
        allocation[2, i] = -x
        allocation[3, i] = -ROTOR_SPIN[i] * YAW_TORQUE_RATIO
    if np.linalg.matrix_rank(allocation) < 4:
        raise ValueError("Mixer matrix singular.")
    desired = np.array(
        [collective, torque_body[0], torque_body[1], torque_body[2]],
        dtype=float,
    )
    return np.clip(
        np.linalg.solve(allocation, desired),
        MIN_THRUST_PER_ROTOR,
        MAX_THRUST_PER_ROTOR,
    )


def apply_motor_forces(drone, quaternion, thrusts):
    rot = rotation_matrix(quaternion)
    body_z_world = rot[:, 2]
    base_position = np.array(
        p.getBasePositionAndOrientation(drone)[0], dtype=float
    )
    for i, body_position in enumerate(ROTOR_POSITIONS):
        rotor_world_position = base_position + rot @ body_position
        p.applyExternalForce(
            drone, -1, (body_z_world * float(thrusts[i])).tolist(),
            rotor_world_position.tolist(), p.WORLD_FRAME,
        )
        reaction = -ROTOR_SPIN[i] * YAW_TORQUE_RATIO * float(thrusts[i])
        p.applyExternalTorque(
            drone, -1, (body_z_world * reaction).tolist(), p.WORLD_FRAME
        )


def controller_step(drone, target_position):
    position, quaternion = p.getBasePositionAndOrientation(drone)
    linear_velocity, angular_velocity = p.getBaseVelocity(drone)
    position = np.array(position, dtype=float)
    velocity = np.array(linear_velocity, dtype=float)
    omega_world = np.array(angular_velocity, dtype=float)

    error = target_position - position
    desired_acc = POS_KP * error - POS_KD * velocity
    desired_acc[:2] = np.clip(desired_acc[:2], -MAX_XY_ACCEL, MAX_XY_ACCEL)
    desired_acc[2] = clamp(desired_acc[2], -MAX_Z_ACCEL, MAX_Z_ACCEL)

    roll_des, pitch_des, yaw_des, collective = desired_attitude_from_acceleration(
        desired_acc
    )
    current_euler = np.array(p.getEulerFromQuaternion(quaternion))
    desired_euler = np.array([roll_des, pitch_des, yaw_des])
    angle_error = np.array([
        wrap_angle(desired_euler[i] - current_euler[i]) for i in range(3)
    ])
    omega_body = rotation_matrix(quaternion).T @ omega_world
    torque_body = ATT_KP * angle_error - ATT_KD * omega_body
    torque_body = np.clip(
        torque_body, [-0.45, -0.45, -0.12], [0.45, 0.45, 0.12]
    )
    motors = allocate_motor_thrusts(collective, torque_body)
    apply_motor_forces(drone, quaternion, motors)
    return position, velocity, error, motors


# ------------------------------ TRIAL ------------------------------

def run_trial(trial_number, start_position, texture_id):
    p.resetSimulation()
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    # resetSimulation clears textures, so reload the ArUco texture for each trial.
    texture_id, marker_path = make_marker_texture()
    p.setGravity(0, 0, -GRAVITY)
    p.setTimeStep(DT)
    p.setRealTimeSimulation(0)
    p.loadURDF("plane.urdf")
    create_landing_pad(texture_id)
    drone = create_quadcopter(start_position)
    camera = ArucoCamera()

    p.resetDebugVisualizerCamera(
        cameraDistance=5.5, cameraYaw=42, cameraPitch=-25,
        cameraTargetPosition=[0.0, 0.0, 0.8],
    )

    sim_time = 0.0
    stage = "TAKEOFF"
    stage_start = 0.0
    stable_time = 0.0
    hover_start = None
    target_estimate = np.array([start_position[0], start_position[1], TARGET_Z])
    last_gray = None
    last_seen = False
    last_relative = np.zeros(2, dtype=float)
    rows = []
    last_print = -1.0
    landed = False
    final_status = "TIMEOUT"
    max_xy_error = 0.0
    alignment_time = ""
    detect_frames = 0
    total_camera_frames = 0

    print(f"\n--- TRIAL {trial_number}/{len(STARTS)} | start={start_position[:2]} ---")

    while sim_time < TRIAL_TIMEOUT:
        position, quaternion = p.getBasePositionAndOrientation(drone)

        if int(sim_time / DT) % CAMERA_UPDATE_EVERY == 0:
            last_seen, last_relative, last_gray = camera.detect(position, quaternion)
            total_camera_frames += 1
            if last_seen:
                detect_frames += 1
                # Marker relative position is measured from drone to pad.
                target_xy = np.array(position[:2], dtype=float) + last_relative
                target_estimate = np.array([target_xy[0], target_xy[1], TARGET_Z])

        if stage == "TAKEOFF":
            # Keep the initial XY location while ascending.
            control_target = np.array(
                [start_position[0], start_position[1], TARGET_Z], dtype=float
            )
        elif stage in ("ALIGN", "HOVER"):
            # If the marker is temporarily lost, hold the last valid estimate.
            control_target = target_estimate.copy()
        elif stage == "DESCEND":
            control_target = np.array(
                [target_estimate[0], target_estimate[1], DRONE_LANDING_CENTER_Z],
                dtype=float,
            )
        else:
            control_target = target_estimate.copy()

        position, velocity, _, motors = controller_step(drone, control_target)
        p.stepSimulation()
        sim_time += DT

        position, quaternion = p.getBasePositionAndOrientation(drone)
        position = np.array(position, dtype=float)
        velocity = np.array(p.getBaseVelocity(drone)[0], dtype=float)
        xy_error = float(np.linalg.norm(target_estimate[:2] - position[:2]))
        max_xy_error = max(max_xy_error, xy_error)
        euler = p.getEulerFromQuaternion(quaternion)
        tilt = math.degrees(max(abs(euler[0]), abs(euler[1])))

        rows.append([
            trial_number, sim_time, stage, *position.tolist(),
            target_estimate[0], target_estimate[1], xy_error,
            int(last_seen), last_relative[0], last_relative[1], tilt,
            *motors.tolist(),
        ])

        if sim_time - last_print >= 1.0:
            print(
                f"[T{trial_number} {sim_time:5.1f}s] {stage:8s} "
                f"pos=({position[0]:+.2f},{position[1]:+.2f},{position[2]:.2f}) "
                f"| vision={'FOUND' if last_seen else 'LOST'} "
                f"| XY={xy_error:.3f}m | tilt={tilt:.1f}deg"
            )
            last_print = sim_time

        if stage == "TAKEOFF" and position[2] >= 1.35:
            stage = "ALIGN"
            stage_start = sim_time
            stable_time = 0.0
            print(f"[T{trial_number} {sim_time:.2f}s] ALIGN - visual target tracking")
        elif stage == "ALIGN":
            # Require a current marker observation before authorizing descent.
            if last_seen and xy_error <= XY_TOL and abs(position[2] - TARGET_Z) <= Z_TOL:
                stable_time += DT
            else:
                stable_time = 0.0
            if stable_time >= ALIGN_STABLE_SECONDS:
                stage = "HOVER"
                stage_start = sim_time
                hover_start = sim_time
                alignment_time = round(sim_time, 3)
                print(f"[T{trial_number} {sim_time:.2f}s] ALIGNMENT LOCKED")
        elif stage == "HOVER" and sim_time - stage_start >= HOVER_SECONDS:
            stage = "DESCEND"
            stage_start = sim_time
            print(f"[T{trial_number} {sim_time:.2f}s] DESCEND")
        elif stage == "DESCEND":
            if (
                last_seen
                and xy_error <= XY_TOL
                and position[2] <= DRONE_LANDING_CENTER_Z + 0.035
                and np.linalg.norm(velocity) <= SPEED_TOL
            ):
                landed = True
                final_status = "SUCCESS"
                print(f"[T{trial_number} {sim_time:.2f}s] LANDING SUCCESS")
                break

        if position[2] < 0.05:
            final_status = "CRASH/CONTACT"
            print(f"[T{trial_number} {sim_time:.2f}s] Unexpected ground contact.")
            break

        time.sleep(DT * 0.35)

    final_position = np.array(p.getBasePositionAndOrientation(drone)[0])
    final_error = float(np.linalg.norm(target_estimate[:2] - final_position[:2]))
    detection_rate = (
        100.0 * detect_frames / total_camera_frames if total_camera_frames else 0.0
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
        "alignment_time_s": alignment_time,
    }
    print(
        f"TRIAL {trial_number} RESULT: {final_status} | "
        f"final XY={final_error:.3f}m | "
        f"ArUco detection={detection_rate:.1f}% | "
        f"alignment={alignment_time}s"
    )
    return rows, result


def main():
    print("=" * 76)
    print("PRECISION LANDING V4.1 - CAMERA & ARUCO INTEGRATION")
    print("=" * 76)
    print("Model      : 3D rigid-body quadcopter, four independent motors")
    print("Controller : Position PD + attitude PD + quad-X mixer")
    print("Vision     : PyBullet downward camera + OpenCV ArUco ID 0")
    print("Mission    : TAKEOFF -> CAMERA ALIGN -> HOVER -> DESCEND -> LAND")
    print("Important  : camera-based simulation; not physical camera/hardware.")

    physics_client = p.connect(p.GUI)
    if physics_client < 0:
        raise RuntimeError("PyBullet GUI connection failed.")

    try:
        p.setAdditionalSearchPath(pybullet_data.getDataPath())
        all_rows, summaries = [], []

        for trial_number, start in enumerate(STARTS, start=1):
            trial_rows, result = run_trial(trial_number, start, None)
            all_rows.extend(trial_rows)
            summaries.append(result)

        trial_path = Path.cwd() / TRIAL_CSV
        with trial_path.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "trial", "time_s", "stage", "x_m", "y_m", "z_m",
                "estimated_target_x_m", "estimated_target_y_m",
                "xy_error_m", "aruco_detected", "relative_x_m",
                "relative_y_m", "tilt_deg",
                "motor1_N", "motor2_N", "motor3_N", "motor4_N",
            ])
            writer.writerows(all_rows)

        summary_path = Path.cwd() / SUMMARY_CSV
        with summary_path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(summaries[0].keys()))
            writer.writeheader()
            writer.writerows(summaries)

        success = sum(item["status"] == "SUCCESS" for item in summaries)
        mean_detection = float(np.mean(
            [item["aruco_detection_rate_pct"] for item in summaries]
        ))
        mean_final_error = float(np.mean(
            [item["final_xy_error_m"] for item in summaries]
        ))

        print("\n" + "=" * 76)
        print("V4.1 TEST SUMMARY")
        print("=" * 76)
        print(f"Successful landing : {success}/{len(summaries)}")
        print(f"Success rate       : {100.0 * success / len(summaries):.1f}%")
        print(f"Mean ArUco detect  : {mean_detection:.1f}%")
        print(f"Mean final XY error: {mean_final_error:.4f} m")
        print(f"Trial CSV          : {trial_path}")
        print(f"Summary CSV        : {summary_path}")
        print("Tutup jendela PyBullet untuk mengakhiri program.")
        while p.isConnected():
            time.sleep(0.2)
    finally:
        if p.isConnected():
            p.disconnect()


if __name__ == "__main__":
    main()
