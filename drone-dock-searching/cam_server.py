import cv2
from flask import Flask, Response

app = Flask(__name__)
camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

if not camera.isOpened():
    raise RuntimeError("Webcam tidak terbaca. Coba ubah index kamera ke 1.")

def frames():
    while True:
        ok, frame = camera.read()
        if not ok:
            continue
        ok, buffer = cv2.imencode(".jpg", frame)
        if ok:
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n"

@app.route("/")
def home():
    return "CAMERA READY"

@app.route("/video")
def video():
    return Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

app.run(host="0.0.0.0", port=5000, threaded=True)
