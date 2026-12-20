import sys
import math
import json
import uuid
from pathlib import Path
from datetime import datetime, timezone
from collections import deque

import pygame
import cv2
import requests
import numpy as np
import rclpy

from rclpy.node import Node
from std_msgs.msg import String

PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from detection.webcam_detection import deteksi_dock
from intelligence.dock_selection import pilih_dock, DOCKS


CAMERA_URL = "http://172.24.224.1:5000/video"

WIDTH = 900
HEIGHT = 650

DRONE_SPEED = 2.5
CONFIDENCE_MINIMUM = 0.65
JUMLAH_VOTE_MINIMUM = 8

DOCK_COLORS = {
    "DOCK-001": (255, 0, 0),
    "DOCK-002": (0, 0, 255),
    "DOCK-003": (255, 220, 0)
}

DOCK_COLOR_NAMES = {
    "DOCK-001": "red",
    "DOCK-002": "blue",
    "DOCK-003": "yellow"
}

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
GREEN = (0, 180, 0)
RED = (255, 0, 0)


class DockSearchPublisher(Node):

    def __init__(self):
        super().__init__("drone_dock_search_publisher")

        self.publisher = self.create_publisher(
            String,
            "/telemetry/dock_search",
            10
        )

    def send(self, dock_id, confidence):

        payload = {
            "event_id": str(uuid.uuid4()),
            "station_id": dock_id,
            "module": "dock_detection",
            "data": {
                "dock_id": dock_id,
                "confidence": float(confidence),
                "dock_color": DOCK_COLOR_NAMES.get(
                    dock_id, "unknown"
                ),
                "detection_status": "detected"
            },
            "recorded_at": datetime.now(
                timezone.utc
            ).isoformat()
        }

        message = String()
        message.data = json.dumps(payload)

        self.publisher.publish(message)

        rclpy.spin_once(self, timeout_sec=0.1)

        self.get_logger().info(
            "Dock Search telemetry dipublish: "
            + message.data
        )


class MJPEGCamera:

    def __init__(self, url):

        self.response = requests.get(
            url,
            stream=True,
            timeout=10
        )

        self.response.raise_for_status()

        self.iterator = self.response.iter_content(
            chunk_size=4096
        )

        self.buffer = b""

    def read(self):

        while True:

            start = self.buffer.find(b"\xff\xd8")
            end = self.buffer.find(b"\xff\xd9")

            if start >= 0 and end > start:

                jpg = self.buffer[start:end + 2]
                self.buffer = self.buffer[end + 2:]

                frame = cv2.imdecode(
                    np.frombuffer(jpg, dtype=np.uint8),
                    cv2.IMREAD_COLOR
                )

                if frame is not None:
                    return True, frame

            try:
                self.buffer += next(self.iterator)

            except StopIteration:
                return False, None

    def release(self):
        self.response.close()


def validasi_warna(frame, box, dock_id):

    x1, y1, x2, y2 = map(int, box)

    roi = frame[y1:y2, x1:x2]

    if roi.size == 0:
        return False

    hsv = cv2.cvtColor(
        roi,
        cv2.COLOR_BGR2HSV
    )

    mask_valid = cv2.inRange(
        hsv,
        (0, 50, 35),
        (179, 255, 255)
    )

    mask_merah1 = cv2.inRange(
        hsv,
        (0, 50, 35),
        (12, 255, 255)
    )

    mask_merah2 = cv2.inRange(
        hsv,
        (168, 50, 35),
        (179, 255, 255)
    )

    mask_merah = cv2.bitwise_or(
        mask_merah1,
        mask_merah2
    )

    mask_kuning = cv2.inRange(
        hsv,
        (15, 50, 35),
        (42, 255, 255)
    )

    mask_biru = cv2.inRange(
        hsv,
        (85, 50, 30),
        (140, 255, 255)
    )

    mask_warna = {
        "DOCK-001": mask_merah,
        "DOCK-002": mask_biru,
        "DOCK-003": mask_kuning
    }

    total_piksel = cv2.countNonZero(mask_valid)

    if total_piksel == 0:
        return False

    piksel_sesuai = cv2.countNonZero(
        cv2.bitwise_and(
            mask_warna[dock_id],
            mask_valid
        )
    )

    rasio = piksel_sesuai / total_piksel

    return rasio >= 0.20


