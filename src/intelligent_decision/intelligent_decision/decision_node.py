import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json


class IntelligentDecisionNode(Node):

    def __init__(self):

        super().__init__('intelligent_decision_node')

        # Subscriber Environmental Monitoring
        self.subscription = self.create_subscription(
            String,
            '/environmental_data',
            self.environment_callback,
            10
        )

        # Publisher Intelligent Decision
        self.publisher = self.create_publisher(
            String,
            '/intelligent_decision',
            10
        )

        # Environmental Threshold
        self.MAX_TEMPERATURE = 40.0
        self.MAX_HUMIDITY = 90.0
        self.MIN_LUX = 100.0

        self.get_logger().info(
            'Intelligent Decision Node Started'
        )

        self.get_logger().info(
            'Environmental Based Decision System Active'
        )

    def environment_callback(self, msg):

        try:

            # Membaca payload Environmental Monitoring
            payload = json.loads(msg.data)

            station_id = payload['station_id']
            data = payload['data']

            temperature = float(data['temperature'])
            humidity = float(data['humidity'])
            lux = float(data['lux'])

            recorded_at = payload.get('recorded_at', None)

            # =================================
            # RULE-BASED DECISION
            # =================================

            if (
                temperature >= self.MAX_TEMPERATURE
                or humidity >= self.MAX_HUMIDITY
                or lux < self.MIN_LUX
            ):

                decision = 'return_to_dock'

            else:

                decision = 'safe_to_fly'

            # =================================
            # OUTPUT PAYLOAD
            # =================================

            result = {

                'station_id': station_id,

                'module': 'intelligent_decision',

                'flight_assessment': {
                    'decision': decision
                },

                'environment': {
                    'temperature': temperature,
                    'humidity': humidity,
                    'lux': lux
                },

                'recorded_at': recorded_at
            }

            # Publish ROS 2
            output = String()
            output.data = json.dumps(result)

            self.publisher.publish(output)

            # Logging
            self.get_logger().info(
                '\n========== INTELLIGENT DECISION ==========\n'
                + json.dumps(result, indent=4)
                + '\n=========================================='
            )

        except Exception as error:

            self.get_logger().error(
                f'Decision Processing Error: {str(error)}'
            )


def main(args=None):

    rclpy.init(args=args)

    node = IntelligentDecisionNode()

    try:

        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:

        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
