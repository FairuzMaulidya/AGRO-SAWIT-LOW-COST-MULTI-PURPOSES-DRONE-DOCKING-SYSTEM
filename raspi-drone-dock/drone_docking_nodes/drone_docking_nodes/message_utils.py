
import json
import uuid


def validate_message(node, raw_message, expected_module):
    try:
        payload = json.loads(raw_message)

    except json.JSONDecodeError as error:
        node.get_logger().error(f"JSON tidak valid: {error}")
        return None

    if not isinstance(payload, dict):
        node.get_logger().error("Payload harus berupa JSON object")
        return None

    # Normalisasi khusus Environment dari Ubuntu Humble
    if (
        expected_module == "environmental"
        and payload.get("module") == "intelligent_decision"
    ):
        required_fields = [
            "station_id",
            "environment",
            "recorded_at",
        ]

        missing = [
            field for field in required_fields
            if field not in payload
        ]

        if missing:
            node.get_logger().error(
                f"Field Environment tidak ditemukan: {missing}"
            )
            return None

        environment = payload["environment"]

        if not isinstance(environment, dict):
            node.get_logger().error(
                "Field environment harus berupa JSON object"
            )
            return None

        flight_assessment = payload.get("flight_assessment", {})

        if not isinstance(flight_assessment, dict):
            node.get_logger().error(
                "Field flight_assessment harus berupa JSON object"
            )
            return None

        # Pertahankan event_id dari publisher jika tersedia.
        # Jika belum tersedia, buat UUID di Raspberry Pi.
        event_id = payload.get("event_id") or str(uuid.uuid4())

        normalized_payload = {
            "event_id": event_id,
            "station_id": payload["station_id"],
            "module": "environmental",
            "data": {
                "temperature": environment.get("temperature"),
                "humidity": environment.get("humidity"),
                "lux": environment.get("lux"),
                "flight_assessment": flight_assessment,
            },
            "recorded_at": payload["recorded_at"],
        }

        node.get_logger().info(
            f"Environment dinormalisasi | Event: {event_id} | "
            f"Station: {payload['station_id']}"
        )

        return normalized_payload

    # Validasi standar untuk Environment, LoRa, dan Dock Search
    required_fields = [
        "event_id",
        "station_id",
        "module",
        "data",
        "recorded_at"
    ]

    missing = [
        field for field in required_fields
        if field not in payload
    ]

    if missing:
        node.get_logger().error(
            f"Field tidak ditemukan: {missing}"
        )
        return None

    if payload["module"] != expected_module:
        node.get_logger().warning(
            f"Module tidak sesuai: {payload['module']}"
        )
        return None

    if not isinstance(payload["data"], dict):
        node.get_logger().error(
            "Field data harus berupa JSON object"
        )
        return None

    node.get_logger().info(
        f"Data valid | Event: {payload['event_id']} | "
        f"Station: {payload['station_id']}"
    )

    return payload

