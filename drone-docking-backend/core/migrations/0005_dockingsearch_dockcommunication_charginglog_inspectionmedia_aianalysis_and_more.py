import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0004_telemetry_event_id")]

    operations = [
        migrations.AddField(
            model_name="dockingstation",
            name="marker_color",
            field=models.CharField(blank=True, max_length=30),
        ),
        migrations.CreateModel(
            name="DockingSearch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_id", models.CharField(max_length=80, unique=True)),
                ("detected_color", models.CharField(max_length=30)),
                ("detection_status", models.CharField(choices=[("detected", "Detected"), ("not_detected", "Not detected"), ("uncertain", "Uncertain")], max_length=20)),
                ("confidence", models.FloatField(blank=True, null=True)),
                ("recorded_at", models.DateTimeField()),
                ("received_at", models.DateTimeField(auto_now_add=True)),
                ("detected_dock", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="search_events", to="core.dockingstation")),
                ("drone", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="docking_searches", to="core.drone")),
            ],
        ),
        migrations.CreateModel(
            name="DockCommunication",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("message_id", models.CharField(max_length=80, unique=True)),
                ("message_type", models.CharField(max_length=50)),
                ("payload", models.JSONField(default=dict)),
                ("sent_at", models.DateTimeField()),
                ("received_at", models.DateTimeField(blank=True, null=True)),
                ("delivery_status", models.CharField(choices=[("unknown", "Unknown"), ("sent", "Sent"), ("delivered", "Delivered"), ("failed", "Failed")], default="unknown", max_length=20)),
                ("rssi", models.FloatField(blank=True, null=True)),
                ("snr", models.FloatField(blank=True, null=True)),
                ("logged_at", models.DateTimeField(auto_now_add=True)),
                ("receiver_dock", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="messages_received", to="core.dockingstation")),
                ("sender_dock", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="messages_sent", to="core.dockingstation")),
            ],
        ),
        migrations.CreateModel(
            name="ChargingLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_id", models.CharField(max_length=80, unique=True)),
                ("battery_before", models.FloatField()),
                ("battery_after", models.FloatField(blank=True, null=True)),
                ("duration_minutes", models.PositiveIntegerField(blank=True, null=True)),
                ("charging_status", models.CharField(choices=[("charging", "Charging"), ("completed", "Completed"), ("failed", "Failed"), ("idle", "Idle")], max_length=20)),
                ("data_source", models.CharField(default="simulation", max_length=20)),
                ("recorded_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("dock", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="charging_logs", to="core.dockingstation")),
                ("drone", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="charging_logs", to="core.drone")),
            ],
        ),
        migrations.CreateModel(
            name="InspectionMedia",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("media_id", models.CharField(max_length=80, unique=True)),
                ("file", models.FileField(upload_to="inspection_media/%Y/%m/")),
                ("media_type", models.CharField(default="image", max_length=20)),
                ("source_type", models.CharField(choices=[("drone_camera", "Drone camera"), ("post_landing", "Post-landing upload"), ("docking_camera", "Docking camera"), ("manual_upload", "Manual upload"), ("cv_team", "Computer vision team")], default="cv_team", max_length=30)),
                ("captured_at", models.DateTimeField(blank=True, null=True)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("uploaded_at", models.DateTimeField(auto_now_add=True)),
                ("dock", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="inspection_media", to="core.dockingstation")),
                ("drone", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="inspection_media", to="core.drone")),
            ],
        ),
        migrations.CreateModel(
            name="AIAnalysis",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("model_name", models.CharField(blank=True, max_length=120)),
                ("category", models.CharField(max_length=120)),
                ("confidence", models.FloatField(blank=True, null=True)),
                ("detections", models.JSONField(blank=True, default=list)),
                ("status", models.CharField(choices=[("completed", "Completed"), ("failed", "Failed"), ("processing", "Processing")], default="completed", max_length=20)),
                ("analyzed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("media", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="analyses", to="core.inspectionmedia")),
            ],
        ),
    ]
