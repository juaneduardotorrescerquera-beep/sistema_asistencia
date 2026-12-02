# 03 — Inventario funcional verificado en código

La API verificada es FastAPI `0.2.0 (avance)`. La lista se obtuvo de
`app.openapi()`; `/docs`, `/redoc` y `/openapi.json` son documentación
automática de FastAPI. `autenticado (propietario o admin)` significa que el
endpoint aplica autorización por trabajador al consultar el recurso.

## Endpoints

| Método | Ruta | Rol requerido | Función |
|---|---|---|---|
| GET | `/` | Público | Mensaje de disponibilidad y ruta de docs. |
| GET | `/health` | Público | Comprueba conexión a la base; responde 503 ante error. |
| POST | `/auth/login` | Público | Emite JWT; 5 fallos consecutivos bloquean el correo por 15 min en memoria. |
| GET | `/auth/me` | Autenticado | Devuelve perfil sin hash ni ruta privada de foto. |
| POST | `/auth/change-password` | Autenticado | Verifica contraseña vigente y cambia su hash bcrypt. |
| GET | `/auth/consentimiento` | Autenticado | Consulta aceptación y versión. |
| POST | `/auth/consentimiento` | Autenticado | Guarda aceptación y fecha. |
| POST | `/trabajadores/` | Admin | Crea perfil, rol y tipo de personal. |
| GET | `/trabajadores/` | Admin | Lista perfiles, horarios y sedes. |
| GET | `/trabajadores/{trabajador_id}` | Admin | Consulta un perfil. |
| PATCH | `/trabajadores/{trabajador_id}` | Admin | Edita datos, rol, estado y contraseña. |
| PATCH | `/trabajadores/{trabajador_id}/estado` | Admin | Activa/desactiva; impide desactivar al último admin activo. |
| POST | `/trabajadores/{trabajador_id}/foto-referencia` | Admin | Recibe y procesa foto de referencia, límite 5 MB. |
| GET | `/trabajadores/{trabajador_id}/foto-referencia` | Admin | Entrega foto de referencia. |
| GET | `/trabajadores/{trabajador_id}/horarios` | Autenticado (propietario o admin) | Consulta horario del trabajador. |
| PUT | `/trabajadores/{trabajador_id}/horarios` | Admin | Reemplaza horarios semanales. |
| GET | `/trabajadores/{trabajador_id}/ubicaciones` | Autenticado (propietario o admin) | Consulta sedes asignadas. |
| PUT | `/trabajadores/{trabajador_id}/ubicaciones` | Admin | Asigna varias sedes. |
| POST | `/asistencia/marcar` | Autenticado; solo su propia cuenta | Registra entrada/salida con coordenadas y foto recibida; calcula sede, horario, identidad experimental y riesgo. |
| GET | `/asistencia/historial/{trabajador_id}` | Autenticado (propietario o admin) | Historial de un trabajador, con fechas `desde` y `hasta`. |
| GET | `/asistencia/marcaciones/{marcacion_id}` | Autenticado (propietario o admin) | Devuelve datos de una marcación, incluidas coordenadas y distancia. |
| GET | `/asistencia/marcaciones/observadas` | Admin | Lista observadas y pendientes/rechazadas; admite paginación simple. |
| PATCH | `/asistencia/marcaciones/{marcacion_id}/revisar` | Admin | Aprueba/rechaza con comentario, revisor, fecha y registro de auditoría. |
| POST | `/asistencia/ubicaciones` | Admin | Crea sede, dirección, coordenadas y radio. |
| GET | `/asistencia/ubicaciones` | Autenticado | Admin ve todas; trabajador solo las asignadas. |
| DELETE | `/asistencia/ubicaciones/{ubicacion_id}` | Admin | Elimina sede. |
| GET | `/asistencia/reporte-horas/{trabajador_id}` | Autenticado (propietario o admin) | Resume horas observadas entre fechas. |
| GET | `/asistencia/reporte-horas/{trabajador_id}/exportar-excel` | Autenticado (propietario o admin) | Descarga Excel de un trabajador y período. |
| GET | `/asistencia/alertas-tardanza` | Admin | Lista entradas sobre un umbral de probabilidad del prototipo. |
| GET | `/asistencia/resumen` | Autenticado | Resumen diario; admin recibe también total de trabajadores activos. |

No existe endpoint de logout/revocación de JWT; la app elimina localmente su
token. El token expira según `ACCESS_TOKEN_EXPIRE_MINUTES` (60 por defecto).
El contador del resumen administrativo cuenta todas las cuentas activas,
incluido el admin (en esta demo muestra 16 cuentas: 15 trabajadores + admin).

## Panel web

Es una sola página (`panel_web/index.html`) con secciones y diálogos:

