
import httpx
import rclpy

from rclpy.node import Node

from drone_docking_nodes.storage import (
    get_pending_messages,
    mark_message_synced
)


DJANGO_BASE_URL = "http://100.116.63.100:8000"

ENDPOINTS = {
    "environmental": "/api/telemetry/environment/",
    "lora": "/api/telemetry/lora/",
    "dock_detection": "/api/telemetry/dock-search/"
}


class TelemetrySyncNode(Node):

    def __init__(self):
        super().__init__("telemetry_sync_service")

        self.client = httpx.Client(
            timeout=10.0
        )

        self.timer = self.create_timer(
            5.0,
            self.sync_pending_messages
        )

        self.get_logger().info(
            "Telemetry Sync Service berhasil dijalankan"
        )

    def sync_pending_messages(self):

        try:
            messages = get_pending_messages(limit=50)

        except Exception as error:
            self.get_logger().error(
                f"Gagal membaca SQLite: {error}"
            )
            return

        if not messages:
            return

        for payload in messages:

            module = payload["module"]

            endpoint = ENDPOINTS.get(module)

            if endpoint is None:
                self.get_logger().error(
                    f"Module tidak dikenal: {module}"
                )
                continue

            url = DJANGO_BASE_URL + endpoint

            try:
                response = self.client.post(
                    url,
                    json=payload
                )

                response.raise_for_status()

                marked = mark_message_synced(
                    payload["event_id"]
                )

                if marked:
                    self.get_logger().info(
                        f"Berhasil sinkronisasi: "
                        f"{module} | "
                        f"Event: {payload['event_id']}"
                    )

            except httpx.HTTPStatusError as error:

                self.get_logger().error(
                    f"Django menolak data "
                    f"{payload['event_id']} | "
                    f"HTTP {error.response.status_code} | "
                    f"{error.response.text[:300]}"
                )

            except httpx.RequestError as error:

                self.get_logger().warning(
                    f"Koneksi Django gagal. "
                    f"Data tetap pending: {error}"
                )

            except Exception as error:

                self.get_logger().error(
                    f"Proses sinkronisasi gagal: {error}"
                )


def main(args=None):

    rclpy.init(args=args)

    node = TelemetrySyncNode()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        node.client.close()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
