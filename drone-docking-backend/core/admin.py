from django.contrib import admin

from .models import (
    DockingStation,
    Telemetry,
    Drone,
    Inspection,
)


admin.site.register(DockingStation)
admin.site.register(Telemetry)
admin.site.register(Drone)
admin.site.register(Inspection)