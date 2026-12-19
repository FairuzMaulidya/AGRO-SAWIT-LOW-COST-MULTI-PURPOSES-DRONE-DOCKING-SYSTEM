from django.db import models


class DockingStation(models.Model):
    station_id = models.CharField(max_length=50, unique=True)
    station_name = models.CharField(max_length=100)
    location = models.CharField(max_length=255, blank=True)
    marker_color = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=20, default="offline")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.station_id


class Telemetry(models.Model):
    event_id = models.CharField(
        max_length=36,
        unique=True,
        null=True,
        blank=True
    )

    station = models.ForeignKey(
        DockingStation,
        on_delete=models.CASCADE,
        related_name="telemetry_records"
    )

    module = models.CharField(max_length=50)
    data = models.JSONField()
    recorded_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.station.station_id} - {self.module}"


class Drone(models.Model):
    drone_id = models.CharField(max_length=50, unique=True)
    drone_name = models.CharField(max_length=100)
    status = models.CharField(max_length=30, default="offline")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.drone_id


# ==================================================
# INSPECTION
# Menggabungkan media dan hasil CV dalam satu model
# ==================================================

class Inspection(models.Model):

    SOURCE_CHOICES = [
        ("drone_camera", "Drone camera"),
        ("post_landing", "Post-landing upload"),
        ("docking_camera", "Docking camera"),
        ("manual_upload", "Manual upload"),
        ("cv_team", "Computer vision team"),
    ]

    inspection_id = models.CharField(
        max_length=80,
        unique=True
    )

    # File opsional karena tim CV dapat mengirim
    # hasil JSON tanpa mengunggah gambar ulang.
    file = models.FileField(
        upload_to="inspections/%Y/%m/",
        null=True,
        blank=True
    )

    source_type = models.CharField(
        max_length=30,
        choices=SOURCE_CHOICES,
        default="cv_team"
    )

    drone = models.ForeignKey(
        Drone,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inspections"
    )

    dock = models.ForeignKey(
        DockingStation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inspections"
    )

    captured_at = models.DateTimeField(
        null=True,
        blank=True
    )

    # JSON fleksibel dari tim Computer Vision.
    analysis_result = models.JSONField(
        default=dict,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    def __str__(self):
        return self.inspection_id