"""
PRECISION LANDING V4.0.2
Quadcopter 4-motor diagnostic controller in PyBullet.

V4.0.2 changes:
- Corrected yaw mixer sign to match the reaction torque applied to the body.
- Explicit diagnostic output for desired/actual attitude, torque, and each motor.
- Safer cascaded position/attitude controller with bounded commands.
- Rotor thrusts are independently allocated and applied at their physical arm locations.
- Added a short attitude-response diagnostic phase before autonomous landing.

Scope:
This is a simplified research simulation, not a validated flight controller.
It uses direct motor thrust commands (no ESC/motor lag, propeller aerodynamics,
battery model, camera, or ArUco detection). Camera/ArUco and fuzzy logic are
not included in this version.
"""

import csv
import math
import time
from pathlib import Path

import numpy as np
import pybullet as p
import pybullet_data


# ------------------------------ PARAMETERS ------------------------------

DT = 1.0 / 240.0
GRAVITY = 9.81
MASS = 1.20
ARM_LENGTH = 0.23
INERTIA = np.array([0.025, 0.025, 0.045], dtype=float)

# Rotor order: front-right, rear-right, rear-left, front-left.
# Body axes: +X forward, +Y left, +Z upward.
ROTOR_POSITIONS = np.array([
    [ ARM_LENGTH,  ARM_LENGTH, 0.0],
    [-ARM_LENGTH,  ARM_LENGTH, 0.0],
    [-ARM_LENGTH, -ARM_LENGTH, 0.0],
    [ ARM_LENGTH, -ARM_LENGTH, 0.0],
], dtype=float)

# Sign is used consistently in both mixer and reaction torque.
ROTOR_SPIN = np.array([1.0, -1.0, 1.0, -1.0], dtype=float)
YAW_TORQUE_RATIO = 0.018

START_POSITION = np.array([-2.0, -1.2, 0.25], dtype=float)
ALIGN_TARGET = np.array([0.0, 0.0, 1.50], dtype=float)
TAKEOFF_TARGET = np.array([-2.0, -1.2, 1.50], dtype=float)
PAD_TOP_Z = 0.16
DRONE_LANDING_CENTER_Z = 0.225

SIM_TIMEOUT = 55.0
CSV_NAME = "precision_landing_v4_0_2_summary.csv"

# Position loop: desired acceleration in m/s^2.
POS_KP = np.array([2.0, 2.0, 4.0], dtype=float)
POS_KD = np.array([2.2, 2.2, 3.0], dtype=float)
MAX_XY_ACCEL = 2.5
MAX_Z_ACCEL = 2.5

# Attitude loop: torque in N.m. Increased slightly for visible response.
ATT_KP = np.array([2.2, 2.2, 0.8], dtype=float)
ATT_KD = np.array([0.22, 0.22, 0.12], dtype=float)
MAX_TILT_RAD = math.radians(20.0)
MAX_THRUST_PER_ROTOR = 12.0
MIN_THRUST_PER_ROTOR = 0.0

XY_TOL = 0.13
Z_TOL = 0.08
SPEED_TOL = 0.30
STABLE_SECONDS = 1.0
DIAGNOSTIC_SECONDS = 1.5


# ------------------------------ UTILITIES ------------------------------

def clamp(value, low, high):
    return max(low, min(high, value))


def wrap_angle(angle):
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def rotation_matrix(quaternion):
    return np.array(p.getMatrixFromQuaternion(quaternion), dtype=float).reshape(3, 3)


def create_box(position, half_extents, rgba, mass=0.0):
    collision = p.createCollisionShape(p.GEOM_BOX, halfExtents=half_extents)
    visual = p.createVisualShape(
        p.GEOM_BOX, halfExtents=half_extents, rgbaColor=rgba
    )
    return p.createMultiBody(
        baseMass=mass,
        baseCollisionShapeIndex=collision,
        baseVisualShapeIndex=visual,
        basePosition=position,
    )


# ------------------------------ ENVIRONMENT ------------------------------

