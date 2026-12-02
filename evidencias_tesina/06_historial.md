# 06 — Historial de trabajo disponible

Se comprobó `git rev-parse --is-inside-work-tree` desde
`C:\sistema_asistencia`; resultado: `fatal: not a git repository`. Por tanto,
**NO EXISTE historial Git local que permita reconstruir commits, autores o
sprints**.

Las fechas que siguen son `LastWriteTime` de Windows al inspeccionar los
archivos; describen el estado actual del archivo, no demuestran quién lo
editó ni cuándo se terminó una funcionalidad.

| Fecha/hora local | Archivos representativos |
|---|---|
| 11/10/2026 21:28–23:43 | `tests/test_geofencing.py`, `mobile_app/test/widget_test.dart` (23:21), `tests/test_reporte_excel.py`. |
| 08/11/2026 12:16–12:18 | `tests/test_authorization.py`, `tests/test_trabajadores.py`. |
| 09/11/2026 14:45–14:47 | `app/facial_recognition.py`, `app/geofencing.py`, `app/ml_model.py`, `app/auth.py`, `ml/entrenar_modelo.py`. |
| 27/11/2026 07:35–07:36 | `tests/test_auth_router.py`, `tests/test_asistencia.py`, `tests/test_health.py`. |
| 27/11/2026 23:54–23:59 | `app/seed_demo.py`, `app/main.py`, `app/routers/asistencia.py`, `panel_web/index.html`, `mobile_app/lib/main.dart`, `app/models.py`, `app/schemas.py`, `app/routers/trabajadores.py`. |
| 27/11/2026 23:57 | `mobile_app/pubspec.yaml`. |

Las demás fechas de archivos principales están visibles en las propiedades del
proyecto. Al no haber Git, **no se puede derivar un burndown real ni agrupar
trabajo por sprint con fiabilidad** a partir de estos metadatos.
