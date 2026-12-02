# 05 — Estructura, dependencias y modelo de datos

## Árbol relevante

Se omiten intencionalmente `venv`, `.dart_tool`, `build`, `__pycache__`, los
logs `hs_err_pid*`/`replay_pid*` y la base de datos original. El SQLite
demo generado para esta entrega está listado en `04_datos_demo.md`.

```text
sistema_asistencia/
├── .env.example
├── README.md
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── auth.py
│   ├── bootstrap_admin.py
│   ├── database.py
│   ├── facial_recognition.py
│   ├── geofencing.py
│   ├── main.py
│   ├── ml_model.py
│   ├── models.py
│   ├── schemas.py
│   ├── seed_demo.py
│   ├── fotos_referencia/
│   ├── haarcascades/
│   │   ├── haarcascade_eye.xml
│   │   └── haarcascade_frontalface_default.xml
│   ├── modelos_entrenados/
│   │   └── modelo_tardanza.pkl
│   └── routers/
│       ├── __init__.py
│       ├── asistencia.py
│       ├── auth_router.py
│       └── trabajadores.py
├── ml/
│   └── entrenar_modelo.py
├── panel_web/
│   ├── index.html
│   ├── matl-favicon.svg
│   └── assets/
│       ├── Inter-Regular.ttf
│       └── Inter-SemiBold.ttf
├── mobile_app/
│   ├── pubspec.yaml
│   ├── pubspec.lock
│   ├── lib/main.dart
│   ├── test/widget_test.dart
│   ├── assets/branding/
│   ├── assets/fonts/
│   ├── android/
│   └── ios/
└── tests/
    ├── test_asistencia.py
    ├── test_auth_router.py
    ├── test_authorization.py
    ├── test_geofencing.py
    ├── test_health.py
    ├── test_reporte_excel.py
    └── test_trabajadores.py
```

## Versiones y dependencias

`requirements.txt` declara rangos, no un lockfile. Versiones observadas en el
entorno virtual al ejecutar las métricas y pruebas (Python **3.13.7**):

| Paquete | Declarado | Instalado |
|---|---|---:|
| fastapi | `>=0.115,<1` | 0.141.1 |
| uvicorn | `>=0.30,<1` | 0.52.4 |
| SQLAlchemy | `>=2.0,<3` | 2.0.52 |
| python-dotenv | `>=1,<2` | 1.2.3 |
| python-jose[cryptography] | `>=3.3,<4` | 3.5.0 |
| passlib[bcrypt] | `>=1.7.4,<2` | 1.7.4 |
| pydantic | `>=2,<3` | 2.13.5 |
| python-multipart | `>=0.0.9,<1` | 0.0.32 |
| email-validator | `>=2,<3` | 2.3.0 |
| opencv-python | `>=4.10,<6` | 5.0.0.93 |
| numpy | `>=2,<3` | 2.5.3 |
| pandas | `>=2.2,<4` | 3.0.5 |
| scikit-learn | `>=1.5,<2` | 1.9.1 |
| joblib | `>=1.4,<2` | 1.6.0 |
| openpyxl | `>=3.1,<4` | 3.1.5 |

Flutter instalado: **3.47.1 stable**, Dart **3.13.1**. `mobile_app/pubspec.yaml`
usa SDK `^3.13.1`. Dependencias directas y versiones resueltas en
`pubspec.lock`:

| Paquete | Restricción en pubspec | Resuelto |
|---|---|---:|
| cupertino_icons | `^1.0.8` | 1.0.9 |
| http | `^1.6.0` | 1.6.0 |
| flutter_secure_storage | `^11.2.0` | 11.2.0 |
| geolocator | `^14.1.1` | 14.1.1 |
| image_picker | `^1.2.4` | 1.2.4 |
| intl | `^0.20.3` | 0.20.3 |
| share_plus | `^13.3.1` | 13.3.1 |
| flutter_lints (dev) | `^6.0.0` | 6.0.0 |
| flutter_test (dev) | SDK Flutter | 0.0.0 (SDK) |

## Tablas y campos observados en SQLite

- **trabajadores**: `id`, `nombre_completo`, `dni`, `correo`,
  `hashed_password`, `cargo`, `tipo_personal`, `ruta_foto_referencia`,
  `activo`, `rol`.
- **ubicaciones_permitidas**: `id`, `nombre`, `direccion`, `latitud`,
  `longitud`, `radio_metros`.
- **trabajador_ubicacion**: `trabajador_id`, `ubicacion_id` (tabla de
  asociación muchos-a-muchos).
- **horarios_trabajador**: `id`, `trabajador_id`, `dia_semana`,
  `hora_entrada`, `hora_salida`, `tolerancia_minutos`.
- **marcaciones**: `id`, `trabajador_id`, `fecha_hora`, `tipo`,
  `latitud_marcada`, `longitud_marcada`, `distancia_metros`,
  `ubicacion_valida`, `identidad_verificada`, `similitud_facial`,
  `probabilidad_tardanza`, `horario_estado`, `horario_entrada_programada`,
  `horario_salida_programada`, `minutos_tardanza`, `estado_revision`,
  `comentario_revision`, `revisada_por_id`, `revisada_en`.
- **consentimientos**: `id`, `trabajador_id`, `aceptado`, `version`,
  `aceptado_en`.
- **registro_auditoria**: `id`, `trabajador_id`, `accion`, `detalle`,
  `fecha_hora`.

La foto de referencia es un archivo en disco y no un BLOB de la tabla. No hay
campo de foto de evidencia por marcación. La auditoría guarda la identidad
revisora y texto de acción, no un FK directo a marcación.

## Relaciones (Mermaid)

```mermaid
erDiagram
    TRABAJADOR ||--o{ MARCACION : registra
    TRABAJADOR ||--o{ MARCACION : revisa
    TRABAJADOR ||--o{ HORARIO_TRABAJADOR : tiene
    TRABAJADOR ||--o| CONSENTIMIENTO : acepta
    TRABAJADOR ||--o{ REGISTRO_AUDITORIA : ejecuta
    TRABAJADOR ||--o{ TRABAJADOR_UBICACION : asignado
    UBICACION_PERMITIDA ||--o{ TRABAJADOR_UBICACION : autoriza
```

En `marcaciones`, `revisada_por_id` puede ser nulo y apunta a
`trabajadores.id`. `trabajador_ubicacion` tiene clave primaria compuesta. Hay
índice explícito en `horarios_trabajador.trabajador_id`; no se declaró índice
dedicado para fecha ni trabajador en `marcaciones`.
