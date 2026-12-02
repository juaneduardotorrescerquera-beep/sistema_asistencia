# Sistema de Asistencia Inteligente MATL

Prototipo de asistencia para MATL Security and Network E.I.R.L. Backend FastAPI, base SQLite, panel web y app móvil Flutter.

## Inicio rápido

```powershell
cd C:\sistema_asistencia
.\venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Abre `http://127.0.0.1:8000/panel`. La API está en `http://127.0.0.1:8000/docs`.

## Demostración

Prueba primero con una base temporal:

```powershell
$env:DATABASE_URL="sqlite:///./demo_temporal.db"
python -m app.seed_demo --reset
Remove-Item Env:DATABASE_URL
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Para reemplazar los datos reales por datos demo:

```powershell
python -m app.seed_demo --reset
```

Este último comando elimina los datos anteriores de la base configurada.

Credenciales demo:

| Rol | Correo | Contraseña |
|---|---|---|
| Administrador | admin@matl.demo | Admin1234 |
| Trabajador | trabajador1@matl.demo | MATL2026 |

Hay 14 trabajadores, 3 sedes, horarios y tres semanas de marcaciones.

## Requisitos

- Python 3.10 o posterior.
- Flutter para la app móvil.
- Android SDK para APK de Android.
- Cámara y ubicación habilitadas.
- Para teléfono físico: PC y teléfono en la misma red.

## App móvil

```powershell
cd C:\sistema_asistencia\mobile_app
flutter pub get
flutter run --dart-define=API_BASE_URL=http://IP_DE_TU_PC:8000
```

En emulador Android:

```powershell
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

## Pruebas

```powershell
python -m unittest discover -s tests -v
cd mobile_app
flutter test
flutter analyze
```

## Funcionalidad principal

- Login JWT con bcrypt.
- Cambio de contraseña.
- Consentimiento de ubicación y fotografía.
- Roles administrador y trabajador.
- CRUD de trabajadores.
- Tipos de personal: tienda, almacén y técnico.
- Horarios semanales y turnos nocturnos.
- Sedes con dirección, coordenadas y radio.
- Asignación de varias sedes por trabajador.
- Marcación GPS y foto.
- Geocerca Haversine.
- Clasificación puntual, tardanza y fuera de horario.
- Prevención de entrada/salida consecutiva duplicada.
- Historial y reportes de horas.
- Exportación Excel.
- Revisión de marcaciones observadas.
- Auditoría básica de revisiones.
- Endpoint `/health`.
- `/docs` de FastAPI.

## Límites conocidos

- El reconocimiento facial usa Haar y histogramas, no biometría certificada.
- El modelo Random Forest usa datos sintéticos y no debe utilizarse para decisiones laborales.
- El sistema actual es una instalación única, no multiempresa.
- SQLite es adecuado para desarrollo y demostración; producción requiere una base administrada.
- Las horas extras y planilla todavía no están implementadas.
