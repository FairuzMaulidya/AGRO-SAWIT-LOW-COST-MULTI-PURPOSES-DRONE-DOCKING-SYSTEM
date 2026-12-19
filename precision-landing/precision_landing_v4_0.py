"""
Precision Landing V4.0
----------------------
Prototype simulasi 3D menggunakan PyBullet.

Fitur:
- Lingkungan 3D dengan gravitasi dan lantai.
- Model visual quadcopter sederhana.
- Landing pad dengan pola marker visual.
- Kendali posisi otomatis menggunakan PD controller sederhana.
- Urutan takeoff -> hover -> bergerak ke landing pad -> descend -> landed.
- Menyimpan ringkasan hasil simulasi ke CSV.

Catatan:
V4.0 adalah fondasi simulasi fisika 3D. Pola marker pada landing pad masih
visual placeholder, belum dibaca oleh OpenCV/ArUco. Kendali PD juga belum
menggantikan fuzzy logic capstone; integrasi kamera, ArUco, fuzzy logic,
dan model motor quadcopter akan dikembangkan pada versi berikutnya.
"""

import csv
import math
import time
from pathlib import Path

import pybullet as p
import pybullet_data


# ============================================================
# KONFIGURASI SIMULASI
# ============================================================

TIME_STEP = 1.0 / 240.0
GRAVITY = -9.81
DRONE_MASS = 1.20

START_POSITION = (-2.0, -1.2, 0.30)
TAKEOFF_HEIGHT = 1.50

LANDING_PAD_XY = (0.0, 0.0)
PAD_TOP_Z = 0.16
DRONE_TARGET_Z = 0.225

SIMULATION_TIMEOUT = 45.0
OUTPUT_CSV = "precision_landing_v4_0_summary.csv"

# Gain PD awal untuk prototipe point-mass 3D.
KP_XY = 3.0
KD_XY = 2.2
KP_Z = 9.0
KD_Z = 4.5

MAX_HORIZONTAL_ACCEL = 4.0
MAX_VERTICAL_ACCEL = 5.0

# Kriteria landing awal (akan dievaluasi lagi setelah pengujian).
LANDING_XY_TOLERANCE = 0.12
LANDING_Z_TOLERANCE = 0.08
LANDING_SPEED_TOLERANCE = 0.25
STABLE_TIME_REQUIRED = 1.0


# ============================================================
# FUNGSI BANTU
# ============================================================

def clamp(value, lower, upper):
    return max(lower, min(upper, value))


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


def create_landing_marker(center_xy, surface_z):
    """Membuat pola kotak hitam-putih 4x4 sebagai placeholder visual."""
    tile_size = 0.075
    marker_size = tile_size * 4

    # Alas putih marker.
    create_box(
        (center_xy[0], center_xy[1], surface_z + 0.004),
        (marker_size / 2, marker_size / 2, 0.002),
        (0.96, 0.96, 0.96, 1.0)
    )

    # Pola hitam 4x4 sederhana. Ini bukan generator ArUco resmi.
    pattern = [
        [1, 1, 1, 1],
        [1, 0, 0, 1],
        [1, 0, 1, 1],
        [1, 1, 0, 1],
    ]

    for row in range(4):
        for col in range(4):
            if pattern[row][col] == 1:
                x = center_xy[0] + (col - 1.5) * tile_size
                y = center_xy[1] + (1.5 - row) * tile_size
                create_box(
                    (x, y, surface_z + 0.007),
                    (tile_size * 0.46, tile_size * 0.46, 0.002),
                    (0.025, 0.025, 0.025, 1.0)
                )


