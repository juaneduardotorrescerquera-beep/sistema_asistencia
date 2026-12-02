"""Reproduce the project's synthetic tardiness model and evaluate it."""

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import cross_validate, train_test_split


def generar_datos():
    np.random.seed(42)
    n = 500
    dias_semana = np.random.randint(0, 7, n)
    hora_entrada_habitual = np.random.normal(8, 0.5, n)
    distancia_promedio_m = np.random.normal(150, 80, n)
    tardanzas_previas_mes = np.random.poisson(1.2, n)

    probabilidad_base = (
        0.15
        + 0.05 * (dias_semana == 0)
        + 0.03 * (hora_entrada_habitual > 8.3)
        + 0.15 * (distancia_promedio_m > 200) / 1
        + 0.08 * tardanzas_previas_mes
    )
    probabilidad_base = np.clip(probabilidad_base, 0, 0.95)
    tardanza = np.random.binomial(1, probabilidad_base)

    return pd.DataFrame(
        {
            "dia_semana": dias_semana,
            "hora_entrada_habitual": hora_entrada_habitual,
            "distancia_promedio_m": distancia_promedio_m,
            "tardanzas_previas_mes": tardanzas_previas_mes,
            "tardanza": tardanza,
        }
    )


def evaluar():
    datos = generar_datos()
    x = datos.drop(columns=["tardanza"])
    y = datos["tardanza"]
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.2, random_state=42
    )
    modelo = RandomForestClassifier(
        n_estimators=100, max_depth=5, random_state=42
    )
    modelo.fit(x_train, y_train)
    y_pred = modelo.predict(x_test)
    cv = cross_validate(
        RandomForestClassifier(
            n_estimators=100, max_depth=5, random_state=42
        ),
        x,
        y,
        cv=5,
        scoring=("accuracy", "precision", "recall", "f1"),
        error_score="raise",
    )

    print(f"scikit-learn={sklearn.__version__}")
    print(f"registros={len(datos)}; variables_predictoras={x.shape[1]}")
    print(f"clases={y.value_counts().sort_index().to_dict()}")
    print(f"entrenamiento={len(x_train)}; prueba={len(x_test)}")
    print(
        f"hiperparametros=n_estimators:{modelo.n_estimators}, "
        f"max_depth:{modelo.max_depth}, random_state:{modelo.random_state}"
    )
    print(f"accuracy={accuracy_score(y_test, y_pred):.6f}")
    print(f"precision={precision_score(y_test, y_pred, zero_division=0):.6f}")
    print(f"sensibilidad_recall={recall_score(y_test, y_pred, zero_division=0):.6f}")
    print(f"f1={f1_score(y_test, y_pred, zero_division=0):.6f}")
    tn, fp, fn, tp = confusion_matrix(y_test, y_pred, labels=[0, 1]).ravel()
    print(f"matriz_confusion TN={tn} FP={fp} FN={fn} TP={tp}")
    print("importancia_variables:")
    for nombre, importancia in sorted(
        zip(x.columns, modelo.feature_importances_),
        key=lambda item: item[1],
        reverse=True,
    ):
        print(f"  {nombre}={importancia:.8f}")
    print("validacion_cruzada_5_pliegues (media, desviacion_std):")
    for nombre in ("accuracy", "precision", "recall", "f1"):
        valores = cv[f"test_{nombre}"]
        print(
            f"  {nombre}={np.mean(valores):.6f}, "
            f"{np.std(valores, ddof=0):.6f}; pliegues={valores.tolist()}"
        )


if __name__ == "__main__":
    evaluar()
