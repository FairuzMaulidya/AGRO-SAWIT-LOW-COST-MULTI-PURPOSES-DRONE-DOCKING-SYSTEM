
import cv2

aruco = cv2.aruco

# Membuat dictionary ArUco
if hasattr(aruco, "getPredefinedDictionary"):
    dictionary = aruco.getPredefinedDictionary(
        aruco.DICT_4X4_50
    )
else:
    dictionary = aruco.Dictionary_get(
        aruco.DICT_4X4_50
    )

# Membuat marker ID 0
if hasattr(aruco, "generateImageMarker"):
    marker = aruco.generateImageMarker(
        dictionary, 0, 600
    )
else:
    marker = aruco.drawMarker(
        dictionary, 0, 600
    )

# Menyimpan gambar
cv2.imwrite("aruco_marker_0.png", marker)

print("ArUco Marker berhasil dibuat!")
print("Marker ID: 0")
print("Dictionary: DICT_4X4_50")

