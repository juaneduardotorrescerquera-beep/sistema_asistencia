# 02 — Pruebas ejecutadas

Fecha de ejecución: **01/12/2026**, en el entorno local disponible. Para
proteger `asistencia.db`, las pruebas Python usaron SQLite aislado dentro de
esta carpeta. Flutter se ejecutó sobre una copia temporal de las fuentes y
assets del proyecto; no se modificó el código original.

## Resultado

| Comando | Resultado real |
|---|---|
| `python -m pytest -q` | **48 passed, 20 subtests passed** (2.92 s) |
| `flutter test` | **5 tests passed** |
| `flutter analyze` | **No issues found** |

En el primer intento `pytest` no estaba instalado en el virtualenv. Se instaló
temporalmente bajo esta carpeta de evidencia y luego el comando solicitado
finalizó correctamente. El repositorio declara pruebas Python basadas en
`unittest`; pytest las descubrió y ejecutó.

## Conteo Python por archivo

| Archivo | Pruebas | Qué verifica |
|---|---:|---|
| `tests/test_asistencia.py` | 17 | Horarios, turnos nocturnos, marcaciones consecutivas, permisos por persona, sedes asignadas, alertas, filtros de fechas y cálculo de horas. |
| `tests/test_auth_router.py` | 7 | Perfil autenticado, cambio de contraseña, protección de hash y guardas por rol. |
| `tests/test_authorization.py` | 5 | Dependencias de autenticación/administración en rutas sensibles y lectura de horario/sedes. |
| `tests/test_geofencing.py` | 5 | Haversine, radio inclusivo y validación de coordenadas/radio. |
| `tests/test_health.py` | 2 | Respuesta de salud disponible y error de base de datos. |
| `tests/test_reporte_excel.py` | 1 | Estructura, metadatos, filtros, total y registros incompletos del Excel. |
| `tests/test_trabajadores.py` | 11 | Edición y validaciones, roles, horarios, sedes múltiples, restricciones de acceso. |
| **Total** | **48** | 20 subtests adicionales se ejecutaron dentro de los métodos parametrizados. |

## Prueba → qué verifica

