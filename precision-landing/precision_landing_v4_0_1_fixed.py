"""
Precision Landing V4.0.1
-----------------------
Quadcopter rigid-body prototype in PyBullet.

Changes from V4.0:
- Four independent rotor thrusts.
- Thrust is applied at each rotor location, producing roll/pitch moments.
- Rotor reaction torque produces yaw moment.
- Cascaded position PD and wrapped-Euler attitude PD controllers.
- Automatic takeoff, translation, hover, and descent.
- CSV summary output.

Important scope:
This is a simplified quadrotor physics/control model, not a validated flight
dynamics model. Motor thrust is commanded directly (no motor lag/ESC model),
and the controller is a PD-style geometric approximation, not fuzzy logic.
ArUco/camera integration is planned for V4.1.
"""

import csv
import math
import time
from pathlib import Path

import numpy as np
import pybullet as p
import pybullet_data


# ============================================================
# CONFIGURATION
# ============================================================

DT = 1.0 / 240.0
GRAVITY = 9.81

MASS = 1.20
ARM_LENGTH = 0.23
ROTOR_SPIN = np.array([1.0, -1.0, -1.0, 1.0])

# Approximate rigid-body inertia for a small quadcopter (kg m^2).
INERTIA = np.array([0.025, 0.025, 0.045])

# Simplified rotor reaction torque / thrust ratio (m).
YAW_TORQUE_RATIO = 0.018

START_POSITION = np.array([-2.0, -1.2, 0.25])
TAKEOFF_TARGET = np.array([-2.0, -1.2, 1.50])
ALIGN_TARGET = np.array([0.0, 0.0, 1.50])
HOVER_TARGET = np.array([0.0, 0.0, 1.50])

PAD_CENTER = np.array([0.0, 0.0])
PAD_TOP_Z = 0.16
DRONE_LANDING_CENTER_Z = 0.225

SIM_TIMEOUT = 45.0
CSV_NAME = "precision_landing_v4_0_1_summary.csv"

# Outer-loop position controller.
POS_KP = np.array([2.4, 2.4, 5.0])
POS_KD = np.array([2.0, 2.0, 3.2])
MAX_XY_ACCEL = 3.5
MAX_Z_ACCEL = 3.0

# Attitude controller (desired roll/pitch/yaw).
ATT_KP = np.array([0.75, 0.75, 0.22])
ATT_KD = np.array([0.12, 0.12, 0.08])

MAX_TILT_RAD = math.radians(22.0)
MAX_THRUST_PER_ROTOR = 12.0
MIN_THRUST_PER_ROTOR = 0.0

XY_TOL = 0.13
Z_TOL = 0.07
SPEED_TOL = 0.30
STABLE_SECONDS = 1.0

# Rotor locations in body coordinates, ordered front-right,
# rear-right, rear-left, front-left (x, y).
ROTOR_POSITIONS = np.array([
    [ ARM_LENGTH,  ARM_LENGTH, 0.0],
    [-ARM_LENGTH,  ARM_LENGTH, 0.0],
    [-ARM_LENGTH, -ARM_LENGTH, 0.0],
    [ ARM_LENGTH, -ARM_LENGTH, 0.0],
])


# ============================================================
# VISUAL ENVIRONMENT
# ============================================================

def create_box(position, half_extents, rgba):
    collision = p.createCollisionShape(
        p.GEOM_BOX, halfExtents=half_extents
    )
    visual = p.createVisualShape(
        p.GEOM_BOX, halfExtents=half_extents, rgbaColor=rgba
    )
    return p.createMultiBody(
        baseMass=0,
        baseCollisionShapeIndex=collision,
        baseVisualShapeIndex=visual,
        basePosition=position
    )


def create_landing_pad():
    create_box(
        [0.0, 0.0, PAD_TOP_Z / 2.0],
        [0.65, 0.65, PAD_TOP_Z / 2.0],
        [0.16, 0.40, 0.22, 1.0]
    )

    # Black/white 4x4 visual fiducial placeholder, not a real ArUco ID.
    tile = 0.075
    marker_z = PAD_TOP_Z + 0.006
    create_box(
        [0.0, 0.0, marker_z - 0.002],
        [tile * 2, tile * 2, 0.002],
        [0.96, 0.96, 0.96, 1.0]
    )
    pattern = [
        [1, 1, 1, 1],
        [1, 0, 0, 1],
        [1, 0, 1, 1],
        [1, 1, 0, 1],
    ]
    for row in range(4):
        for col in range(4):
            if pattern[row][col]:
                x = (col - 1.5) * tile
                y = (1.5 - row) * tile
                create_box(
                    [x, y, marker_z],
                    [tile * 0.46, tile * 0.46, 0.002],
                    [0.02, 0.02, 0.02, 1.0]
                )

    p.addUserDebugText(
        "LANDING PAD",
        [0.0, -0.85, 0.25],
        textColorRGB=[0.05, 0.25, 0.08],
        textSize=1.4
    )


