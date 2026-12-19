import asyncio
import json

import rclpy
import websockets

from rclpy.node import Node
from std_msgs.msg import String

ROSBRIDGE_CONNECTIONS = {
    "laptop": {
        "url": "ws://100.95.56.101:9090",
        "topics": {
            "/telemetry/dock_search": "/telemetry/dock_search",
        },
    },

    "zahwa": {
        "url": "ws://100.108.176.31:9090",
        "topics": {
            "/telemetry/environment": "/telemetry/environment",
        },
    },
}

class RosbridgeClient(Node):

    def __init__(self):
        super().__init__("rosbridge_client")

        # External WebSocket topic -> internal ROS 2 topic
        self.source_to_target = {}

        # Internal ROS 2 topic -> Publisher
        self.topic_publishers = {}

        for config in ROSBRIDGE_CONNECTIONS.values():

            for source_topic, target_topic in config["topics"].items():

                self.source_to_target[source_topic] = target_topic

                if target_topic not in self.topic_publishers:

                    self.topic_publishers[target_topic] = (
                        self.create_publisher(
                            String,
                            target_topic,
                            10
                        )
                    )

                    self.get_logger().info(
                        f"Publisher ready: {target_topic}"
                    )

    def forward_message(self, response, source_name):

        if response.get("op") != "publish":
            return

        source_topic = response.get("topic")

        if source_topic not in self.source_to_target:
            return

        ros_message = response.get("msg", {})
        data = ros_message.get("data")

        if not isinstance(data, str):
            self.get_logger().warning(
                f"[{source_name}] Expected std_msgs/String"
            )
            return

        # Validate JSON without changing original payload.
        try:
            payload = json.loads(data)

            if not isinstance(payload, dict):
                raise ValueError("Expected JSON object")

            required_fields = [
                "event_id",
                "station_id",
                "module",
                "data",
                "recorded_at",
            ]

            missing = [
                field for field in required_fields
                if field not in payload
            ]

            if missing:
                raise ValueError(
                    f"Missing fields: {missing}"
                )

            if not isinstance(payload["data"], dict):
                raise ValueError(
                    "Payload data must be an object"
                )

        except (json.JSONDecodeError, ValueError) as error:

            self.get_logger().error(
                f"[{source_name}] Invalid telemetry: {error}"
            )
            return

        # Preserve the original JSON string.
        outgoing = String()
        outgoing.data = data

        target_topic = self.source_to_target[source_topic]

        self.topic_publishers[target_topic].publish(outgoing)

        self.get_logger().info(
            f"[{source_name}] Forwarded "
            f"{source_topic} -> {target_topic} "
            f"event_id={payload['event_id']}"
        )


# =====================================================
# WEBSOCKET CONNECTION
# =====================================================

async def connect_to_rosbridge(node, source_name, config):

    url = config["url"]
    topics = config["topics"]

    while rclpy.ok():

        try:
            node.get_logger().info(
                f"[{source_name}] Connecting to {url}"
            )

            async with websockets.connect(
                url,
                ping_interval=20,
                ping_timeout=20,
                open_timeout=10,
                close_timeout=5,
                max_size=1048576,
            ) as websocket:

                node.get_logger().info(
                    f"[{source_name}] Connected successfully"
                )

                # Subscribe to external WebSocket topics.
                for source_topic in topics:

                    request = {
                        "op": "subscribe",
                        "topic": source_topic,
                        "type": "std_msgs/msg/String",
                        "queue_length": 10,
                    }

                    await websocket.send(
                        json.dumps(request)
                    )

                    node.get_logger().info(
                        f"[{source_name}] Subscribed: {source_topic}"
                    )

                # Receive messages continuously.
                async for raw_message in websocket:

                    try:
                        response = json.loads(raw_message)

                        node.forward_message(
                            response,
                            source_name
                        )

                    except json.JSONDecodeError:

                        node.get_logger().warning(
                            f"[{source_name}] Invalid WebSocket JSON"
                        )

        except asyncio.CancelledError:
            raise

        except Exception as error:

            if not rclpy.ok():
                break

            node.get_logger().warning(
                f"[{source_name}] Connection unavailable: {error}"
            )

            node.get_logger().info(
                f"[{source_name}] Reconnecting in 10 seconds..."
            )

            await asyncio.sleep(10)


# =====================================================
# MAIN
# =====================================================

async def run_connections(node):

    tasks = [
        connect_to_rosbridge(node, source_name, config)
        for source_name, config in ROSBRIDGE_CONNECTIONS.items()
    ]

    await asyncio.gather(*tasks)


def main():

    rclpy.init()

    node = RosbridgeClient()

    try:
        asyncio.run(run_connections(node))

    except KeyboardInterrupt:
        node.get_logger().info(
            "Rosbridge Client stopped."
        )

    finally:
        node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
