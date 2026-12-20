import json
import uuid
from pathlib import Path
from datetime import datetime, timezone

import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class DockSearchPublisher(Node):

    def __init__(self):
        super().__init__("dock_search_publisher")

        self.publisher_ = self.create_publisher(
            String,
            "/dock_search/telemetry",
            10
        )

        self.payload_path = (
            Path(__file__).resolve().parent / "telemetry_sample.json"
        )

        if not self.payload_path.exists():
            raise FileNotFoundError(
                f"File payload tidak ditemukan: {self.payload_path}"
            )

        with self.payload_path.open("r") as file:
            self.payload = json.load(file)

        self.timer = self.create_timer(1.0, self.publish_telemetry)

        self.get_logger().info(
            "Dock Search Publisher berhasil dijalankan."
        )
        self.get_logger().info(
            "Topic: /dock_search/telemetry"
        )

    def publish_telemetry(self):
        payload = self.payload.copy()

        payload["event_id"] = str(uuid.uuid4())
        payload["recorded_at"] = (
            datetime.now(timezone.utc)
            .isoformat()
            .replace("+00:00", "Z")
        )

        message = String()
        message.data = json.dumps(payload)

        self.publisher_.publish(message)

        self.get_logger().info(
            f"Telemetry terkirim: {payload['station_id']}"
        )


def main(args=None):
    rclpy.init(args=args)

    node = DockSearchPublisher()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
