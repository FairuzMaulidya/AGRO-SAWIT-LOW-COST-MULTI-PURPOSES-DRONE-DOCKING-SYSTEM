
import json
from uuid import uuid4
from datetime import datetime, timezone

import rclpy

from rclpy.node import Node
from std_msgs.msg import String


class DummyPublisher(Node):

    def __init__(self):
        super().__init__("drone_docking_dummy_publisher")

        self.station_id = "DOCK-003"

        self.environment_pub = self.create_publisher(
            String,
            "/dock/DOCK_003/environment",
            10
        )

        self.lora_pub = self.create_publisher(
            String,
            "/dock/DOCK_003/lora",
            10
        )

        self.dock_search_pub = self.create_publisher(
            String,
            "/dock/DOCK_003/dock_search",
            10
        )

        self.timer = self.create_timer(
            5.0,
            self.publish_data
        )

        self.get_logger().info(
            "Dummy Publisher berhasil dijalankan"
        )

    def create_envelope(self, module, data):

        return {
            "event_id": str(uuid4()),
            "station_id": self.station_id,
            "module": module,
            "data": data,
            "recorded_at": datetime.now(
                timezone.utc
            ).isoformat().replace("+00:00", "Z")
        }

    def publish_message(self, publisher, payload):

        msg = String()
        msg.data = json.dumps(payload)

        publisher.publish(msg)

        self.get_logger().info(
            f"Published {payload['module']} | "
            f"Event: {payload['event_id']}"
        )

    def publish_data(self):

        environment = self.create_envelope(
            "environmental",
            {
                "temperature": 30.5,
                "humidity": 75,
                "lux": 850,
                "flight_assessment": {
                    "decision": "safe_to_fly"
                }
            }
        )

        lora = self.create_envelope(
            "lora",
            {
                "snr": 9.6,
                "rssi": -55,
                "peer_dock_full": False,
                "delivery_status": "delivered",
                "peer_station_id": "DOCK-001",
                "communication_status": "connected"
            }
        )

        dock_search = self.create_envelope(
            "dock_detection",
            {
                "confidence": 1.0,
                "dock_color": "yellow",
                "detection_status": "detected"
            }
        )

        self.publish_message(
            self.environment_pub,
            environment
        )

        self.publish_message(
            self.lora_pub,
            lora
        )

        self.publish_message(
            self.dock_search_pub,
            dock_search
        )


def main(args=None):

    rclpy.init(args=args)

    node = DummyPublisher()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