def filter_deteksi(frame, hasil_deteksi):

    hasil_valid = {}

    for dock_id, data in hasil_deteksi.items():

        confidence = data["confidence"]
        box = data["box"]

        if dock_id not in DOCK_COLORS:
            continue

        if confidence < CONFIDENCE_MINIMUM:
            continue

        if not validasi_warna(frame, box, dock_id):
            continue

        hasil_valid[dock_id] = data

    return hasil_valid


def gambar_dock(screen, font):

    for dock_id, dock in DOCKS.items():

        x, y = dock["position"]
        warna = DOCK_COLORS[dock_id]

        pygame.draw.circle(
            screen,
            warna,
            (x, y),
            35
        )

        pygame.draw.circle(
            screen,
            BLACK,
            (x, y),
            35,
            2
        )

        label = font.render(
            dock_id,
            True,
            BLACK
        )

        screen.blit(
            label,
            (x - 40, y + 45)
        )


def gambar_drone(screen, font, x, y):

    pygame.draw.circle(
        screen,
        GREEN,
        (int(x), int(y)),
        18
    )

    pygame.draw.circle(
        screen,
        BLACK,
        (int(x), int(y)),
        18,
        2
    )

    label = font.render(
        "DRONE",
        True,
        BLACK
    )

    screen.blit(
        label,
        (int(x) - 25, int(y) + 25)
    )


def gerakkan_drone(x, y, target):

    target_x, target_y = target

    dx = target_x - x
    dy = target_y - y

    distance = math.sqrt(
        dx ** 2 + dy ** 2
    )

    if distance > DRONE_SPEED:

        x += (dx / distance) * DRONE_SPEED
        y += (dy / distance) * DRONE_SPEED

    else:

        x = target_x
        y = target_y

    return x, y, distance


def tentukan_target(
    hasil_deteksi,
    riwayat_deteksi,
    drone_x,
    drone_y
):

    if not hasil_deteksi:

        riwayat_deteksi.append(None)
        return None

    hasil_pilihan = pilih_dock(
        hasil_deteksi,
        (drone_x, drone_y)
    )

    if hasil_pilihan is None:

        riwayat_deteksi.append(None)
        return None

    dock_id = hasil_pilihan["dock_id"]

    riwayat_deteksi.append(dock_id)

    jumlah_suara = {}

    for item in riwayat_deteksi:

        if item is not None:

            jumlah_suara[item] = (
                jumlah_suara.get(item, 0) + 1
            )

    if not jumlah_suara:
        return None

    dock_terbanyak = max(
        jumlah_suara,
        key=jumlah_suara.get
    )

    if jumlah_suara[dock_terbanyak] >= JUMLAH_VOTE_MINIMUM:
        return dock_terbanyak

    return None