def create_quadcopter():
    collision = p.createCollisionShape(
        p.GEOM_BOX, halfExtents=[0.15, 0.12, 0.045]
    )
    visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[0.15, 0.12, 0.045],
        rgbaColor=[0.12, 0.22, 0.36, 1.0]
    )

    # Rotor discs and arms are visual fixed links only.
    rotor_visual = p.createVisualShape(
        p.GEOM_CYLINDER,
        radius=0.105,
        length=0.018,
        rgbaColor=[0.10, 0.10, 0.10, 0.9]
    )
    arm_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[ARM_LENGTH * 0.72, 0.018, 0.014],
        rgbaColor=[0.72, 0.75, 0.80, 1.0]
    )

    link_positions = [
        [ ARM_LENGTH,  ARM_LENGTH, 0.015],
        [-ARM_LENGTH,  ARM_LENGTH, 0.015],
        [-ARM_LENGTH, -ARM_LENGTH, 0.015],
        [ ARM_LENGTH, -ARM_LENGTH, 0.015],
        [0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0],
    ]
    link_visuals = [
        rotor_visual, rotor_visual, rotor_visual, rotor_visual,
        arm_visual, arm_visual
    ]

    drone = p.createMultiBody(
        baseMass=MASS,
        baseCollisionShapeIndex=collision,
        baseVisualShapeIndex=visual,
        basePosition=START_POSITION.tolist(),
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

    # Override base inertia with approximate quadcopter inertia.
    p.changeDynamics(
        drone, -1,
        mass=MASS,
        localInertiaDiagonal=INERTIA.tolist(),
        lateralFriction=0.65,
        linearDamping=0.015,
        angularDamping=0.015,
        restitution=0.0
    )
    return drone


# ============================================================
# QUADCOPTER CONTROL
# ============================================================

def rotation_matrix_from_quaternion(quaternion):
    return np.array(p.getMatrixFromQuaternion(quaternion)).reshape(3, 3)


def desired_attitude_from_acceleration(acceleration_world):
    """
    Convert desired translational acceleration into roll/pitch.
    Desired yaw is held at zero for this prototype.
    """
    desired_body_z = np.array([
        acceleration_world[0],
        acceleration_world[1],
        GRAVITY + acceleration_world[2]
    ], dtype=float)

    norm = np.linalg.norm(desired_body_z)
    if norm < 1e-6:
        return 0.0, 0.0, 0.0, MASS * GRAVITY

    desired_body_z /= norm

    roll = math.asin(clamp(-desired_body_z[1], -1.0, 1.0))
    pitch = math.atan2(desired_body_z[0], desired_body_z[2])

    roll = clamp(roll, -MAX_TILT_RAD, MAX_TILT_RAD)
    pitch = clamp(pitch, -MAX_TILT_RAD, MAX_TILT_RAD)

    collective = MASS * norm
    return roll, pitch, 0.0, collective


def clamp(value, low, high):
    return max(low, min(high, value))


def wrap_angle(angle):
    """Normalize angle to [-pi, pi]."""
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def allocate_motor_thrusts(collective, torque_body):
    """
    Simple quad-X mixer:
    [T, tau_x, tau_y, tau_z] = allocation_matrix @ rotor_thrusts
    """
    allocation = np.zeros((4, 4), dtype=float)
    for i, (x, y, _) in enumerate(ROTOR_POSITIONS):
        allocation[0, i] = 1.0
        allocation[1, i] = y
        allocation[2, i] = -x
        allocation[3, i] = ROTOR_SPIN[i] * YAW_TORQUE_RATIO

    desired = np.array([
        collective,
        torque_body[0],
        torque_body[1],
        torque_body[2]
    ])
    try:
        thrusts = np.linalg.solve(allocation, desired)
    except np.linalg.LinAlgError:
        thrusts = np.full(4, collective / 4.0)

    return np.clip(
        thrusts,
        MIN_THRUST_PER_ROTOR,
        MAX_THRUST_PER_ROTOR
    )


def apply_motor_forces(drone, quaternion, thrusts):
    rotation = rotation_matrix_from_quaternion(quaternion)
    body_z_world = rotation[:, 2]

    for i, body_position in enumerate(ROTOR_POSITIONS):
        rotor_world_position = np.array(
            p.getBasePositionAndOrientation(drone)[0]
        ) + rotation @ body_position

        force_world = body_z_world * float(thrusts[i])
        p.applyExternalForce(
            drone,
            -1,
            force_world.tolist(),
            rotor_world_position.tolist(),
            p.WORLD_FRAME
        )

        # Reaction torque from rotor spin, applied along body Z.
        reaction = (
            -ROTOR_SPIN[i]
            * YAW_TORQUE_RATIO
            * float(thrusts[i])
        )
        p.applyExternalTorque(
            drone,
            -1,
            (body_z_world * reaction).tolist(),
            p.WORLD_FRAME
        )


def controller_step(drone, target_position):
    position, quaternion = p.getBasePositionAndOrientation(drone)
    linear_velocity, angular_velocity = p.getBaseVelocity(drone)

    position = np.array(position)
    velocity = np.array(linear_velocity)
    omega_world = np.array(angular_velocity)

    position_error = target_position - position
    desired_acceleration = (
        POS_KP * position_error - POS_KD * velocity
    )
    desired_acceleration[0:2] = np.clip(
        desired_acceleration[0:2],
        -MAX_XY_ACCEL,
        MAX_XY_ACCEL
    )
    desired_acceleration[2] = clamp(
        desired_acceleration[2],
        -MAX_Z_ACCEL,
        MAX_Z_ACCEL
    )

    roll_des, pitch_des, yaw_des, collective = (
        desired_attitude_from_acceleration(desired_acceleration)
    )

    # Use wrapped Euler-angle error for this first quadcopter prototype.
    # This makes the roll/pitch feedback explicit and easier to debug.
    current_euler = np.array(p.getEulerFromQuaternion(quaternion))
    desired_euler = np.array([roll_des, pitch_des, yaw_des])
    angle_error = np.array([
        wrap_angle(desired_euler[i] - current_euler[i])
        for i in range(3)
    ])

    rot = rotation_matrix_from_quaternion(quaternion)
    omega_body = rot.T @ omega_world

    torque_body = ATT_KP * angle_error - ATT_KD * omega_body
    # Keep requested torques within conservative bounds.
    torque_body = np.clip(torque_body, [-0.30, -0.30, -0.10],
                          [0.30, 0.30, 0.10])

    motor_thrusts = allocate_motor_thrusts(collective, torque_body)
    apply_motor_forces(drone, quaternion, motor_thrusts)

    return position, velocity, position_error, motor_thrusts


# ============================================================
# OUTPUT
# ============================================================

def save_summary(status, elapsed, position, xy_error, max_xy_error):
    path = Path(__file__).resolve().parent / CSV_NAME
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([
            "version", "status", "simulation_time_s",
            "final_x_m", "final_y_m", "final_z_m",
            "final_xy_error_m", "max_xy_error_m"
        ])
        writer.writerow([
            "V4.0.1", status, round(elapsed, 3),
            round(float(position[0]), 4),
            round(float(position[1]), 4),
            round(float(position[2]), 4),
            round(float(xy_error), 4),
            round(float(max_xy_error), 4)
        ])
    print(f"\nRingkasan tersimpan: {path}")


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 64)
    print("PRECISION LANDING V4.0.1 - QUADCOPTER 4 MOTOR")
    print("=" * 64)
    print("Model: rigid body + 4 rotor thrusts + reaction torque")
    print("Controller: position PD + attitude PD + quad-X mixer")
    print("Mission: TAKEOFF -> ALIGN -> HOVER -> DESCEND -> LAND")

    client = p.connect(p.GUI)
    if client < 0:
        raise RuntimeError("PyBullet GUI gagal dibuka.")

    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, -GRAVITY)
    p.setTimeStep(DT)
    p.setRealTimeSimulation(0)
    p.setPhysicsEngineParameter(
        fixedTimeStep=DT,
        numSolverIterations=100,
        enableConeFriction=1
    )
    p.resetDebugVisualizerCamera(
        cameraDistance=5.8,
        cameraYaw=45,
        cameraPitch=-25,
        cameraTargetPosition=[-0.25, -0.15, 0.65]
    )

    p.loadURDF("plane.urdf")
    create_landing_pad()
    drone = create_quadcopter()

    mission = [
        ("TAKEOFF", TAKEOFF_TARGET.copy(), 3.0),
        ("ALIGN", ALIGN_TARGET.copy(), 4.0),
        ("HOVER", HOVER_TARGET.copy(), 1.5),
        ("DESCEND", np.array([0.0, 0.0, DRONE_LANDING_CENTER_Z]), 12.0)
    ]

    stage_index = 0
    stage_name, target, stage_duration = mission[stage_index]
    stage_started = 0.0
    sim_time = 0.0
    stable_time = 0.0
    max_xy_error = 0.0
    status = "TIMEOUT"
    landed = False
    last_print_time = -1.0

    try:
        while sim_time < SIM_TIMEOUT:
            position, velocity, error, motor_thrusts = controller_step(
                drone, target
            )

            xy_error = float(np.linalg.norm(error[:2]))
            max_xy_error = max(max_xy_error, xy_error)

            if sim_time - last_print_time >= 1.0:
                print(
                    f"[{sim_time:5.1f}s] {stage_name:7s} "
                    f"pos=({position[0]:+.2f}, {position[1]:+.2f}, "
                    f"{position[2]:.2f}) m | "
                    f"XY error={xy_error:.3f} m | "
                    f"motors={np.round(motor_thrusts, 2)} N"
                )
                last_print_time = sim_time

            stage_elapsed = sim_time - stage_started
            close_to_target = (
                np.linalg.norm(error) < 0.18
                and np.linalg.norm(velocity) < 0.45
            )

            if (
                stage_elapsed >= stage_duration
                and (close_to_target or stage_name == "HOVER")
            ):
                if stage_index < len(mission) - 1:
                    stage_index += 1
                    stage_name, target, stage_duration = mission[stage_index]
                    stage_started = sim_time
                    print(f"[{sim_time:5.2f}s] Tahap berikutnya: {stage_name}")

            if stage_name == "DESCEND":
                pad_error = math.sqrt(
                    (position[0] - PAD_CENTER[0]) ** 2
                    + (position[1] - PAD_CENTER[1]) ** 2
                )
                speed = float(np.linalg.norm(velocity))
                correct_height = abs(
                    position[2] - DRONE_LANDING_CENTER_Z
                ) <= Z_TOL

                if (
                    pad_error <= XY_TOL
                    and correct_height
                    and speed <= SPEED_TOL
                ):
                    stable_time += DT
                else:
                    stable_time = 0.0

                if stable_time >= STABLE_SECONDS:
                    status = "SUCCESS"
                    landed = True
                    print(
                        f"[{sim_time:5.2f}s] LANDING BERHASIL "
                        f"| XY error={pad_error:.3f} m "
                        f"| speed={speed:.3f} m/s"
                    )
                    break

            p.stepSimulation()
            time.sleep(DT)
            sim_time += DT

        final_position = np.array(
            p.getBasePositionAndOrientation(drone)[0]
        )
        final_xy_error = float(np.linalg.norm(
            final_position[:2] - PAD_CENTER
        ))

        if not landed:
            print("\nLanding belum memenuhi semua kriteria.")
            print("Periksa posisi, kestabilan, dan log motor di atas.")

        save_summary(
            status, sim_time, final_position,
            final_xy_error, max_xy_error
        )

        print("\nHASIL V4.0.1")
        print(f"Status            : {status}")
        print(f"Waktu simulasi    : {sim_time:.2f} s")
        print(
            f"Posisi akhir      : X={final_position[0]:.3f}, "
            f"Y={final_position[1]:.3f}, Z={final_position[2]:.3f} m"
        )
        print(f"Error XY akhir    : {final_xy_error:.3f} m")
        print(f"Error XY maksimum : {max_xy_error:.3f} m")
        print("Tutup jendela PyBullet untuk mengakhiri program.")

        while p.isConnected():
            p.stepSimulation()
            time.sleep(DT)

    except KeyboardInterrupt:
        print("\nSimulasi dihentikan oleh pengguna.")
    finally:
        if p.isConnected():
            p.disconnect()


if __name__ == "__main__":
    main()
