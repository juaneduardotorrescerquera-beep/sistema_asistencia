import joblib
import os
import pandas as pd
from datetime import datetime

from app.models import hora_peru

RUTA_MODELO = os.path.join(
    os.path.dirname(__file__), "modelos_entrenados", "modelo_tardanza.pkl"
)

_modelo = None


def cargar_modelo():
    global _modelo
    if _modelo is None:
        if not os.path.exists(RUTA_MODELO):
            raise FileNotFoundError(
                f"No se encontró el modelo en {RUTA_MODELO}. "
                "Ejecuta primero ml/entrenar_modelo.py"
            )
        _modelo = joblib.load(RUTA_MODELO)
    return _modelo


def predecir_probabilidad_tardanza(
    distancia_metros: float,
    tardanzas_previas_mes: int = 0,
    fecha_hora: datetime = None,
) -> float:
    modelo = cargar_modelo()

    fecha_hora = fecha_hora or hora_peru()
    dia_semana = fecha_hora.weekday()
    hora_entrada_habitual = fecha_hora.hour + fecha_hora.minute / 60

    entrada = pd.DataFrame([{
        "dia_semana": dia_semana,
        "hora_entrada_habitual": hora_entrada_habitual,
        "distancia_promedio_m": distancia_metros,
        "tardanzas_previas_mes": tardanzas_previas_mes,
    }])

    probabilidad = modelo.predict_proba(entrada)[0][1]
    return round(float(probabilidad), 4)