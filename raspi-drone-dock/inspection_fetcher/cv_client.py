
import os
from pathlib import Path
from urllib.parse import urljoin

import requests


class CVClient:
    def __init__(self):
        self.base_url = os.getenv("CV_API_BASE_URL", "").strip().rstrip("/")
        self.api_key = os.getenv("CV_API_KEY", "").strip()
        self.timeout = int(os.getenv("CV_API_TIMEOUT", "30"))

        if not self.base_url:
            raise ValueError("CV_API_BASE_URL belum dikonfigurasi")

        if not self.api_key:
            raise ValueError("CV_API_KEY belum dikonfigurasi")

        self.session = requests.Session()
        self.session.headers.update({
            "X-API-Key": self.api_key,
            "Accept": "application/json",
        })

    def _url(self, endpoint):
        return urljoin(
            self.base_url + "/",
            endpoint.lstrip("/")
        )

    def _get_json(self, endpoint, params=None):
        response = self.session.get(
            self._url(endpoint),
            params=params,
            timeout=self.timeout,
        )
        response.raise_for_status()

        result = response.json()

        if not isinstance(result, dict):
            raise ValueError("Respons CV API bukan JSON object")

        return result

    def get_latest(self):
        return self._get_json("/api/v1/detections/latest")

    def get_history(self, limit=20):
        if not isinstance(limit, int) or limit < 1 or limit > 100:
            raise ValueError("Limit history harus antara 1 sampai 100")

        return self._get_json(
            "/api/v1/detections/history",
            params={"limit": limit},
        )

    def get_detection(self, inspection_id):
        return self._get_json(
            f"/api/v1/detections/{inspection_id}"
        )

    def download_frame(self, inspection_id):
        response = self.session.get(
            self._url(f"/api/v1/frames/{inspection_id}.jpg"),
            timeout=self.timeout,
        )
        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "").lower()

        if "image/jpeg" not in content_type:
            raise ValueError(
                f"Format frame bukan JPEG: {content_type}"
            )

        image_bytes = response.content

        if (
            len(image_bytes) < 4
            or not image_bytes.startswith(b"\xff\xd8")
            or not image_bytes.endswith(b"\xff\xd9")
        ):
            raise ValueError("Data frame bukan JPEG yang valid")

        return image_bytes

    def close(self):
        self.session.close()
