"""
PRECISION LANDING V4.0.4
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


# ------------------------------ V4.0.4 VARIABLE DISTURBANCE TEST ------------------------------

TRIAL_STARTS = [
    [-2.0, -1.2, 0.25],
    [-1.7,  1.3, 0.25],
    [ 1.8, -1.4, 0.25],
    [ 1.5,  1.6, 0.25],
    [-2.2,  0.8, 0.25],
]
DISTURBANCE_LEVELS = [2.0, 4.0, 6.0]
WIND_X_FORCE = 4.0
WIND_Y_FORCE = 4.0
WIND_PULSE_SECONDS = 0.70
RECOVERY_TIMEOUT = 8.0
RECOVERY_STABLE_SECONDS = 0.60
ALIGN_STABLE_SECONDS = 0.80
HOVER_SECONDS = 1.00
TRIAL_TIMEOUT = 40.0
TRIAL_CSV = "precision_landing_v4_0_4_trials.csv"
SUMMARY_CSV = "precision_landing_v4_0_4_summary.csv"


def run_trial(trial_number, start_position, disturbance_force):
    global START_POSITION, TAKEOFF_TARGET, WIND_X_FORCE, WIND_Y_FORCE
    WIND_X_FORCE = float(disturbance_force)
    WIND_Y_FORCE = float(disturbance_force)

    START_POSITION = np.array(start_position, dtype=float)
    TAKEOFF_TARGET = np.array(
        [START_POSITION[0], START_POSITION[1], 1.50], dtype=float
    )

    p.resetSimulation()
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
        cameraTargetPosition=[0.0, 0.0, 0.8],
    )

    sim_time = 0.0
    stage = "TAKEOFF"
    stage_start = 0.0
    stable_time = 0.0
    rows = []
    last_print = -1.0
    final_status = "TIMEOUT"
    landed = False
    disturbance_end_time = None
    recovery_time = None
    max_xy_error = 0.0
    max_disturbance_xy_error = 0.0
    max_recovery_xy_error = 0.0
    max_disturbance_tilt_deg = 0.0
    max_tilt_deg = 0.0
    max_speed = 0.0
    min_altitude = float("inf")

    print(f"\n--- TRIAL {trial_number}/5 | start=({START_POSITION[0]:+.1f},"
          f"{START_POSITION[1]:+.1f}) m ---")

    while sim_time < TRIAL_TIMEOUT:
        if stage == "TAKEOFF":
            target = TAKEOFF_TARGET.copy()
        elif stage == "ATTITUDE TEST":
            target = TAKEOFF_TARGET + np.array([0.35, 0.20, 0.0])
        elif stage in ("ALIGN", "HOVER", "DISTURBANCE X",
                       "DISTURBANCE Y", "RECOVERY"):
            target = ALIGN_TARGET.copy()
        elif stage == "DESCEND":
            target = np.array(
                [0.0, 0.0, DRONE_LANDING_CENTER_Z], dtype=float
            )
        else:
            target = ALIGN_TARGET.copy()

        position, velocity, error, motors = controller_step(drone, target)

        # Apply external horizontal disturbance at the drone's center of mass.
        if stage == "DISTURBANCE X":
            p.applyExternalForce(
                drone, -1, [WIND_X_FORCE, 0.0, 0.0],
                position.tolist(), p.WORLD_FRAME
            )
        elif stage == "DISTURBANCE Y":
            p.applyExternalForce(
                drone, -1, [0.0, -WIND_Y_FORCE, 0.0],
                position.tolist(), p.WORLD_FRAME
            )

        p.stepSimulation()
        sim_time += DT

        position, quaternion = p.getBasePositionAndOrientation(drone)
        position = np.array(position, dtype=float)
        velocity = np.array(p.getBaseVelocity(drone)[0], dtype=float)
        euler = np.array(p.getEulerFromQuaternion(quaternion))
        xy_error = float(np.linalg.norm(ALIGN_TARGET[:2] - position[:2]))
        speed = float(np.linalg.norm(velocity))
        tilt_deg = math.degrees(max(abs(euler[0]), abs(euler[1])))

        max_xy_error = max(max_xy_error, xy_error)
        if stage in ("DISTURBANCE X", "DISTURBANCE Y"):
            max_disturbance_xy_error = max(max_disturbance_xy_error, xy_error)
            max_disturbance_tilt_deg = max(max_disturbance_tilt_deg, tilt_deg)
        if stage == "RECOVERY":
            max_recovery_xy_error = max(max_recovery_xy_error, xy_error)
        max_tilt_deg = max(max_tilt_deg, tilt_deg)
        max_speed = max(max_speed, speed)
        min_altitude = min(min_altitude, float(position[2]))

        rows.append([
            trial_number, sim_time, stage,
            *position.tolist(), xy_error, speed,
            *euler.tolist(), tilt_deg, *motors.tolist()
        ])

        if sim_time - last_print >= 1.0:
            print(
                f"[T{trial_number} {sim_time:5.1f}s] {stage:14s} "
                f"pos=({position[0]:+.2f},{position[1]:+.2f},{position[2]:.2f}) "
                f"| XY={xy_error:.3f} m | tilt={tilt_deg:.2f} deg "
                f"| speed={speed:.2f} m/s"
            )
            last_print = sim_time

        # Mission and test-stage transitions.
        if stage == "TAKEOFF" and sim_time >= 3.0:
            stage = "ATTITUDE TEST"
            stage_start = sim_time
            print(f"[T{trial_number} {sim_time:.2f}s] ATTITUDE TEST")
        elif stage == "ATTITUDE TEST" and sim_time - stage_start >= DIAGNOSTIC_SECONDS:
            stage = "ALIGN"
            stage_start = sim_time
            stable_time = 0.0
            print(f"[T{trial_number} {sim_time:.2f}s] ALIGN")
        elif stage == "ALIGN":
            if (xy_error <= XY_TOL and abs(position[2] - 1.50) <= Z_TOL
                    and speed <= SPEED_TOL):
                stable_time += DT
            else:
                stable_time = 0.0
            if stable_time >= ALIGN_STABLE_SECONDS:
                stage = "HOVER"
                stage_start = sim_time
                print(f"[T{trial_number} {sim_time:.2f}s] HOVER")
        elif stage == "HOVER" and sim_time - stage_start >= HOVER_SECONDS:
            stage = "DISTURBANCE X"
            stage_start = sim_time
            print(f"[T{trial_number} {sim_time:.2f}s] DISTURBANCE X "
                  f"(+{WIND_X_FORCE:.1f} N)")
        elif stage == "DISTURBANCE X" and sim_time - stage_start >= WIND_PULSE_SECONDS:
            stage = "DISTURBANCE Y"
            stage_start = sim_time
            print(f"[T{trial_number} {sim_time:.2f}s] DISTURBANCE Y "
                  f"(-{WIND_Y_FORCE:.1f} N)")
        elif stage == "DISTURBANCE Y" and sim_time - stage_start >= WIND_PULSE_SECONDS:
            stage = "RECOVERY"
            stage_start = sim_time
            disturbance_end_time = sim_time
            stable_time = 0.0
            print(f"[T{trial_number} {sim_time:.2f}s] RECOVERY")
        elif stage == "RECOVERY":
            if (xy_error <= XY_TOL and abs(position[2] - 1.50) <= Z_TOL
                    and speed <= SPEED_TOL):
                stable_time += DT
            else:
                stable_time = 0.0

            if stable_time >= RECOVERY_STABLE_SECONDS:
                recovery_time = sim_time - disturbance_end_time
                stage = "DESCEND"
                stage_start = sim_time
                print(f"[T{trial_number} {sim_time:.2f}s] RECOVERED "
                      f"in {recovery_time:.2f}s -> DESCEND")
            elif sim_time - stage_start >= RECOVERY_TIMEOUT:
                final_status = "RECOVERY_TIMEOUT"
                print(f"[T{trial_number} {sim_time:.2f}s] RECOVERY TIMEOUT")
                break
        elif stage == "DESCEND":
            if (xy_error <= XY_TOL
                    and position[2] <= DRONE_LANDING_CENTER_Z + 0.035
                    and speed <= SPEED_TOL):
                landed = True
                final_status = "SUCCESS"
                print(f"[T{trial_number} {sim_time:.2f}s] LANDING SUCCESS")
                break

        if position[2] < 0.05:
            final_status = "CRASH/CONTACT"
            print(f"[T{trial_number} {sim_time:.2f}s] Unexpected ground contact.")
            break

        time.sleep(DT * 0.45)

    final_position = np.array(p.getBasePositionAndOrientation(drone)[0])
    final_xy_error = float(np.linalg.norm(ALIGN_TARGET[:2] - final_position[:2]))
    if landed:
        final_status = "SUCCESS"

    result = {
        "trial": trial_number,
        "disturbance_force_N": round(float(disturbance_force), 2),
        "status": final_status,
        "simulation_time_s": round(sim_time, 3),
        "final_x_m": round(float(final_position[0]), 4),
        "final_y_m": round(float(final_position[1]), 4),
        "final_z_m": round(float(final_position[2]), 4),
        "final_xy_error_m": round(final_xy_error, 4),
        "max_xy_error_m": round(max_xy_error, 4),
        "max_disturbance_xy_error_m": round(max_disturbance_xy_error, 4),
        "max_recovery_xy_error_m": round(max_recovery_xy_error, 4),
        "max_disturbance_tilt_deg": round(max_disturbance_tilt_deg, 3),
        "max_tilt_deg": round(max_tilt_deg, 3),
        "max_speed_m_s": round(max_speed, 3),
        "min_altitude_m": round(min_altitude, 4),
        "recovery_time_s": (
            round(recovery_time, 3) if recovery_time is not None else ""
        ),
    }
    print(
        f"TRIAL {trial_number} RESULT: {final_status} | "
        f"force={disturbance_force:.1f} N | "
        f"disturbance XY max={max_disturbance_xy_error:.3f} m | "
        f"final XY={final_xy_error:.3f} m | "
        f"max XY={max_xy_error:.3f} m | "
        f"max tilt={max_tilt_deg:.2f} deg | "
        f"recovery={result['recovery_time_s']} s"
    )
    return rows, result


def main():
    print("=" * 76)
    print("PRECISION LANDING V4.0.4 - ROBUSTNESS & VARIABLE DISTURBANCE TEST")
    print("=" * 76)
    print("Model      : 3D rigid body quadcopter, four independent motors")
    print("Controller : Position PD + attitude PD + quad-X mixer")
    print("Test       : 3 disturbance levels (2, 4, 6 N), 3 trials per level")
    print("Sequence   : TAKEOFF -> ALIGN -> HOVER -> DISTURBANCE X/Y")
    print("             -> RECOVERY -> DESCEND -> LAND")
    print("Metrics    : disturbance error, recovery error/time, tilt, final error")
    print("Note       : simplified external-force model; no camera/ArUco or fuzzy controller.")

    physics_client = p.connect(p.GUI)
    if physics_client < 0:
        raise RuntimeError("PyBullet GUI connection failed.")

    all_rows, summaries = [], []
    try:
        trial_number = 0
        for force in DISTURBANCE_LEVELS:
            print("\\n" + "-" * 76)
            print(f"TESTING DISTURBANCE LEVEL: {force:.1f} N")
            print("-" * 76)
            for start in TRIAL_STARTS[:3]:
                trial_number += 1
                trial_rows, trial_summary = run_trial(trial_number, start, force)
                all_rows.extend(trial_rows)
                summaries.append(trial_summary)

        trial_path = Path.cwd() / TRIAL_CSV
        with trial_path.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "trial", "time_s", "stage", "x_m", "y_m", "z_m",
                "xy_error_m", "speed_m_s", "roll_rad", "pitch_rad",
                "yaw_rad", "tilt_deg",
                "motor1_N", "motor2_N", "motor3_N", "motor4_N"
            ])
            writer.writerows(all_rows)

        summary_path = Path.cwd() / SUMMARY_CSV
        with summary_path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(summaries[0].keys()))
            writer.writeheader()
            writer.writerows(summaries)

        success_count = sum(item["status"] == "SUCCESS" for item in summaries)
        recoveries = [item["recovery_time_s"] for item in summaries
                      if item["recovery_time_s"] != ""]
        avg_recovery = float(np.mean(recoveries)) if recoveries else float("nan")
        avg_final_error = float(np.mean(
            [item["final_xy_error_m"] for item in summaries]))
        max_tilt_all = max(item["max_tilt_deg"] for item in summaries)

        print("\\n" + "=" * 76)
        print("HASIL PENGUJIAN V4.0.4")
        print("=" * 76)
        print(f"Jumlah trial berhasil : {success_count}/{len(summaries)}")
        print(f"Success rate          : {100.0 * success_count / len(summaries):.1f}%")
        print(f"Rata-rata recovery    : {avg_recovery:.3f} s")
        print(f"Rata-rata error akhir : {avg_final_error:.4f} m")
        print(f"Sudut tilt maksimum   : {max_tilt_all:.2f} deg")
        print("\\nRINGKASAN PER TINGKAT GANGGUAN")
        for force in DISTURBANCE_LEVELS:
            group = [item for item in summaries
                     if item["disturbance_force_N"] == force]
            group_success = sum(item["status"] == "SUCCESS" for item in group)
            group_recovery = [item["recovery_time_s"] for item in group
                              if item["recovery_time_s"] != ""]
            mean_recovery = (float(np.mean(group_recovery))
                             if group_recovery else float("nan"))
            mean_dist_error = float(np.mean(
                [item["max_disturbance_xy_error_m"] for item in group]))
            print(f"{force:.1f} N: success={group_success}/{len(group)} | "
                  f"mean disturbance XY={mean_dist_error:.3f} m | "
                  f"mean recovery={mean_recovery:.3f} s")

        print(f"Data detail CSV       : {trial_path}")
        print(f"Ringkasan CSV         : {summary_path}")
        print("Tutup jendela PyBullet untuk mengakhiri program.")
        print("Catatan: hasil aktual ditentukan oleh eksekusi simulasi di komputer Anda.")
        while p.isConnected():
            time.sleep(0.2)
            try:
                p.getConnectionInfo()
            except Exception:
                break
    finally:
        if p.isConnected():
            p.disconnect()


if __name__ == "__main__":
    main()
