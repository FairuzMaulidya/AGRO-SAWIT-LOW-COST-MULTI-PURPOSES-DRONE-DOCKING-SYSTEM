
import sqlite3

import rclpy

from rclpy.node import Node
from std_msgs.msg import String

from drone_docking_nodes.message_utils import validate_message
from drone_docking_nodes.storage import (
    initialize_database,
    save_message
)


class LoRaSubscriber(Node):

    def __init__(self):
        super().__init__("lora_subscriber")

        initialize_database()

        self.subscription = self.create_subscription(
            String,
            "/dock/DOCK_003/lora",
            self.callback,
            10
        )

        self.get_logger().info(
            "LoRa Subscriber siap menerima data"
        )

    def callback(self, msg):

        payload = validate_message(
            self,
            msg.data,
            "lora"
        )

        if payload is None:
            return

        try:
            saved = save_message(payload)

        except sqlite3.Error as error:
            self.get_logger().error(
                f"Gagal menyimpan LoRa: {error}"
            )
            return

        if saved:
            self.get_logger().info(
                "LoRa berhasil disimpan ke SQLite"
            )
        else:
            self.get_logger().warning(
                "LoRa event sudah pernah diterima"
            )

        data = payload["data"]

        self.get_logger().info(
            f"SNR: {data.get('snr')} | RSSI: {data.get('rssi')}"
        )

        self.get_logger().info(
            f"Peer Station: {data.get('peer_station_id')}"
        )

        self.get_logger().info(
            f"Peer Dock Full: {data.get('peer_dock_full')}"
        )

        self.get_logger().info(
            f"Delivery Status: {data.get('delivery_status')}"
        )

        self.get_logger().info(
            f"Communication: {data.get('communication_status')}"
        )


def main(args=None):

    rclpy.init(args=args)

    node = LoRaSubscriber()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
