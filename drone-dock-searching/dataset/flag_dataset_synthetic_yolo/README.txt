SYNTHETIC FLAG OBJECT-DETECTION DATASET

Classes:
0 flag_red
1 flag_blue
2 flag_yellow

Counts:
300 images total; 100 per class.
Per class: 70 train, 20 val, 10 test.
Within each class: 50 still and 50 waving-style synthetic flags.

Format:
YOLO object detection: one normalized bbox per image, class_id x_center y_center width height.
Bounding boxes target the cloth area (not the pole).

Important:
These are procedurally generated synthetic images, not real photographs.
The waving condition is represented by a single still image of a rippled/wavy cloth.
This dataset is for pipeline prototyping and learning only. Add real camera images
with accurate bounding-box annotations before relying on the model in the field.

Training example:
yolo detect train data=data.yaml model=yolov8n.pt imgsz=640 epochs=50
