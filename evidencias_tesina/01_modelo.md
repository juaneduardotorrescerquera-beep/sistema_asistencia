# 01 — Evaluación reproducible del modelo de tardanza

## Fuente y procedimiento

La lógica de generación y los hiperparámetros se contrastaron con
`ml/entrenar_modelo.py`. La ejecución se reprodujo en `metricas_modelo.py`,
sin ejecutar el script original porque este sobrescribe
`app/modelos_entrenados/modelo_tardanza.pkl`. El script de evidencia no guarda
ni modifica ningún modelo del proyecto.

La etiqueta es sintética: para cada fila se calcula

```text
p = clip(
    0.15
    + 0.05 * (dia_semana == 0)
    + 0.03 * (hora_entrada_habitual > 8.3)
    + 0.15 * (distancia_promedio_m > 200)
    + 0.08 * tardanzas_previas_mes,
    0, 0.95
)
tardanza ~ Binomial(n=1, p)
```

Los datos se generan con `numpy.random.seed(42)`, `N=500`:

| Variable | Generación |
|---|---|
| `dia_semana` | Entero uniforme entre 0 y 6 (`randint(0, 7)`) |
| `hora_entrada_habitual` | Normal, media 8 y desviación 0.5 |
| `distancia_promedio_m` | Normal, media 150 y desviación 80 |
| `tardanzas_previas_mes` | Poisson, lambda 1.2 |
| `tardanza` | Muestreo Bernoulli con la probabilidad de la fórmula |

El 20 % de prueba se separa con `train_test_split(test_size=0.2,
random_state=42)`, sin estratificación: 400 filas para entrenamiento y 100
para prueba. La distribución completa observada fue 349 ceros y 151 unos.

## Modelo y resultados observados

`RandomForestClassifier(n_estimators=100, max_depth=5, random_state=42)`.
Version de scikit-learn del entorno: **1.9.1**.

| Métrica en las 100 filas de prueba | Resultado |
|---|---:|
| Exactitud (accuracy) | 0.650000 |
| Precisión positiva | 0.500000 |
| Sensibilidad (recall) | 0.057143 |
| F1 | 0.102564 |

Matriz de confusión, con tardanza (clase 1) como positivo:

|  | Predijo no tardanza | Predijo tardanza |
|---|---:|---:|
| Real no tardanza | VN = 63 | FP = 2 |
| Real tardanza | FN = 33 | VP = 2 |

Importancia por disminución de impureza (no es causalidad):

| Variable | Importancia |
|---|---:|
| `distancia_promedio_m` | 0.37440420 |
| `hora_entrada_habitual` | 0.28881088 |
| `tardanzas_previas_mes` | 0.23444344 |
| `dia_semana` | 0.10234148 |

## Validación cruzada

Se ejecutó `cross_validate` con 5 pliegues estratificados por defecto para un
clasificador; se usó el conjunto sintético completo. La desviación estándar
reportada es poblacional (`ddof=0`).

| Métrica | Media | Desviación estándar | Valores por pliegue |
|---|---:|---:|---|
| Exactitud | 0.698000 | 0.019391 | 0.69, 0.68, 0.71, 0.73, 0.68 |
| Precisión | 0.573214 | 0.224591 | 0.400000, 0.437500, 0.600000, 1.000000, 0.428571 |
| Sensibilidad | 0.119355 | 0.058355 | 0.066667, 0.233333, 0.100000, 0.100000, 0.096774 |
| F1 | 0.185955 | 0.063512 | 0.114286, 0.304348, 0.171429, 0.181818, 0.157895 |

## Interpretación y límite

Estos resultados describen únicamente datos aleatorios sintéticos. La
sensibilidad de prueba fue 5.7 % (solo identificó 2 de 35 tardanzas de prueba);
por ello la exactitud aislada no demuestra utilidad predictiva. No es evidencia
de desempeño con trabajadores reales, no se midió generalización y el modelo
no debe emplearse para decisiones laborales.

Código reproducible: [metricas_modelo.py](./metricas_modelo.py). Salida de la
ejecución: [modelo_ejecucion.txt](./modelo_ejecucion.txt).
