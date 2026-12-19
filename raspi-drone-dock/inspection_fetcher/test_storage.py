
import json

from storage import (
    initialize_database,
    save_inspection,
    get_inspection
)

# Inisialisasi database
initialize_database()

# Baca dummy JSON
with open(
    "inspection_data/dummy_inspection.json",
    "r",
    encoding="utf-8"
) as file:
    payload = json.load(file)

# Simpan inspeksi
saved = save_inspection(payload)

print("Berhasil disimpan:", saved)

# Ambil kembali data
inspection = get_inspection(payload["inspection_id"])

if inspection:
    print("Inspection ID:", inspection["inspection_id"])
    print("Timestamp:", inspection["timestamp"])
    print("Total objek:", inspection["total_objects_detected"])
    print("Sync status:", inspection["sync_status"])
else:
    print("Data inspeksi tidak ditemukan")