def main():

    rclpy.init()

    ros_node = DockSearchPublisher()

    pygame.init()

    screen = pygame.display.set_mode(
        (WIDTH, HEIGHT)
    )

    pygame.display.set_caption(
        "Drone Dock Searching Simulation"
    )

    clock = pygame.time.Clock()

    font = pygame.font.SysFont("Arial", 22)
    small_font = pygame.font.SysFont("Arial", 16)

    camera = None

    drone_x = 450
    drone_y = 325

    target_dock = None
    target_confidence = 0.0

    landing_success = False
    telemetry_sent = False
    telemetry_success = False

    riwayat_deteksi = deque(maxlen=12)

    try:

        print("Menghubungkan ke webcam Maslubi...")

        camera = MJPEGCamera(CAMERA_URL)

        print("Webcam berhasil terhubung.")
        print("Drone Dock Searching aktif.")
        print("Arahkan kamera ke bendera dock.")
        print("Tekan Q untuk keluar.")

        running = True

        while running:

            clock.tick(60)

            for event in pygame.event.get():

                if event.type == pygame.QUIT:
                    running = False

                if (
                    event.type == pygame.KEYDOWN
                    and event.key == pygame.K_q
                ):
                    running = False

            ret, frame = camera.read()

            if not ret:

                print("Gagal membaca webcam.")
                break

            hasil_deteksi = deteksi_dock(frame)

            hasil_valid = filter_deteksi(
                frame,
                hasil_deteksi
            )

            if not landing_success:

                target_baru = tentukan_target(
                    hasil_valid,
                    riwayat_deteksi,
                    drone_x,
                    drone_y
                )

                if (
                    target_baru is not None
                    and target_baru != target_dock
                ):

                    target_dock = target_baru

                    target_confidence = hasil_valid[
                        target_baru
                    ]["confidence"]

                    print(
                        "\nTarget drone:",
                        target_dock
                    )

                    print(
                        "Confidence:",
                        round(target_confidence, 3)
                    )

            screen.fill(WHITE)

            gambar_dock(screen, small_font)

            if target_dock is None:

                status = "Waiting for stable flag detection"
                warna_status = BLACK

            else:

                target_position = DOCKS[
                    target_dock
                ]["position"]

                if not landing_success:

                    drone_x, drone_y, distance = gerakkan_drone(
                        drone_x,
                        drone_y,
                        target_position
                    )

                    if distance <= DRONE_SPEED:

                        landing_success = True

                        print("\n================================")
                        print("DRONE BERHASIL LANDING!")
                        print("Dock:", target_dock)
                        print("Confidence:", target_confidence)
                        print("Mengirim telemetry ke ROS 2...")
                        print("================================")

                        try:

                            ros_node.send(
                                target_dock,
                                target_confidence
                            )

                            telemetry_sent = True
                            telemetry_success = True

                            print(
                                "TELEMETRY ROS 2 BERHASIL DIPUBLISH!"
                            )

                        except Exception as error:

                            telemetry_sent = True
                            telemetry_success = False

                            print(
                                "TELEMETRY ROS 2 GAGAL:",
                                error
                            )

                if landing_success:

                    if telemetry_success:

                        status = (
                            "LANDING SUCCESS: "
                            + target_dock
                            + " | ROS 2 PUBLISHED"
                        )

                        warna_status = GREEN

                    else:

                        status = (
                            "LANDING SUCCESS: "
                            + target_dock
                            + " | SEND FAILED"
                        )

                        warna_status = RED

                else:

                    status = (
                        "Drone moving to "
                        + target_dock
                    )

                    warna_status = BLACK

            status_text = font.render(
                status,
                True,
                warna_status
            )

            screen.blit(
                status_text,
                (100, 30)
            )

            gambar_drone(
                screen,
                small_font,
                drone_x,
                drone_y
            )

            y_info = 80

            for dock_id, data in hasil_valid.items():

                teks = (
                    f"{dock_id}: "
                    f"{data['confidence']:.2f}"
                )

                info = small_font.render(
                    teks,
                    True,
                    BLACK
                )

                screen.blit(
                    info,
                    (20, y_info)
                )

                y_info += 25

            if telemetry_sent:

                if telemetry_success:

                    telemetry_text = "ROS 2: DATA PUBLISHED"
                    telemetry_color = GREEN

                else:

                    telemetry_text = "ROS 2: SEND FAILED"
                    telemetry_color = RED

                telemetry_surface = small_font.render(
                    telemetry_text,
                    True,
                    telemetry_color
                )

                screen.blit(
                    telemetry_surface,
                    (20, 580)
                )

            preview = cv2.resize(
                frame,
                (240, 160)
            )

            preview = cv2.cvtColor(
                preview,
                cv2.COLOR_BGR2RGB
            )

            preview_surface = pygame.surfarray.make_surface(
                preview.swapaxes(0, 1)
            )

            screen.blit(
                preview_surface,
                (640, 470)
            )

            pygame.display.flip()

    except Exception as error:

        print("SIMULASI ERROR:", error)

    finally:

        if camera is not None:
            camera.release()

        ros_node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()

        pygame.quit()

        print("Drone Dock Searching dihentikan.")


if __name__ == "__main__":
    main()