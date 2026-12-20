import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from http.server import HTTPServer, BaseHTTPRequestHandler
import json
import threading
import math


class SensorHandler(BaseHTTPRequestHandler):

    def do_POST(self):

        if self.path != '/sensor':
            self.send_error(404)
            return

        try:
            # =================================
            # MEMBACA PAYLOAD ESP32
            # =================================

            length = int(self.headers.get('Content-Length', 0))

            raw_data = self.rfile.read(length)

            sensor_data = json.loads(
                raw_data.decode('utf-8')
            )

            station_id = sensor_data['station_id']
            module = sensor_data['module']

            data = sensor_data['data']

            temperature = float(data['temperature'])
            humidity = float(data['humidity'])
            lux = float(data['lux'])

            recorded_at = sensor_data['recorded_at']

            # =================================
            # VALIDASI PAYLOAD
            # =================================

            if module != 'environmental':
                raise ValueError('Invalid module')

            if not station_id:
                raise ValueError('Invalid station_id')

            if not all(
                math.isfinite(value)
                for value in [temperature, humidity, lux]
            ):
                raise ValueError('Invalid sensor values')

            if not 0 <= temperature <= 50:
                raise ValueError('Temperature out of range')

            if not 0 <= humidity <= 100:
                raise ValueError('Humidity out of range')

            if lux < 0:
                raise ValueError('Lux out of range')

            # =================================
            # GENERATE EVENT ID
            # =================================

            self.server.node.event_counter += 1

            event_id = (
                f"ENV-{self.server.node.event_counter:03d}"
            )

            sensor_data['event_id'] = event_id

            # =================================
            # PUBLISH KE ROS 2
            # =================================

            msg = String()

            msg.data = json.dumps(sensor_data)

            self.server.node.publisher.publish(msg)

            # =================================
            # INFORMASI SENSOR
            # =================================

            self.server.node.get_logger().info(
                f'Event ID    : {event_id} | '
                f'Station ID  : {station_id} | '
                f'Temperature : {temperature} C | '
                f'Humidity    : {humidity}% | '
                f'Light       : {lux} lux | '
                f'Recorded At : {recorded_at}'
            )

            # =================================
            # RESPONSE KE ESP32
            # =================================

            response = {
                'status': 'success',
                'event_id': event_id,
                'message': 'Data received'
            }

            self.send_response(200)

            self.send_header(
                'Content-Type',
                'application/json'
            )

            self.end_headers()

            self.wfile.write(
                json.dumps(response).encode('utf-8')
            )

        except Exception as error:

            self.server.node.get_logger().error(
                f'Payload Error: {str(error)}'
            )

            self.send_error(400, str(error))

    def log_message(self, format, *args):
        pass


class EnvironmentalHTTPBridge(Node):

    def __init__(self):

        super().__init__('environmental_http_bridge')

        # Event ID Counter
        self.event_counter = 0

        # ROS 2 Publisher
        self.publisher = self.create_publisher(
            String,
            '/environmental_data',
            10
        )

        self.get_logger().info(
            'Environmental HTTP Bridge listening on port 5000'
        )

        self.get_logger().info(
            'Event ID Generator Initialized: ENV-001'
        )


def main(args=None):

    rclpy.init(args=args)

    node = EnvironmentalHTTPBridge()

    server = HTTPServer(
        ('0.0.0.0', 5000),
        SensorHandler
    )

    server.node = node

    server_thread = threading.Thread(
        target=server.serve_forever,
        daemon=True
    )

    server_thread.start()

    try:

        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:

        server.shutdown()
        server.server_close()

        node.destroy_node()

        rclpy.shutdown()


if __name__ == '__main__':
    main()
