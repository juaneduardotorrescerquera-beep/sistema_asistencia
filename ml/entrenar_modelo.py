import pandas as pd
import numpy as np
import joblib
import os
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score

np.random.seed(42)

N = 500

dias_semana = np.random.randint(0, 7, N)
hora_entrada_habitual = np.random.normal(8, 0.5, N)
distancia_promedio_m = np.random.normal(150, 80, N)
tardanzas_previas_mes = np.random.poisson(1.2, N)

probabilidad_base = (
    0.15
    + 0.05 * (dias_semana == 0)
    + 0.03 * (hora_entrada_habitual > 8.3)
    + 0.15 * (distancia_promedio_m > 200) / 1
    + 0.08 * tardanzas_previas_mes
)
probabilidad_base = np.clip(probabilidad_base, 0, 0.95)
tardanza = np.random.binomial(1, probabilidad_base)

df = pd.DataFrame({
    "dia_semana": dias_semana,
    "hora_entrada_habitual": hora_entrada_habitual,
    "distancia_promedio_m": distancia_promedio_m,
    "tardanzas_previas_mes": tardanzas_previas_mes,
    "tardanza": tardanza,
})

X = df.drop(columns=["tardanza"])
y = df["tardanza"]

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

modelo = RandomForestClassifier(n_estimators=100, max_depth=5, random_state=42)
modelo.fit(X_train, y_train)

y_pred = modelo.predict(X_test)
precision = accuracy_score(y_test, y_pred)
print(f"Precisión del modelo en datos de prueba: {precision:.2%}")

carpeta_salida = os.path.join(os.path.dirname(__file__), "..", "app", "modelos_entrenados")
os.makedirs(carpeta_salida, exist_ok=True)
ruta_modelo = os.path.join(carpeta_salida, "modelo_tardanza.pkl")

joblib.dump(modelo, ruta_modelo)
print(f"Modelo guardado en: {ruta_modelo}")