def create_landing_pad():
    create_box(
        [0.0, 0.0, PAD_TOP_Z / 2.0],
        [0.65, 0.65, PAD_TOP_Z / 2.0],
        [0.16, 0.40, 0.22, 1.0],
    )
    # Visual fiducial placeholder only; this is not a camera-detected ArUco.
    tile = 0.075
    marker_z = PAD_TOP_Z + 0.006
    create_box(
        [0.0, 0.0, marker_z - 0.002],
        [tile * 2, tile * 2, 0.002],
        [0.96, 0.96, 0.96, 1.0],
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
                    [0.02, 0.02, 0.02, 1.0],
                )
    p.addUserDebugText(
        "LANDING PAD",
        [0.0, -0.85, 0.25],
        textColorRGB=[0.05, 0.25, 0.08],
        textSize=1.4,
    )


def create_quadcopter():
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
    link_visuals = [
        rotor_visual, rotor_visual, rotor_visual, rotor_visual,
        arm_visual, arm_visual,
    ]

    drone = p.createMultiBody(
        baseMass=MASS,
        baseCollisionShapeIndex=body_collision,
        baseVisualShapeIndex=body_visual,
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


# ------------------------------ CONTROL ------------------------------

def desired_attitude_from_acceleration(acc_world):
    """
    For yaw=0, body +Z should align with [ax, ay, g+az].
    PyBullet Euler convention gives body-Z = [cos(r)sin(p), -sin(r), cos(r)cos(p)].
    """
    thrust_vector = np.array(
        [acc_world[0], acc_world[1], GRAVITY + acc_world[2]],
        dtype=float,
    )
    norm = max(float(np.linalg.norm(thrust_vector)), 1e-6)
    z_axis = thrust_vector / norm

    roll = math.asin(clamp(-z_axis[1], -1.0, 1.0))
    pitch = math.atan2(z_axis[0], z_axis[2])
    roll = clamp(roll, -MAX_TILT_RAD, MAX_TILT_RAD)
    pitch = clamp(pitch, -MAX_TILT_RAD, MAX_TILT_RAD)
    return roll, pitch, 0.0, MASS * norm


def allocate_motor_thrusts(collective, torque_body):
    """
    tau = r x F, with F along body +Z:
      tau_x = y*T
      tau_y = -x*T
    Reaction torque is -ROTOR_SPIN * ratio * thrust.
    """
    allocation = np.zeros((4, 4), dtype=float)
    for i, (x, y, _) in enumerate(ROTOR_POSITIONS):
        allocation[0, i] = 1.0
        allocation[1, i] = y
        allocation[2, i] = -x
        allocation[3, i] = -ROTOR_SPIN[i] * YAW_TORQUE_RATIO

    if np.linalg.matrix_rank(allocation) < 4:
        raise ValueError(
            "Mixer matrix singular: periksa ROTOR_POSITIONS dan ROTOR_SPIN."
        )

    desired = np.array(
        [collective, torque_body[0], torque_body[1], torque_body[2]],
        dtype=float,
    )
    thrusts = np.linalg.solve(allocation, desired)
    return np.clip(thrusts, MIN_THRUST_PER_ROTOR, MAX_THRUST_PER_ROTOR)


def apply_motor_forces(drone, quaternion, thrusts):
    rot = rotation_matrix(quaternion)
    body_z_world = rot[:, 2]
    base_position = np.array(
        p.getBasePositionAndOrientation(drone)[0], dtype=float
    )

    for i, body_position in enumerate(ROTOR_POSITIONS):
        rotor_world_position = base_position + rot @ body_position
        force_world = body_z_world * float(thrusts[i])
        p.applyExternalForce(
            drone, -1, force_world.tolist(),
            rotor_world_position.tolist(), p.WORLD_FRAME,
        )
        reaction = (
            -ROTOR_SPIN[i] * YAW_TORQUE_RATIO * float(thrusts[i])
        )
        p.applyExternalTorque(
            drone, -1, (body_z_world * reaction).tolist(), p.WORLD_FRAME
        )


def controller_step(drone, target_position, debug=False):
    position, quaternion = p.getBasePositionAndOrientation(drone)
    linear_velocity, angular_velocity = p.getBaseVelocity(drone)
    position = np.array(position, dtype=float)
    velocity = np.array(linear_velocity, dtype=float)
    omega_world = np.array(angular_velocity, dtype=float)

    position_error = target_position - position
    desired_acc = POS_KP * position_error - POS_KD * velocity
    desired_acc[:2] = np.clip(
        desired_acc[:2], -MAX_XY_ACCEL, MAX_XY_ACCEL
    )
    desired_acc[2] = clamp(
        desired_acc[2], -MAX_Z_ACCEL, MAX_Z_ACCEL
    )

    roll_des, pitch_des, yaw_des, collective = (
        desired_attitude_from_acceleration(desired_acc)
    )
    current_euler = np.array(p.getEulerFromQuaternion(quaternion))
    desired_euler = np.array([roll_des, pitch_des, yaw_des])
    angle_error = np.array([
        wrap_angle(desired_euler[i] - current_euler[i])
        for i in range(3)
    ])

    omega_body = rotation_matrix(quaternion).T @ omega_world
    torque_body = ATT_KP * angle_error - ATT_KD * omega_body
    torque_body = np.clip(
        torque_body, [-0.45, -0.45, -0.12], [0.45, 0.45, 0.12]
    )

    motor_thrusts = allocate_motor_thrusts(collective, torque_body)
    apply_motor_forces(drone, quaternion, motor_thrusts)

    if debug:
        print(
            "  DEBUG desired r/p=({:+.3f},{:+.3f}) rad | "
            "actual r/p=({:+.3f},{:+.3f}) rad | "
            "tau=({:+.3f},{:+.3f},{:+.3f}) Nm | "
            "motors={}".format(
                roll_des, pitch_des,
                current_euler[0], current_euler[1],
                torque_body[0], torque_body[1], torque_body[2],
                np.round(motor_thrusts, 3),
            )
        )
    return position, velocity, position_error, motor_thrusts


# ------------------------------ MAIN MISSION ------------------------------

def main():
    print("=" * 68)
    print("PRECISION LANDING V4.0.2 - QUADCOPTER 4 MOTOR DIAGNOSTIC")
    print("=" * 68)
    print("Model: rigid body + 4 independent rotor thrusts + reaction torque")
    print("Controller: position PD + attitude PD + corrected quad-X mixer")
    print("Mission: TAKEOFF -> ATTITUDE TEST -> ALIGN -> HOVER -> DESCEND -> LAND")
    print("Note: simplified simulation; no camera/ArUco or fuzzy controller yet.")

    physics_client = p.connect(p.GUI)
    if physics_client < 0:
        raise RuntimeError("PyBullet GUI connection failed.")

    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, -GRAVITY)
    p.setTimeStep(DT)
    p.setRealTimeSimulation(0)
    p.loadURDF("plane.urdf")
    create_landing_pad()
    drone = create_quadcopter()

    p.resetDebugVisualizerCamera(
        cameraDistance=5.5,
        cameraYaw=42,
        cameraPitch=-25,
        cameraTargetPosition=[-0.2, -0.1, 0.8],
    )

    start_wall = time.time()
    sim_time = 0.0
    stage = "TAKEOFF"
    stage_start = 0.0
    stable_time = 0.0
    rows = []
    last_print = -1.0
    landed = False
    final_status = "TIMEOUT"

    while sim_time < SIM_TIMEOUT:
        if stage == "TAKEOFF":
            target = TAKEOFF_TARGET.copy()
        elif stage == "ATTITUDE TEST":
            # Brief, small lateral target offset to verify visible tilt response.
            target = np.array([-1.65, -1.0, 1.50], dtype=float)
        elif stage in ("ALIGN", "HOVER"):
            target = ALIGN_TARGET.copy()
        elif stage == "DESCEND":
            target = np.array([0.0, 0.0, DRONE_LANDING_CENTER_Z], dtype=float)
        else:
            target = ALIGN_TARGET.copy()

        debug_now = (sim_time - last_print >= 1.0)
        position, velocity, error, motors = controller_step(
            drone, target, debug=debug_now
        )

        p.stepSimulation()
        sim_time += DT

        position, quaternion = p.getBasePositionAndOrientation(drone)
        position = np.array(position, dtype=float)
        velocity = np.array(p.getBaseVelocity(drone)[0], dtype=float)
        euler = np.array(p.getEulerFromQuaternion(quaternion))
        xy_error = float(np.linalg.norm(ALIGN_TARGET[:2] - position[:2]))
        speed = float(np.linalg.norm(velocity))

        rows.append([
            sim_time, stage, *position.tolist(), xy_error, speed,
            *euler.tolist(), *motors.tolist(),
        ])

        if sim_time - last_print >= 1.0:
            print(
                f"[{sim_time:5.1f}s] {stage:13s} "
                f"pos=({position[0]:+.2f},{position[1]:+.2f},{position[2]:.2f}) m "
                f"| XY err={xy_error:.3f} m "
                f"| r/p=({euler[0]:+.3f},{euler[1]:+.3f}) rad "
                f"| motors={np.round(motors, 3)} N"
            )
            last_print = sim_time

        # Stage transitions.
        if stage == "TAKEOFF" and sim_time >= 3.0:
            stage = "ATTITUDE TEST"
            stage_start = sim_time
            print(f"[{sim_time:.2f}s] Stage: ATTITUDE TEST")
        elif stage == "ATTITUDE TEST" and sim_time - stage_start >= DIAGNOSTIC_SECONDS:
            stage = "ALIGN"
            stage_start = sim_time
            print(f"[{sim_time:.2f}s] Stage: ALIGN")
        elif stage == "ALIGN":
            if xy_error <= XY_TOL and abs(position[2] - 1.50) <= Z_TOL and speed <= SPEED_TOL:
                stable_time += DT
            else:
                stable_time = 0.0
            if stable_time >= STABLE_SECONDS:
                stage = "HOVER"
                stage_start = sim_time
                print(f"[{sim_time:.2f}s] Stage: HOVER - position stable")
        elif stage == "HOVER" and sim_time - stage_start >= 1.5:
            stage = "DESCEND"
            stage_start = sim_time
            print(f"[{sim_time:.2f}s] Stage: DESCEND")
        elif stage == "DESCEND":
            if (
                xy_error <= XY_TOL
                and position[2] <= DRONE_LANDING_CENTER_Z + 0.035
                and speed <= SPEED_TOL
            ):
                landed = True
                final_status = "SUCCESS"
                print(f"[{sim_time:.2f}s] LANDING SUCCESS")
                break

        if position[2] < 0.05:
            final_status = "CRASH/CONTACT"
            print(f"[{sim_time:.2f}s] Drone contacted ground unexpectedly.")
            break

        time.sleep(DT * 0.65)

    if landed:
        final_status = "SUCCESS"
    elif final_status == "TIMEOUT":
        print("Landing belum memenuhi semua kriteria dalam batas waktu.")

    output_path = Path.cwd() / CSV_NAME
    with output_path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "time_s", "stage", "x_m", "y_m", "z_m", "xy_error_m",
            "speed_m_s", "roll_rad", "pitch_rad", "yaw_rad",
            "motor1_N", "motor2_N", "motor3_N", "motor4_N",
        ])
        writer.writerows(rows)

    final_position = np.array(p.getBasePositionAndOrientation(drone)[0])
    final_xy_error = float(np.linalg.norm(ALIGN_TARGET[:2] - final_position[:2]))
    print("\nHASIL V4.0.2")
    print(f"Status             : {final_status}")
    print(f"Waktu simulasi     : {sim_time:.2f} s")
    print(
        "Posisi akhir       : "
        f"X={final_position[0]:.3f}, Y={final_position[1]:.3f}, "
        f"Z={final_position[2]:.3f} m"
    )
    print(f"Error XY akhir     : {final_xy_error:.3f} m")
    print(f"Log CSV            : {output_path}")
    print("Tutup jendela PyBullet untuk mengakhiri program.")

    # Keep GUI alive until user closes it.
    while p.isConnected():
        time.sleep(0.2)
        try:
            p.getConnectionInfo()
        except Exception:
            break
    if p.isConnected():
        p.disconnect()


if __name__ == "__main__":
    main()