| Pantalla/sección | Contenido verificado |
|---|---|
| Inicio de sesión | Correo y contraseña. |
| Consentimiento | Diálogo al ingresar por primera vez, casilla y aceptación persistida. |
| Resumen | Horas/marcaciones del día; admin ve equipo activo y marcas por revisar. |
| Mi marcación | Formulario de entrada/salida, archivo de foto y geolocalización del navegador; disponible para trabajador. |
| Equipo | Lista, alta y edición de trabajadores, foto de referencia, horarios, sedes y estado. |
| Sedes | Alta y eliminación; coordenadas/radio. No hay edición de sede. |
| Horas trabajadas | Consulta por trabajador y fechas; descarga Excel. |
| Alertas de tardanza | Tabla de riesgo experimental y umbral. |
| Historial | Historial por persona con filtro de fechas. |
| Cuenta | Cambio de contraseña y cierre local de sesión. |

No se encontró una pantalla o llamada JavaScript para las rutas de lista y
revisión de marcaciones observadas. La revisión existe y se probó en el
backend, pero no está conectada a la interfaz web/móvil.

## App Flutter

En `mobile_app/lib/main.dart` se verifican: inicio de sesión; resumen;
marcación con cámara/galería y GPS; historial; directorio/admin; gestión de
sedes; informes con exportación; cuenta; diálogo de consentimiento y cambio
de contraseña. Las pantallas Equipo y Sedes son exclusivas de admin.

No hay pantalla de revisión de marcaciones observadas, mapa de detalle o
gráficos en la app. `flutter devices` detectó Windows, Chrome y Edge, pero no
un emulador Android/iOS; por eso no se generaron capturas móviles nativas.

## Capacidades y ausencias que importan para la tesina

| Funcionalidad | Evidencia/código | Estado |
|---|---|---|
| JWT, bcrypt, expiración y límite de login | `app/auth.py`, `app/routers/auth_router.py` | Existe. El bloqueo es memoria de proceso, no distribuido. |
| Trabajadores, tipos tienda/almacén/técnico, horario, sedes múltiples | Modelos, esquemas, routers y formulario admin | Existe. |
| Eliminación de trabajadores | No hay `DELETE`; el flujo es desactivar/reactivar una cuenta | **No existe borrado**; se conserva como inactiva. |
| Cálculo Haversine y radio de sedes asignadas | `app/geofencing.py` | Existe; fuera de radio se conserva como no válida/observada. |
| Entrada/salida, prevención de doble tipo consecutivo, tardanza y reporte | `app/routers/asistencia.py` | Existe; no es cálculo de planilla. |
| Aprobación/rechazo, comentario y auditoría | API de revisión y modelos | Existe en backend; **falta la interfaz**. Se aprobó una marca de prueba y quedó autor/revisor/fecha. |
| Aviso/consentimiento de ubicación y foto | Modal web/móvil y endpoints consent | Existe en forma básica. **No acredita por sí solo cumplimiento legal**: no hay evidencia de revisión legal, retención, retiro y tratamiento detallado biométrico. |
| Gráficos de asistencia/tardanzas/horas | Búsqueda en panel y Flutter; no hay librería/gráficos | **NO EXISTE**. |
| Rendimiento objetivo de carga menor a 2 s | No se ejecutó medición instrumentada de carga con usuarios/datos representativos | **NO MEDIBLE** con evidencia disponible. |
| Tabla global con filtros por fecha/persona/sede/estado | Solo historial individual con fechas y lista de observadas paginada | **NO EXISTE** como tabla/filtro global. |
| Detalle con fotografía de la marcación y mapa | La respuesta conserva coordenadas/distancia; la foto capturada no se persiste en la marcación | **NO EXISTE**. No hay mapa integrado. |
| Foto de referencia | Se guarda en archivos y el GET requiere admin | Existe; no se guarda evidencia fotográfica de cada marcación. |
| Reconocimiento facial | Haar + comparación de histogramas en gris, umbral 0.6 | Experimental; no son embeddings. |
| Detección de vida | Busca rostro y al menos un ojo con Haar (`detectar_vida`) | **Existe heurística**, no liveness robusto ni anti-spoofing validado. |
| Probabilidad de tardanza | Random Forest con filas sintéticas y etiqueta generada por fórmula | Prototipo; no entrenado con datos operativos reales. |
| Horas extras/pagables/planilla | El reporte suma intervalos entrada-salida; código indica que no descuenta refrigerio y no constituye liquidación | **NO EXISTE**. |
| Multiempresa, HTTPS desplegado y respaldos | Base SQLite local y configuración de desarrollo | **NO EXISTE evidencia de despliegue/HTTPS/multiempresa/backups**. |
| Índices de marcación por persona/fecha | No hay índice explícito en esas columnas del modelo `Marcacion` | **NO EXISTE** índice dedicado por trabajador/fecha. |

Las capturas de las pantallas efectivamente renderizadas están en
[capturas/](./capturas/). No se simuló la cámara, la ubicación física ni la
identidad de una persona.
