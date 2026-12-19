
from rest_framework import generics, status
from rest_framework.parsers import (
    JSONParser,
    MultiPartParser,
    FormParser,
)
from rest_framework.permissions import AllowAny
from rest_framework.authentication import TokenAuthentication
from rest_framework.response import Response

from .models import (
    DockingStation,
    Telemetry,
    Drone,
    Inspection,
)

from .serializers import (
    DockingStationSerializer,
    TelemetrySerializer,
    DroneSerializer,
    InspectionSerializer,
)

from .permissions import DashboardReadDeviceWritePermission


class DockingStationListAPIView(generics.ListCreateAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    queryset = DockingStation.objects.all().order_by("station_id")
    serializer_class = DockingStationSerializer


class DroneListCreateAPIView(generics.ListCreateAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    queryset = Drone.objects.all().order_by("drone_id")
    serializer_class = DroneSerializer


class TelemetryListCreateAPIView(generics.ListCreateAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    serializer_class = TelemetrySerializer

    def get_queryset(self):
        queryset = Telemetry.objects.select_related("station").all()

        station_id = self.request.query_params.get("station_id")
        module = self.request.query_params.get("module")

        if station_id:
            queryset = queryset.filter(station__station_id=station_id)

        if module:
            queryset = queryset.filter(module=module)

        return queryset.order_by("-recorded_at")

    def create(self, request, *args, **kwargs):
        event_id = request.data.get("event_id")
        incoming_module = request.data.get("module")

        if event_id:
            existing = Telemetry.objects.filter(
                event_id=event_id
            ).first()

            if existing:
                if (
                    incoming_module
                    and existing.module != incoming_module
                ):
                    return Response(
                        {
                            "detail": (
                                "event_id sudah digunakan "
                                "oleh module lain."
                            )
                        },
                        status=status.HTTP_409_CONFLICT,
                    )

                return Response(
                    self.get_serializer(existing).data,
                    status=status.HTTP_200_OK,
                )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )


class TelemetrySourceListCreateAPIView(generics.ListCreateAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    serializer_class = TelemetrySerializer
    module_name = None

    def get_queryset(self):
        queryset = Telemetry.objects.select_related(
            "station"
        ).filter(module=self.module_name)

        station_id = self.request.query_params.get("station_id")

        if station_id:
            queryset = queryset.filter(
                station__station_id=station_id
            )

        return queryset.order_by("-recorded_at")

    def create(self, request, *args, **kwargs):
        payload = request.data.copy()
        incoming_module = payload.get("module")

        if (
            incoming_module
            and incoming_module != self.module_name
        ):
            return Response(
                {
                    "detail": (
                        f"Endpoint ini hanya menerima module "
                        f"'{self.module_name}'."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload["module"] = self.module_name
        event_id = payload.get("event_id")

        if event_id:
            existing = Telemetry.objects.filter(
                event_id=event_id
            ).first()

            if existing:
                if existing.module != self.module_name:
                    return Response(
                        {
                            "detail": (
                                "event_id sudah digunakan "
                                "oleh module lain."
                            )
                        },
                        status=status.HTTP_409_CONFLICT,
                    )

                return Response(
                    self.get_serializer(existing).data,
                    status=status.HTTP_200_OK,
                )

        serializer = self.get_serializer(data=payload)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )


class EnvironmentalTelemetryAPIView(
    TelemetrySourceListCreateAPIView
):
    module_name = "environmental"


class LoRaTelemetryAPIView(
    TelemetrySourceListCreateAPIView
):
    module_name = "lora"


class DockSearchTelemetryAPIView(
    TelemetrySourceListCreateAPIView
):
    module_name = "dock_detection"


class InspectionListCreateAPIView(generics.ListCreateAPIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [DashboardReadDeviceWritePermission]

    serializer_class = InspectionSerializer

    parser_classes = [
        MultiPartParser,
        FormParser,
        JSONParser,
    ]

    def get_queryset(self):
        queryset = Inspection.objects.select_related(
            "drone",
            "dock",
        ).all()

        drone_id = self.request.query_params.get("drone_id")
        dock_id = self.request.query_params.get("dock_id")
        inspection_status = self.request.query_params.get("status")

        if drone_id:
            queryset = queryset.filter(
                drone__drone_id=drone_id
            )

        if dock_id:
            queryset = queryset.filter(
                dock__station_id=dock_id
            )

        if inspection_status:
            queryset = queryset.filter(
                analysis_result__status=inspection_status
            )

        return queryset.order_by("-created_at")

    def create(self, request, *args, **kwargs):
        inspection_id = request.data.get("inspection_id")

        if inspection_id:
            existing = Inspection.objects.filter(
                inspection_id=inspection_id
            ).first()

            if existing:
                serializer = self.get_serializer(
                    existing,
                    data=request.data,
                    partial=True,
                )

                serializer.is_valid(raise_exception=True)
                serializer.save()

                return Response(
                    serializer.data,
                    status=status.HTTP_200_OK,
                )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )


class InspectionDetailAPIView(
    generics.RetrieveUpdateAPIView
):
    authentication_classes = [TokenAuthentication]
    permission_classes = [DashboardReadDeviceWritePermission]

    serializer_class = InspectionSerializer

    parser_classes = [
        MultiPartParser,
        FormParser,
        JSONParser,
    ]

    lookup_field = "inspection_id"
    lookup_url_kwarg = "inspection_id"

    queryset = Inspection.objects.select_related(
        "drone",
        "dock",
    ).all()
