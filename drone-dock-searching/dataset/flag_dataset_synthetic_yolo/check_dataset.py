
from pathlib import Path

ROOT = Path("dataset/flag_dataset_synthetic_yolo")
CLASSES = {"0", "1", "2"}
EXTENSIONS = {".jpg", ".jpeg", ".png"}

errors = []

for split in ["train", "val", "test"]:
    image_dir = ROOT / "images" / split
    label_dir = ROOT / "labels" / split

    images = {
        p.stem for p in image_dir.glob("*")
        if p.suffix.lower() in EXTENSIONS
    }
    labels = {p.stem for p in label_dir.glob("*.txt")}

    missing_labels = images - labels
    missing_images = labels - images

    print(f"\n--- {split.upper()} ---")
    print("Jumlah gambar:", len(images))
    print("Jumlah label:", len(labels))

    if missing_labels:
        errors.append(f"{split}: gambar tanpa label: {sorted(missing_labels)[:5]}")

    if missing_images:
        errors.append(f"{split}: label tanpa gambar: {sorted(missing_images)[:5]}")

    for label_file in label_dir.glob("*.txt"):
        for line_no, line in enumerate(
            label_file.read_text().splitlines(), 1
        ):
            parts = line.split()

            if len(parts) != 5:
                errors.append(f"{label_file.name}: format salah baris {line_no}")
                continue

            if parts[0] not in CLASSES:
                errors.append(f"{label_file.name}: ID kelas tidak valid")
                continue

            try:
                coords = [float(x) for x in parts[1:]]
                if not all(0 <= x <= 1 for x in coords):
                    errors.append(f"{label_file.name}: koordinat di luar 0-1")
            except ValueError:
                errors.append(f"{label_file.name}: koordinat bukan angka")

if errors:
    print("\nDITEMUKAN MASALAH:")
    for error in errors:
        print("-", error)
else:
    print("\nVALIDASI SELESAI: tidak ditemukan masalah!")
