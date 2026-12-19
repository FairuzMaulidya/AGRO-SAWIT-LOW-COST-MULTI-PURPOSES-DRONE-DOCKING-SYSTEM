import os
import sys
from pathlib import Path

import httpx

from inspection_fetcher import storage
from inspection_fetcher.django_client import DjangoClient


CV_BASE = os.getenv(
    "CV_API_BASE_URL",
    "http://192.168.0.4:8000"
).rstrip("/")

CV_KEY = os.getenv("CV_API_KEY")

if not CV_KEY:
    sys.exit("ERROR: CV_API_KEY belum tersedia.")

HEADERS = {"X-API-Key": CV_KEY}


def main():
    storage.initialize_database()

    django = DjangoClient()
    imported = 0
    downloaded = 0
    synced = 0
    failed = []

    try:
        with httpx.Client(
            headers=HEADERS,
            timeout=60
        ) as cv:

            # 1. Ambil daftar inspeksi dari CV
            print("\n[1/3] Mengambil riwayat inspeksi CV...")

            response = cv.get(
                f"{CV_BASE}/api/v1/detections/history",
                params={"limit": 20}
            )
            response.raise_for_status()

            items = response.json().get("items", [])
            print("Jumlah inspeksi dari CV:", len(items))

            # 2. Ambil detail dan foto setiap inspeksi
            print("\n[2/3] Menyimpan detail dan foto ke SQLite...")

            for item in items:
                inspection_id = item.get("inspection_id")

                try:
                    if not inspection_id:
                        raise ValueError("inspection_id kosong")

                    detail_response = cv.get(
                        f"{CV_BASE}/api/v1/detections/{inspection_id}"
                    )
                    detail_response.raise_for_status()

                    payload = detail_response.json()

                    if payload.get("inspection_id") != inspection_id:
                        raise ValueError(
                            "ID detail tidak cocok dengan ID riwayat"
                        )

                    storage.save_inspection(payload)

                    record = storage.get_inspection(inspection_id)

                    image_path = record.get("image_path")
                    image_exists = (
                        image_path
                        and Path(image_path).is_file()
                    )

                    if not image_exists:
                        image_response = cv.get(
                            f"{CV_BASE}/api/v1/frames/{inspection_id}.jpg"
                        )
                        image_response.raise_for_status()

                        storage.save_inspection_image(
                            inspection_id,
                            image_response.content
                        )
                        downloaded += 1

                    imported += 1

                    print(
                        "OK:",
                        inspection_id,
                        "| Objects:",
                        payload.get("total_objects_detected", 0)
                    )

                except Exception as error:
                    failed.append((inspection_id, str(error)))
                    print("GAGAL:", inspection_id, "|", error)

        # 3. Kirim hanya record dari daftar CV yang sudah punya foto
        print("\n[3/3] Sinkronisasi ke Django...")

        for item in items:
            inspection_id = item.get("inspection_id")

            if not inspection_id:
                continue

            record = storage.get_inspection(inspection_id)

            if not record:
                continue

            if record.get("sync_status") == "synced":
                print("SKIP SUDAH SYNC:", inspection_id)
                continue

            if not record.get("image_path"):
                print("SKIP TANPA FOTO:", inspection_id)
                continue

            try:
                result = django.sync_inspection(record)
                synced += 1

                print(
                    "DJANGO OK:",
                    inspection_id,
                    "| Database ID:",
                    result.get("id", "tersimpan")
                )

            except Exception as error:
                failed.append((inspection_id, str(error)))
                print("DJANGO GAGAL:", inspection_id, "|", error)

        print("\n========== HASIL INTEGRASI ==========")
        print("Data CV ditemukan :", len(items))
        print("Detail tersimpan  :", imported)
        print("Foto baru diunduh :", downloaded)
        print("Berhasil ke Django:", synced)
        print("Total kegagalan   :", len(failed))

        if failed:
            print("\nDaftar kegagalan:")
            for inspection_id, error in failed:
                print("-", inspection_id, ":", error)

        print("\nStatus SQLite:")
        for record in storage.get_all_inspections():
            print(
                record["inspection_id"],
                "|",
                record["sync_status"],
                "|",
                record["image_path"]
            )

    finally:
        django.close()


if __name__ == "__main__":
    main()
