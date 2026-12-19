
import sqlite3

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from drone_docking_nodes.message_utils import validate_message
from drone_docking_nodes.storage import (
    initialize_database,
    save_message,
)


class EnvironmentSubscriber(Node):

    def __init__(self):
        super().__init__("environment_subscriber")

        # Initialize local SQLite database
        initialize_database()

        # Subscribe to Environment telemetry topic
        self.subscription = self.create_subscription(
            String,
            "/telemetry/environment",
            self.callback,
            10,
        )

        self.get_logger().info(
            "Environment Subscriber siap menerima data "
            "dari /telemetry/environment"
        )

    def callback(self, msg: String):

        # Validate incoming telemetry payload
        payload = validate_message(
            self,
            msg.data,
            "environmental",
        )

        if payload is None:
            return

        # Save validated telemetry to SQLite
        try:
            saved = save_message(payload)

        except sqlite3.Error as error:
            self.get_logger().error(
                f"Gagal menyimpan Environment ke SQLite: {error}"
            )
            return

        if saved:
            self.get_logger().info(
                f"Environment berhasil disimpan: {payload['event_id']}"
            )
        else:
            self.get_logger().warning(
                f"Event sudah pernah diterima: {payload['event_id']}"
            )

        # Display received sensor data
        data = payload["data"]

        self.get_logger().info(
            f"Temperature: {data.get('temperature')}"
        )

        self.get_logger().info(
            f"Humidity: {data.get('humidity')}"
        )

        self.get_logger().info(
            f"Lux: {data.get('lux')}"
        )

        self.get_logger().info(
            f"Flight Assessment: {data.get('flight_assessment')}"
        )


def main(args=None):

    rclpy.init(args=args)

    node = EnvironmentSubscriber()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        node.get_logger().info(
            "Environment Subscriber dihentikan."
        )

    finally:
        node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
