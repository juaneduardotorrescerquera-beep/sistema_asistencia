import math
from typing import Tuple


def calcular_distancia_haversine(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    RADIO_TIERRA_METROS = 6371000

    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    delta_lat = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    distancia = RADIO_TIERRA_METROS * c
    return round(distancia, 2)


def validar_geofencing(
    lat_trabajador: float,
    lon_trabajador: float,
    lat_ubicacion_permitida: float,
    lon_ubicacion_permitida: float,
    radio_permitido_metros: float,
) -> Tuple[bool, float]:
    distancia = calcular_distancia_haversine(
        lat_trabajador, lon_trabajador,
        lat_ubicacion_permitida, lon_ubicacion_permitida,
    )
    es_valido = distancia <= radio_permitido_metros
    return es_valido, distancia