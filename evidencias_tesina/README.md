# Evidencia de tesina — MATL

Todos los artefactos de esta carpeta se generaron al inspeccionar o ejecutar el
proyecto local. No se modificó el código de la aplicación ni la base existente
`asistencia.db`. El único SQLite que se creó aquí contiene datos de prueba.

## Entregables

| Archivo | Contenido |
|---|---|
| [01_modelo.md](./01_modelo.md) | Fórmula, tamaños, métricas, matriz, importancias y CV de ML. |
| [02_pruebas.md](./02_pruebas.md) | Pruebas ejecutadas, conteos y cobertura comprobada. |
| [03_inventario.md](./03_inventario.md) | Endpoints, pantallas y límites actuales. |
| [04_datos_demo.md](./04_datos_demo.md) | Conteos reales del SQLite de prueba y reporte generado. |
| [04_datos_demo.xlsx](./04_datos_demo.xlsx) | Reporte backend + hojas explícitas de datos sintéticos. |
| [04_datos_demo.sqlite](./04_datos_demo.sqlite) | Base aislada de demostración, no datos reales. |
| [05_estructura.md](./05_estructura.md) | Árbol, versiones, tablas y diagrama ER. |
| [06_historial.md](./06_historial.md) | Ausencia de Git y fechas de modificación observadas. |
| [07_faltantes.md](./07_faltantes.md) | Estado y estimaciones de seis mejoras. |
| [capturas/](./capturas/) | PNG de pantallas efectivamente renderizadas. |
| [metricas_modelo.py](./metricas_modelo.py) | Reproducción independiente del entrenamiento y evaluación. |
| [generar_demo.py](./generar_demo.py) | Regenera solo la base SQLite demo y el Excel. |

## Reproducibilidad local

Desde `C:\sistema_asistencia`:

```powershell
.\venv\Scripts\python.exe .\evidencias_tesina\metricas_modelo.py
.\venv\Scripts\python.exe .\evidencias_tesina\generar_demo.py
```

`generar_demo.py` reemplaza únicamente
`evidencias_tesina\04_datos_demo.sqlite` y el Excel correspondiente. No ejecuta
la cámara ni OpenCV para fabricar similitudes; genera filas sintéticas y llama
al exportador de horas del backend.

Para abrir el panel contra esa DB (demo local; no exponer a Internet):

```powershell
$env:DATABASE_URL="sqlite:///C:/sistema_asistencia/evidencias_tesina/04_datos_demo.sqlite"
$env:SECRET_KEY="solo-demo-local-cambiar"
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Credenciales exclusivas de demo: `admin@example.com` / `SoloDemo123` y
`trabajador01@example.com` / `SoloDemo123`.

## Capturas

Las imágenes documentan:

1. `01_login.png`
2. `02_privacidad_consentimiento.png`
3. `03_resumen_admin.png`
4. `04_alta_trabajador.png`
5. `05_lista_trabajadores.png`
6. `06_sedes.png`
7. `07_reporte_horas.png`
8. `08_alertas_tardanza.png`
9. `09_historial_marcaciones.png`
10. `10_swagger_docs.png`
11. `11_aviso_privacidad_trabajador.png`
12. `12_formulario_marcacion_web.png`
13. `13_resumen_trabajador.png`

No hay captura de emulador porque `flutter devices` no detectó emulador
Android/iOS. La marcación con GPS/cámara físicos no se ejecutó; no se presenta
una captura fingida como evidencia de ese flujo. La vista de revisión no está
implementada en las interfaces.
