import sqlite3

import rclpy

from rclpy.node import Node
from std_msgs.msg import String

from drone_docking_nodes.message_utils import validate_message
from drone_docking_nodes.storage import (
    initialize_database,
    save_message
)


class DockSearchSubscriber(Node):

    def __init__(self):
        super().__init__("dock_search_subscriber")

        initialize_database()

        self.subscription = self.create_subscription(
            String,
            "/telemetry/dock_search",
            self.callback,
            10
        )

        self.get_logger().info(
            "Dock Search Subscriber siap menerima data"
        )

    def callback(self, msg):

        payload = validate_message(
            self,
            msg.data,
            "dock_detection"
        )

        if payload is None:
            return

        try:
            saved = save_message(payload)

        except sqlite3.Error as error:
            self.get_logger().error(
                f"Gagal menyimpan Dock Search: {error}"
            )
            return

        if saved:
            self.get_logger().info(
                "Dock Search berhasil disimpan ke SQLite"
            )
        else:
            self.get_logger().warning(
                "Dock Search event sudah pernah diterima"
            )

        data = payload["data"]

        self.get_logger().info(
            f"Confidence: {data.get('confidence')}"
        )

        self.get_logger().info(
            f"Dock Color: {data.get('dock_color')}"
        )

        self.get_logger().info(
            f"Detection Status: {data.get('detection_status')}"
        )


def main(args=None):

    rclpy.init(args=args)

    node = DockSearchSubscriber()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
