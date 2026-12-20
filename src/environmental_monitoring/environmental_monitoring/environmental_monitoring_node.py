import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json


class EnvironmentalMonitoring(Node):

    def __init__(self):
        super().__init__('environmental_monitoring')

        self.subscription = self.create_subscription(
            String,
            '/environmental_data',
            self.monitoring_callback,
            10
        )

        self.get_logger().info(
            'Environmental Monitoring Subscriber Started'
        )

    def monitoring_callback(self, msg):

        try:
            payload = json.loads(msg.data)

            event_id = payload['event_id']
            station_id = payload['station_id']
            data = payload['data']

            self.get_logger().info(
                '\n' + json.dumps({
                    'event_id': event_id,
                    'station_id': station_id,
                    'module': payload['module'],
                    'data': data,
                    'recorded_at': payload['recorded_at']
                }, indent=4)
            )

        except Exception as error:
            self.get_logger().error(
                f'Error processing environmental data: {error}'
            )


def main(args=None):

    rclpy.init(args=args)

    node = EnvironmentalMonitoring()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
