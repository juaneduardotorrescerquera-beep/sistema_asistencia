import cv2
import numpy as np
import os

ruta_cascadas = os.path.join(os.path.dirname(__file__), "haarcascades")
detector_rostro = cv2.CascadeClassifier(os.path.join(ruta_cascadas, "haarcascade_frontalface_default.xml"))
detector_ojos = cv2.CascadeClassifier(os.path.join(ruta_cascadas, "haarcascade_eye.xml"))

def detectar_rostro(imagen_bytes: bytes):
    np_arr = np.frombuffer(imagen_bytes, np.uint8)
    imagen = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

    if imagen is None:
        return None, None

    gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY)
    rostros = detector_rostro.detectMultiScale(gris, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80))

    if len(rostros) == 0:
        return None, None

    x, y, w, h = max(rostros, key=lambda r: r[2] * r[3])
    rostro_recortado = gris[y:y + h, x:x + w]
    rostro_redimensionado = cv2.resize(rostro_recortado, (200, 200))

    return rostro_redimensionado, (x, y, w, h)


def comparar_rostros(rostro1, rostro2) -> float:
    hist1 = cv2.calcHist([rostro1], [0], None, [256], [0, 256])
    hist2 = cv2.calcHist([rostro2], [0], None, [256], [0, 256])

    cv2.normalize(hist1, hist1)
    cv2.normalize(hist2, hist2)

    similitud = cv2.compareHist(hist1, hist2, cv2.HISTCMP_CORREL)
    return round(max(similitud, 0), 4)


def detectar_vida(imagen_bytes: bytes) -> bool:
    np_arr = np.frombuffer(imagen_bytes, np.uint8)
    imagen = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

    if imagen is None:
        return False

    gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY)
    rostros = detector_rostro.detectMultiScale(gris, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80))

    if len(rostros) == 0:
        return False

    x, y, w, h = max(rostros, key=lambda r: r[2] * r[3])
    region_rostro = gris[y:y + h, x:x + w]

    ojos = detector_ojos.detectMultiScale(region_rostro, scaleFactor=1.1, minNeighbors=5)

    return len(ojos) >= 1


def verificar_identidad(imagen_bytes: bytes, ruta_foto_referencia: str):
    rostro_capturado, _ = detectar_rostro(imagen_bytes)
    if rostro_capturado is None:
        return False, 0.0, False

    vida_detectada = detectar_vida(imagen_bytes)

    if not os.path.exists(ruta_foto_referencia):
        return False, 0.0, vida_detectada

    with open(ruta_foto_referencia, "rb") as f:
        referencia_bytes = f.read()

    rostro_referencia, _ = detectar_rostro(referencia_bytes)
    if rostro_referencia is None:
        return False, 0.0, vida_detectada

    similitud = comparar_rostros(rostro_capturado, rostro_referencia)

    UMBRAL_SIMILITUD = 0.6
    identidad_verificada = similitud >= UMBRAL_SIMILITUD and vida_detectada

    return identidad_verificada, similitud, vida_detectada