| Prueba | Verificación |
|---|---|
| `test_schedule_status_classifies_on_time_late_early_and_outside_entries` | Puntualidad, tardanza, anticipación y fuera de horario. |
| `test_schedule_status_supports_overnight_shifts` | Salida correcta en turno que cruza medianoche. |
| `test_markings_without_a_schedule_are_not_blocked` | Permite marcar sin horario configurado. |
| `test_rejects_consecutive_markings_of_the_same_type` | Evita dos entradas consecutivas. |
| `test_worker_can_read_own_attendance` | Trabajador consulta su propia asistencia. |
| `test_admin_can_mark_own_attendance` | Admin puede registrar su propia marca. |
| `test_worker_cannot_read_another_workers_attendance` | Deniega lectura de asistencia ajena. |
| `test_admin_can_read_other_workers_attendance` | Admin puede consultar a otro trabajador. |
| `test_admin_alerts_return_recent_high_risk_entries` | Umbral y contenido de alertas de tardanza. |
| `test_geofence_only_accepts_sites_assigned_to_the_worker` | Solo sedes asignadas califican como geocerca válida. |
| `test_worker_location_list_contains_only_assigned_sites` | Lista de sedes restringida a asignadas. |
| `test_rechaza_marcar_por_otro_trabajador_antes_de_consultar_la_base` | Bloquea marcación por otro usuario antes de consultar DB. |
| `test_predictor_only_receives_entries_from_current_month` | Conteo de tardanzas previas del mes actual. |
| `test_attendance_query_applies_inclusive_date_range` | Filtro de fechas inclusivo. |
| `test_hours_add_multiple_entry_exit_pairs_in_same_day` | Suma varios pares de entrada/salida en un día. |
| `test_overnight_hours_are_attributed_to_the_entry_date` | Atribuye turno nocturno al día de entrada. |
| `test_report_includes_previous_night_exit_for_selected_date_range` | Incluye correctamente salida de turno nocturno en período. |
| `test_admin_accounts_can_be_created_by_an_existing_admin` | Validación de esquema de cuenta admin. |
| `test_profile_endpoint_returns_the_authenticated_worker` | Respuesta de perfil autenticado. |
| `test_worker_can_change_password_after_current_password_is_verified` | Cambio con contraseña vigente correcta. |
| `test_password_change_rejects_an_incorrect_current_password` | Rechazo de contraseña vigente incorrecta. |
| `test_worker_response_does_not_expose_stored_photo_path` | Oculta ruta interna de foto. |
| `test_non_admin_cannot_use_admin_dependencies` | Bloquea guardia de admin a trabajador. |
| `test_admin_can_use_admin_dependencies` | Acepta guardia de administrador. |
| `test_admin_routes_depend_on_admin_guard` | Rutas admin declaradas con dependencia autenticada. |
| `test_location_creation_uses_admin_guard` | Alta de sede exige admin. |
| `test_worker_can_only_read_own_schedule` | Horario exige autenticación y alcance propio. |
| `test_worker_location_read_requires_authenticated_account` | Lectura de sedes exige cuenta autenticada. |
| `test_worker_location_assignment_requires_admin` | Asignación de sedes exige admin. |
| `test_same_coordinates_have_zero_distance` | Haversine en coordenadas idénticas. |
| `test_one_degree_of_latitude_is_about_111_kilometres` | Magnitud aproximada por grado de latitud. |
| `test_geofence_includes_points_at_or_inside_radius` | Borde incluido y punto fuera excluido. |
| `test_rejects_coordinates_outside_geographic_ranges` | Límites válidos de latitud/longitud. |
| `test_rejects_non_positive_geofence_radius` | Radio mayor que cero. |
| `test_health_reports_database_connection` | Respuesta saludable con DB accesible. |
| `test_health_reports_unavailable_database` | HTTP 503 cuando la DB falla. |
| `test_excel_has_clear_metadata_filters_totals_and_incomplete_status` | Metadatos, tabla, total, filtro y marca incompleta en Excel. |
| `test_admin_can_edit_worker_profile_and_reset_password` | Edición de perfil y bcrypt al restablecer clave. |
| `test_admin_cannot_take_duplicate_email_or_document` | Rechazo de DNI/correo duplicado. |
| `test_last_admin_cannot_be_demoted_or_deactivated` | Evita bloqueo por quitar al último admin. |
| `test_empty_update_is_rejected` | Rechaza actualizaciones vacías. |
| `test_admin_can_change_another_admin_role_without_locking_out_system` | Cambio de rol si queda otro admin habilitado. |
| `test_admin_can_replace_weekly_schedule_and_worker_can_read_it` | Reemplazo y lectura de horario semanal. |
| `test_worker_profile_response_includes_its_assigned_schedule` | Horarios incluidos en respuesta del perfil. |
| `test_admin_can_assign_multiple_locations_and_worker_can_read_only_own` | Asignación múltiple y alcance propio. |
| `test_assigning_unknown_location_is_rejected_without_changing_assignments` | Rechaza sede inexistente sin cambiar asignación. |
| `test_worker_cannot_read_another_workers_schedule` | Deniega lectura de horario ajeno. |
| `test_weekly_schedule_rejects_duplicate_days_and_invalid_times` | Un día único y formato horario válido. |

## Flutter

La suite existente contiene un archivo, `mobile_app/test/widget_test.dart`,
con 5 pruebas:

| Prueba | Qué verifica |
|---|---|
| Configuración explícita de API | No usa localhost silenciosamente si falta `API_BASE_URL`. |
| Petición autenticada | URL y bearer token enviados al servidor configurado. |
| Error de validación | El mensaje de error del backend llega a la app. |
| Sesión vencida | Conserva el estado HTTP 401 para recuperación segura. |
| Descarga binaria | Preserva los bytes de respuesta de un reporte Excel. |

## Salidas auténticas resumidas

```text
pytest:
................................................     [100%]
48 passed, 20 subtests passed in 2.92s

flutter test:
00:00 +5: All tests passed!

flutter analyze:
Analyzing flutter_snapshot...
No issues found! (ran in 8.9s)
```

Registros de consola: [pytest_salida.txt](./pytest_salida.txt),
[unittest_salida.txt](./unittest_salida.txt),
[flutter_test_salida.txt](./flutter_test_salida.txt) y
[flutter_analyze_salida.txt](./flutter_analyze_salida.txt). El código de
retorno final fue 0 en los tres comandos de prueba/análisis.

## Alcance no cubierto por estas pruebas

No hay prueba de interfaz end-to-end con GPS/cámara reales, ni prueba de
despliegue/HTTPS, carga, rendimiento de 2 segundos o exactitud facial con
personas reales. La suite no demuestra cumplimiento legal ni uso en producción.