def create_drone(position):
    """Membuat satu rigid body drone dengan empat rotor visual fixed-link."""
    base_collision = p.createCollisionShape(
        p.GEOM_BOX,
        halfExtents=[0.18, 0.14, 0.055]
    )
    base_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[0.18, 0.14, 0.055],
        rgbaColor=[0.12, 0.22, 0.34, 1.0]
    )

    rotor_visual = p.createVisualShape(
        p.GEOM_CYLINDER,
        radius=0.105,
        length=0.018,
        rgbaColor=[0.12, 0.12, 0.12, 0.85]
    )

    arm_visual = p.createVisualShape(
        p.GEOM_BOX,
        halfExtents=[0.22, 0.025, 0.018],
        rgbaColor=[0.75, 0.78, 0.82, 1.0]
    )

    # Rotor dipasang sebagai fixed link pada empat sudut.
    link_positions = [
        [0.27, 0.22, 0.025],
        [0.27, -0.22, 0.025],
        [-0.27, 0.22, 0.025],
        [-0.27, -0.22, 0.025],
    ]

    drone_id = p.createMultiBody(
        baseMass=DRONE_MASS,
        baseCollisionShapeIndex=base_collision,
        baseVisualShapeIndex=base_visual,
        basePosition=position,
        linkMasses=[0.0, 0.0, 0.0, 0.0],
        linkCollisionShapeIndices=[-1, -1, -1, -1],
        linkVisualShapeIndices=[
            rotor_visual, rotor_visual, rotor_visual, rotor_visual
        ],
        linkPositions=link_positions,
        linkOrientations=[[0, 0, 0, 1]] * 4,
        linkInertialFramePositions=[[0, 0, 0]] * 4,
        linkInertialFrameOrientations=[[0, 0, 0, 1]] * 4,
        linkParentIndices=[0, 0, 0, 0],
        linkJointTypes=[p.JOINT_FIXED] * 4,
        linkJointAxis=[[0, 0, 1]] * 4
    )

    # Dua visual arm statis sebagai child link tambahan tidak diperlukan
    # untuk fisika; rotor dan body sudah cukup untuk prototipe awal.
    p.changeDynamics(
        drone_id,
        -1,
        lateralFriction=0.8,
        linearDamping=0.08,
        angularDamping=0.15
    )
    return drone_id


def set_status(text, position):
    p.addUserDebugText(
        text,
        [position[0], position[1], position[2] + 0.55],
        textColorRGB=[0.05, 0.05, 0.05],
        textSize=1.3,
        lifeTime=0.15
    )


def save_summary(status, elapsed, final_position, final_error, max_error):
    output_path = Path(__file__).resolve().parent / OUTPUT_CSV
    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([
            "version",
            "status",
            "simulation_time_s",
            "final_x_m",
            "final_y_m",
            "final_z_m",
            "final_xy_error_m",
            "max_xy_error_m",
        ])
        writer.writerow([
            "V4.0",
            status,
            round(elapsed, 3),
            round(final_position[0], 4),
            round(final_position[1], 4),
            round(final_position[2], 4),
            round(final_error, 4),
            round(max_error, 4),
        ])
    print(f"\nRingkasan tersimpan: {output_path}")


# ============================================================
# PROGRAM UTAMA
# ============================================================

