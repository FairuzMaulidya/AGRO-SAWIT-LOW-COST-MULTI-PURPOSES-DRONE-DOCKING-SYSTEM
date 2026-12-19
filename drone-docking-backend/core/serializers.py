
from rest_framework import serializers

from .models import (
    DockingStation,
    Telemetry,
    Drone,
    Inspection,
)


class DockingStationSerializer(serializers.ModelSerializer):
    class Meta:
        model = DockingStation
        fields = [
            "id",
            "station_id",
            "station_name",
            "location",
            "marker_color",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]


class DroneSerializer(serializers.ModelSerializer):
    class Meta:
        model = Drone
        fields = [
            "id",
            "drone_id",
            "drone_name",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]


class DockingStationReferenceField(serializers.RelatedField):
    def to_internal_value(self, data):
        if data is None or str(data).strip() == "":
            raise serializers.ValidationError(
                "Station wajib diisi."
            )

        reference = str(data).strip()
        queryset = self.get_queryset()

        station = queryset.filter(
            station_id=reference
        ).first()

        if station is not None:
            return station

        if reference.isdigit():
            station = queryset.filter(
                pk=int(reference)
            ).first()

            if station is not None:
                return station

        raise serializers.ValidationError(
            f"Docking Station '{reference}' tidak ditemukan."
        )

    def to_representation(self, value):
        return value.station_id


class TelemetrySerializer(serializers.ModelSerializer):
    station = DockingStationReferenceField(
        queryset=DockingStation.objects.all()
    )

    station_id = serializers.CharField(
        source="station.station_id",
        read_only=True,
    )

    class Meta:
        model = Telemetry
        fields = [
            "id",
            "event_id",
            "station",
            "station_id",
            "module",
            "data",
            "recorded_at",
            "received_at",
        ]
        read_only_fields = [
            "id",
            "station_id",
            "received_at",
        ]

    def to_internal_value(self, data):
        normalized = data.copy()

        if (
            normalized.get("station") in (None, "")
            and normalized.get("station_id") not in (None, "")
        ):
            normalized["station"] = normalized["station_id"]

        return super().to_internal_value(normalized)

    def validate_event_id(self, value):
        if value == "":
            return None

        return value

    def validate_data(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                "Data telemetry harus berbentuk JSON object."
            )

        if not value:
            raise serializers.ValidationError(
                "Data telemetry tidak boleh kosong."
            )

        return value


class InspectionSerializer(serializers.ModelSerializer):
    drone_id = serializers.SlugRelatedField(
        source="drone",
        slug_field="drone_id",
        queryset=Drone.objects.all(),
        required=False,
        allow_null=True,
    )

    dock_id = serializers.SlugRelatedField(
        source="dock",
        slug_field="station_id",
        queryset=DockingStation.objects.all(),
        required=False,
        allow_null=True,
    )

    file_url = serializers.SerializerMethodField()

    class Meta:
        model = Inspection
        fields = [
            "id",
            "inspection_id",
            "file",
            "file_url",
            "source_type",
            "drone_id",
            "dock_id",
            "captured_at",
            "analysis_result",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "file_url",
            "created_at",
            "updated_at",
        ]

    def get_file_url(self, obj):
        request = self.context.get("request")

        if not obj.file:
            return None

        if request:
            return request.build_absolute_uri(obj.file.url)

        return obj.file.url

    def validate_inspection_id(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "inspection_id tidak boleh kosong."
            )

        return value

    def validate_analysis_result(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                "analysis_result harus berbentuk JSON object."
            )

        return value

    def validate_file(self, value):
        if value is None:
            return value

        content_type = getattr(value, "content_type", "")

        if content_type and content_type not in (
            "image/jpeg",
            "image/jpg",
        ):
            raise serializers.ValidationError(
                "File inspeksi harus berupa gambar JPEG."
            )

        if not value.name.lower().endswith((".jpg", ".jpeg")):
            raise serializers.ValidationError(
                "Ekstensi gambar harus .jpg atau .jpeg."
            )

        return value
