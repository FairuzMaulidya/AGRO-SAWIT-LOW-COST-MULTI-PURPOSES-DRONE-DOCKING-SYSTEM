from django.urls import path

from .views import (
    DockingStationListAPIView,
    DroneListCreateAPIView,

    TelemetryListCreateAPIView,
    EnvironmentalTelemetryAPIView,
    LoRaTelemetryAPIView,
    DockSearchTelemetryAPIView,

    InspectionListCreateAPIView,
    InspectionDetailAPIView,
)

from .auth_views import (
    RegisterAPIView,
    LoginAPIView,
    LogoutAPIView,
    CurrentUserAPIView,
)


urlpatterns = [

    # ==================================================
    # AUTHENTICATION
    # ==================================================

    path(
        "auth/register/",
        RegisterAPIView.as_view(),
        name="auth-register",
    ),

    path(
        "auth/login/",
        LoginAPIView.as_view(),
        name="auth-login",
    ),

    path(
        "auth/logout/",
        LogoutAPIView.as_view(),
        name="auth-logout",
    ),

    path(
        "auth/me/",
        CurrentUserAPIView.as_view(),
        name="auth-current-user",
    ),


    # ==================================================
    # DOCKING STATION
    # ==================================================

    path(
        "docking-stations/",
        DockingStationListAPIView.as_view(),
        name="docking-stations",
    ),


    # ==================================================
    # DRONE
    # ==================================================

    path(
        "drones/",
        DroneListCreateAPIView.as_view(),
        name="drones",
    ),


    # ==================================================
    # ENVIRONMENTAL TELEMETRY
    # ==================================================

    path(
        "telemetry/environment/",
        EnvironmentalTelemetryAPIView.as_view(),
        name="telemetry-environment",
    ),


    # ==================================================
    # LORA TELEMETRY
    # ==================================================

    path(
        "telemetry/lora/",
        LoRaTelemetryAPIView.as_view(),
        name="telemetry-lora",
    ),


    # ==================================================
    # DOCK SEARCH TELEMETRY
    # ==================================================

    path(
        "telemetry/dock-search/",
        DockSearchTelemetryAPIView.as_view(),
        name="telemetry-dock-search",
    ),


    # ==================================================
    # GENERAL TELEMETRY
    # ==================================================

    path(
        "telemetry/",
        TelemetryListCreateAPIView.as_view(),
        name="telemetry",
    ),


    # ==================================================
    # INSPECTION
    # ==================================================

    path(
        "inspections/",
        InspectionListCreateAPIView.as_view(),
        name="inspections",
    ),

    path(
        "inspections/<str:inspection_id>/",
        InspectionDetailAPIView.as_view(),
        name="inspection-detail",
    ),

]