def main():
    print("=" * 60)
    print("PRECISION LANDING V4.0 - SIMULASI 3D")
    print("=" * 60)
    print("Mode: GUI 3D | Kendali: PD posisi sederhana")
    print("Urutan: TAKEOFF -> HOVER -> ALIGN -> DESCEND -> LANDED")

    physics_client = p.connect(p.GUI)
    if physics_client < 0:
        raise RuntimeError(
            "PyBullet GUI gagal dibuka. Periksa dukungan GUI/ display WSL."
        )

    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, GRAVITY)
    p.setTimeStep(TIME_STEP)
    p.setRealTimeSimulation(0)
    p.resetDebugVisualizerCamera(
        cameraDistance=5.5,
        cameraYaw=45,
        cameraPitch=-28,
        cameraTargetPosition=[-0.3, -0.2, 0.6]
    )

    # Lantai.
    p.loadURDF("plane.urdf")

    # Landing pad di pusat koordinat.
    create_box(
        (LANDING_PAD_XY[0], LANDING_PAD_XY[1], 0.08),
        [0.65, 0.65, 0.08],
        [0.18, 0.42, 0.25, 1.0]
    )
    create_landing_marker(LANDING_PAD_XY, PAD_TOP_Z)

    # Penanda pusat target.
    p.addUserDebugText(
        "LANDING PAD",
        [0.0, -0.85, 0.25],
        textColorRGB=[0.05, 0.25, 0.08],
        textSize=1.5
    )

    drone_id = create_drone(START_POSITION)

    # Tahapan misi otomatis.
    mission = [
        ("TAKEOFF", (START_POSITION[0], START_POSITION[1], TAKEOFF_HEIGHT), 3.0),
        ("ALIGN", (0.0, 0.0, TAKEOFF_HEIGHT), 3.0),
        ("HOVER", (0.0, 0.0, TAKEOFF_HEIGHT), 1.5),
        ("DESCEND", (0.0, 0.0, DRONE_TARGET_Z), 8.0),
    ]

    stage_index = 0
    stage_start_time = 0.0
    stage_name, target_position, stage_duration = mission[stage_index]

    simulation_time = 0.0
    max_xy_error = 0.0
    stable_time = 0.0
    status = "TIMEOUT"
    landed = False
    wall_start = time.time()

    try:
        while simulation_time < SIMULATION_TIMEOUT:
            position, orientation = p.getBasePositionAndOrientation(drone_id)
            linear_velocity, angular_velocity = p.getBaseVelocity(drone_id)

            x, y, z = position
            vx, vy, vz = linear_velocity

            # Error terhadap target tahap aktif.
            ex = target_position[0] - x
            ey = target_position[1] - y
            ez = target_position[2] - z

            xy_error = math.sqrt(ex * ex + ey * ey)
            max_xy_error = max(max_xy_error, xy_error)

            # PD controller translasi sederhana.
            ax = KP_XY * ex - KD_XY * vx
            ay = KP_XY * ey - KD_XY * vy
            az = KP_Z * ez - KD_Z * vz

            ax = clamp(ax, -MAX_HORIZONTAL_ACCEL, MAX_HORIZONTAL_ACCEL)
            ay = clamp(ay, -MAX_HORIZONTAL_ACCEL, MAX_HORIZONTAL_ACCEL)
            az = clamp(az, -MAX_VERTICAL_ACCEL, MAX_VERTICAL_ACCEL)

            # Kompensasi gravitasi pada sumbu Z.
            force = [
                DRONE_MASS * ax,
                DRONE_MASS * ay,
                DRONE_MASS * (GRAVITY * -1.0 + az)
            ]

            p.applyExternalForce(
                drone_id,
                -1,
                force,
                position,
                p.WORLD_FRAME
            )

            # Perpindahan tahap berdasarkan durasi dan kedekatan target.
            stage_elapsed = simulation_time - stage_start_time
            close_to_target = (
                xy_error < 0.18
                and abs(ez) < 0.18
                and math.sqrt(vx * vx + vy * vy + vz * vz) < 0.45
            )

            if stage_elapsed >= stage_duration and (
                close_to_target or stage_name == "HOVER"
            ):
                if stage_index < len(mission) - 1:
                    stage_index += 1
                    stage_start_time = simulation_time
                    stage_name, target_position, stage_duration = mission[stage_index]
                    print(
                        f"[{simulation_time:6.2f}s] Tahap berikutnya: {stage_name}"
                    )

            # Pemeriksaan landing pada tahap DESCEND.
            if stage_name == "DESCEND":
                pad_error = math.sqrt(
                    (x - LANDING_PAD_XY[0]) ** 2
                    + (y - LANDING_PAD_XY[1]) ** 2
                )
                speed = math.sqrt(vx * vx + vy * vy + vz * vz)

                at_landing_height = abs(z - DRONE_TARGET_Z) <= LANDING_Z_TOLERANCE
                centered = pad_error <= LANDING_XY_TOLERANCE
                slow_enough = speed <= LANDING_SPEED_TOLERANCE

                if centered and at_landing_height and slow_enough:
                    stable_time += TIME_STEP
                else:
                    stable_time = 0.0

                if stable_time >= STABLE_TIME_REQUIRED:
                    landed = True
                    status = "SUCCESS"
                    print(
                        f"[{simulation_time:6.2f}s] LANDING BERHASIL "
                        f"| XY error: {pad_error:.3f} m | speed: {speed:.3f} m/s"
                    )
                    break

            set_status(
                f"{stage_name} | XY error: {xy_error:.2f} m",
                position
            )

            p.stepSimulation()
            time.sleep(TIME_STEP)
            simulation_time += TIME_STEP

        if not landed:
            print("\nSimulasi selesai tanpa memenuhi kriteria landing.")
            print("Status: TIMEOUT / LANDING BELUM TERVERIFIKASI")

        final_position, _ = p.getBasePositionAndOrientation(drone_id)
        final_xy_error = math.sqrt(
            (final_position[0] - LANDING_PAD_XY[0]) ** 2
            + (final_position[1] - LANDING_PAD_XY[1]) ** 2
        )

        save_summary(
            status,
            simulation_time,
            final_position,
            final_xy_error,
            max_xy_error
        )

        print("\nHASIL V4.0")
        print(f"Status            : {status}")
        print(f"Waktu simulasi    : {simulation_time:.2f} s")
        print(
            "Posisi akhir      : "
            f"X={final_position[0]:.3f}, "
            f"Y={final_position[1]:.3f}, "
            f"Z={final_position[2]:.3f} m"
        )
        print(f"Error XY akhir    : {final_xy_error:.3f} m")
        print(f"Error XY maksimum : {max_xy_error:.3f} m")
        print("\nTutup jendela PyBullet untuk mengakhiri program.")

        # Biarkan jendela terbuka agar hasil dapat diamati.
        while p.isConnected():
            p.stepSimulation()
            time.sleep(TIME_STEP)

    except KeyboardInterrupt:
        print("\nSimulasi dihentikan oleh pengguna.")
    finally:
        if p.isConnected():
            p.disconnect()


if __name__ == "__main__":
    main()
