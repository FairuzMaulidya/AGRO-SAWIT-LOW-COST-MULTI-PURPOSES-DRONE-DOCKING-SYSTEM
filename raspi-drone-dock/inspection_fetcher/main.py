
import logging
import os
import time

from inspection_fetcher import storage
from inspection_fetcher.cv_client import CVClient
from inspection_fetcher.django_client import DjangoClient


POLL_INTERVAL = int(os.getenv("INSPECTION_POLL_INTERVAL", "30"))
HISTORY_LIMIT = int(os.getenv("INSPECTION_HISTORY_LIMIT", "20"))


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger("inspection_fetcher")


def extract_inspections(response):
    if isinstance(response, list):
        return response

    if not isinstance(response, dict):
        raise ValueError("Format history CV API tidak dikenali")

    for key in ("detections", "items", "inspections", "results", "data"):
        value = response.get(key)

        if isinstance(value, list):
            return value

        if isinstance(value, dict):
            for nested_key in (
                "detections",
                "items",
                "inspections",
                "results",
            ):
                nested_value = value.get(nested_key)

                if isinstance(nested_value, list):
                    return nested_value

    if response.get("inspection_id"):
        return [response]

    raise ValueError(
        "Tidak menemukan daftar inspeksi pada respons history CV API. "
        "Perlu menyesuaikan parser dengan respons asli tim CV."
    )


def process_inspection(cv_client, detection):
    inspection_id = detection.get("inspection_id")

    if not inspection_id:
        logger.warning("Melewati data tanpa inspection_id")
        return

    logger.info("Memproses inspeksi %s", inspection_id)

    detail = cv_client.get_detection(inspection_id)

    if detail.get("inspection_id") != inspection_id:
        raise ValueError(
            "inspection_id pada detail tidak sesuai dengan history"
        )

    inserted = storage.save_inspection(detail)

    if inserted:
        logger.info("Metadata tersimpan: %s", inspection_id)
    else:
        logger.info("Metadata sudah tersedia: %s", inspection_id)

    existing = storage.get_inspection(inspection_id)
    image_path = existing.get("image_path") if existing else None

    if not image_path or not os.path.isfile(image_path):
        image_bytes = cv_client.download_frame(inspection_id)
        saved_path = storage.save_inspection_image(
            inspection_id,
            image_bytes,
        )
        logger.info("Foto JPEG tersimpan: %s", saved_path)
    else:
        logger.info("Foto sudah tersedia: %s", image_path)


def run_cycle(cv_client, django_client):
    logger.info("Memeriksa history inspeksi dari CV API")

    history_response = cv_client.get_history(
        limit=HISTORY_LIMIT
    )

    detections = extract_inspections(history_response)

    logger.info("Jumlah data dari history: %s", len(detections))

    for detection in detections:
        try:
            process_inspection(cv_client, detection)
        except Exception:
            logger.exception(
                "Gagal memproses inspeksi: %s",
                detection.get("inspection_id", "unknown"),
            )

    logger.info("Memulai sinkronisasi inspeksi ke Django")

    results = django_client.sync_pending()

    for result in results:
        if result["status"] == "synced":
            logger.info(
                "Berhasil sinkron ke Django: %s",
                result["inspection_id"],
            )
        else:
            logger.error(
                "Gagal sinkron %s: %s",
                result["inspection_id"],
                result.get("error"),
            )


def main():
    storage.initialize_database()

    cv_client = CVClient()
    django_client = DjangoClient()

    logger.info("Inspection Fetcher berjalan")
    logger.info("Interval pemeriksaan: %s detik", POLL_INTERVAL)

    try:
        while True:
            try:
                run_cycle(cv_client, django_client)
            except Exception:
                logger.exception("Terjadi kesalahan pada siklus fetcher")

            time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        logger.info("Inspection Fetcher dihentikan")

    finally:
        cv_client.close()
        django_client.close()


if __name__ == "__main__":
    main()
