
import json
import os
from pathlib import Path
from urllib.parse import urljoin

import requests

from inspection_fetcher import storage


class DjangoClient:
    def __init__(self):
        self.base_url = os.getenv(
            "DJANGO_API_BASE_URL", ""
        ).strip().rstrip("/")

        self.device_key = os.getenv(
            "DJANGO_DEVICE_KEY", ""
        ).strip()

        self.timeout = int(
            os.getenv("DJANGO_API_TIMEOUT", "60")
        )

        if not self.base_url:
            raise ValueError("DJANGO_API_BASE_URL belum dikonfigurasi")

        if not self.device_key:
            raise ValueError("DJANGO_DEVICE_KEY belum dikonfigurasi")

        self.session = requests.Session()
        self.session.headers.update({
            "X-Device-Key": self.device_key,
            "Accept": "application/json",
        })

    def _url(self, endpoint):
        return urljoin(
            self.base_url + "/",
            endpoint.lstrip("/")
        )

    def sync_inspection(self, inspection):
        inspection_id = inspection.get("inspection_id")

        if not inspection_id:
            raise ValueError("inspection_id tidak ditemukan")

        image_path = inspection.get("image_path")

        if not image_path:
            raise ValueError(
                f"Gambar inspeksi {inspection_id} belum tersedia"
            )

        image_file = Path(image_path)

        if not image_file.is_file():
            raise FileNotFoundError(
                f"File gambar tidak ditemukan: {image_file}"
            )

        raw_response = inspection.get("raw_response")

        if not raw_response:
            raise ValueError("raw_response tidak ditemukan")

        payload = json.loads(raw_response)

        if not isinstance(payload, dict):
            raise ValueError("raw_response bukan JSON object")

        captured_at = (
            inspection.get("timestamp")
            or payload.get("timestamp")
        )

        form_data = {
            "inspection_id": inspection_id,
            "source_type": "cv_team",
            "analysis_result": json.dumps(
                payload,
                ensure_ascii=False
            ),
        }

        if captured_at:
            form_data["captured_at"] = captured_at

        with image_file.open("rb") as image:
            files = {
                "file": (
                    image_file.name,
                    image,
                    "image/jpeg",
                )
            }

            response = self.session.post(
                self._url("/api/inspections/"),
                data=form_data,
                files=files,
                timeout=self.timeout,
            )

        response.raise_for_status()

        try:
            result = response.json()
        except ValueError:
            result = {"detail": response.text}

        storage.update_sync_status(
            inspection_id,
            "synced"
        )

        return result

    def sync_pending(self):
        inspections = storage.get_pending_inspections()

        results = []

        for inspection in inspections:
            inspection_id = inspection["inspection_id"]

            try:
                response = self.sync_inspection(inspection)

                results.append({
                    "inspection_id": inspection_id,
                    "status": "synced",
                    "response": response,
                })

            except Exception as error:
                storage.update_sync_status(
                    inspection_id,
                    "failed"
                )

                results.append({
                    "inspection_id": inspection_id,
                    "status": "failed",
                    "error": str(error),
                })

        return results

    def close(self):
        self.session.close()
