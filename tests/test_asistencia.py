from datetime import date, datetime, timedelta
from io import BytesIO
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from unittest.mock import Mock

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import models
from app.database import Base
from app.routers.asistencia import (
    _consultar_marcaciones,
    _obtener_reporte_periodo,
    _resumir_marcaciones,
    _evaluar_horario,
    _verificar_acceso_trabajador,
    alertas_tardanza,
    listar_ubicaciones,
    marcar_asistencia,
)


class MarcarAsistenciaTests(unittest.TestCase):
    def test_schedule_status_classifies_on_time_late_early_and_outside_entries(self):
        horario = models.HorarioTrabajador(
            dia_semana=0,
            hora_entrada="08:00",
            hora_salida="17:00",
            tolerancia_minutos=5,
        )

        cases = (
            (datetime(2026, 10, 12, 8, 5), "puntual", 0),
            (datetime(2026, 10, 12, 8, 16), "tardanza", 16),
            (datetime(2026, 10, 12, 7, 59), "anticipada", None),
            (datetime(2026, 10, 12, 17, 1), "fuera_horario", None),
        )
        for timestamp, expected_status, expected_minutes in cases:
            with self.subTest(timestamp=timestamp):
                result = _evaluar_horario([horario], timestamp, "entrada")
                self.assertEqual(result[0], expected_status)
                self.assertEqual(result[3], expected_minutes)
                self.assertEqual(result[1:3], ("08:00", "17:00"))

    def test_schedule_status_supports_overnight_shifts(self):
        horario = models.HorarioTrabajador(
            dia_semana=0,
            hora_entrada="22:00",
            hora_salida="06:00",
            tolerancia_minutos=5,
        )

        result = _evaluar_horario(
            [horario],
            datetime(2026, 10, 13, 5, 58),
            "salida",
        )

        self.assertEqual(result, ("puntual", "22:00", "06:00", 0))

    def test_markings_without_a_schedule_are_not_blocked(self):
        self.assertEqual(
            _evaluar_horario([], datetime(2026, 10, 12, 8), "entrada"),
            ("sin_horario", None, None, None),
        )

    def test_rejects_consecutive_markings_of_the_same_type(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)

        with Session(engine) as db:
            trabajador = models.Trabajador(
                nombre_completo="Trabajador de prueba",
                dni="00000013",
                correo="doble-marca@example.com",
                hashed_password="hash",
                ruta_foto_referencia="referencia.jpg",
                rol="trabajador",
            )
            db.add(trabajador)
            db.flush()
            db.add(
                models.Marcacion(
                    trabajador_id=trabajador.id,
                    tipo="entrada",
                    fecha_hora=models.hora_peru(),
                    latitud_marcada=-12.0464,
                    longitud_marcada=-77.0428,
                )
            )
            db.commit()

            with self.assertRaises(HTTPException) as error:
                marcar_asistencia(
                    trabajador_id=trabajador.id,
                    tipo="entrada",
                    latitud=-12.0464,
                    longitud=-77.0428,
                    foto=Mock(file=BytesIO(b"unused")),
                    db=db,
                    trabajador_actual=trabajador,
                )

        self.assertEqual(error.exception.status_code, 409)
        self.assertIn("Registra una salida", error.exception.detail)
        engine.dispose()

    def test_worker_can_read_own_attendance(self):
        trabajador = models.Trabajador(id=1, rol="trabajador")

        _verificar_acceso_trabajador(1, trabajador)

    def test_admin_can_mark_own_attendance(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)

        with Session(engine) as db:
            administrador = models.Trabajador(
                nombre_completo="Admin de prueba",
                dni="00000012",
                correo="admin-marca@example.com",
                hashed_password="hash",
                ruta_foto_referencia="referencia.jpg",
                rol="admin",
            )
            db.add(administrador)
            db.commit()

            with (
                patch(
                    "app.routers.asistencia.verificar_identidad",
                    return_value=(True, 0.95, True),
                ),
                patch(
                    "app.routers.asistencia.detectar_rostro",
                    return_value=(object(), (0, 0, 1, 1)),
                ),
                patch(
                    "app.routers.asistencia.predecir_probabilidad_tardanza",
                    return_value=0.1,
                ),
            ):
                marcacion = marcar_asistencia(
                    trabajador_id=administrador.id,
                    tipo="entrada",
                    latitud=-12.0464,
                    longitud=-77.0428,
                    foto=Mock(file=BytesIO(b"test image")),
                    db=db,
                    trabajador_actual=administrador,
                )

            self.assertEqual(marcacion.trabajador_id, administrador.id)
            self.assertEqual(marcacion.tipo, "entrada")

        engine.dispose()

    def test_worker_cannot_read_another_workers_attendance(self):
        trabajador = models.Trabajador(id=1, rol="trabajador")

        with self.assertRaises(HTTPException) as error:
            _verificar_acceso_trabajador(2, trabajador)

        self.assertEqual(error.exception.status_code, 403)

    def test_admin_can_read_other_workers_attendance(self):
        administrador = models.Trabajador(id=1, rol="admin")

        _verificar_acceso_trabajador(2, administrador)

    def test_admin_alerts_return_recent_high_risk_entries(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)

        with Session(engine) as db:
            trabajador = models.Trabajador(
                nombre_completo="Trabajador de prueba",
                dni="00000009",
                correo="alerta@example.com",
                hashed_password="hash",
                rol="trabajador",
            )
            db.add(trabajador)
            db.flush()
            db.add(
                models.Marcacion(
                    trabajador_id=trabajador.id,
                    tipo="entrada",
                    fecha_hora=models.hora_peru(),
                    latitud_marcada=-12.0464,
                    longitud_marcada=-77.0428,
                    probabilidad_tardanza=0.8,
                )
            )
            db.commit()

            resultado = alertas_tardanza(
                umbral=0.5,
                db=db,
                administrador=models.Trabajador(id=99, rol="admin"),
            )

        self.assertEqual(resultado["total_alertas"], 1)
        self.assertEqual(resultado["alertas"][0]["nombre_completo"], "Trabajador de prueba")
        engine.dispose()

    def test_geofence_only_accepts_sites_assigned_to_the_worker(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)

        with Session(engine) as db:
            trabajador = models.Trabajador(
                nombre_completo="Trabajador asignado",
                dni="00000010",
                correo="asignado@example.com",
                hashed_password="hash",
                ruta_foto_referencia="referencia.jpg",
            )
            sede_asignada = models.UbicacionPermitida(
                nombre="Sede autorizada",
                latitud=0,
                longitud=0,
                radio_metros=100,
            )
            sede_no_asignada = models.UbicacionPermitida(
                nombre="Sede no autorizada",
                latitud=0,
                longitud=1,
                radio_metros=100,
            )
            trabajador.ubicaciones = [sede_asignada]
            db.add_all([trabajador, sede_no_asignada])
            db.commit()

            with (
                patch(
                    "app.routers.asistencia.verificar_identidad",
                    return_value=(True, 0.95, True),
                ),
                patch(
                    "app.routers.asistencia.detectar_rostro",
                    return_value=(object(), (0, 0, 1, 1)),
                ),
                patch(
                    "app.routers.asistencia.predecir_probabilidad_tardanza",
                    return_value=0.1,
                ),
            ):
                marcacion = marcar_asistencia(
                    trabajador_id=trabajador.id,
                    tipo="entrada",
                    latitud=0,
                    longitud=1,
                    foto=Mock(file=BytesIO(b"test image")),
                    db=db,
                    trabajador_actual=trabajador,
                )

        self.assertFalse(marcacion.ubicacion_valida)
        self.assertGreater(marcacion.distancia_metros, 100000)
        engine.dispose()

    def test_worker_location_list_contains_only_assigned_sites(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)

        with Session(engine) as db:
            worker = models.Trabajador(
                nombre_completo="Trabajador asignado",
                dni="00000011",
                correo="sedes@example.com",
                hashed_password="hash",
            )
            assigned = models.UbicacionPermitida(
                nombre="Sede asignada",
                latitud=0,
                longitud=0,
                radio_metros=100,
            )
            unassigned = models.UbicacionPermitida(
                nombre="Sede de otra persona",
                latitud=1,
                longitud=1,
                radio_metros=100,
            )
            worker.ubicaciones = [assigned]
            db.add_all([worker, unassigned])
            db.commit()

            visible_locations = listar_ubicaciones(db, worker)

        self.assertEqual([location.nombre for location in visible_locations], ["Sede asignada"])
        engine.dispose()

    def test_rechaza_marcar_por_otro_trabajador_antes_de_consultar_la_base(self):
        db = Mock()

        with self.assertRaises(HTTPException) as error:
            marcar_asistencia(
                trabajador_id=2,
                tipo="entrada",
                latitud=-12.0464,
                longitud=-77.0428,
                foto=Mock(),
                db=db,
                trabajador_actual=models.Trabajador(id=1),
            )

        self.assertEqual(error.exception.status_code, 403)
        self.assertEqual(
            error.exception.detail,
            "No puedes registrar asistencia por otro trabajador",
        )
        db.query.assert_not_called()

    def test_predictor_only_receives_entries_from_current_month(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        now = models.hora_peru()
        start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        previous_month = start_of_month - timedelta(days=1)

        with Session(engine) as db:
            trabajador = models.Trabajador(
                nombre_completo="Trabajador de prueba",
                dni="00000001",
                correo="prueba@example.com",
                hashed_password="hash",
                ruta_foto_referencia="referencia.jpg",
            )
            db.add(trabajador)
            db.flush()
            db.add(
                models.UbicacionPermitida(
                    nombre="Sede de prueba",
                    latitud=-12.0464,
                    longitud=-77.0428,
                    radio_metros=100,
                )
            )
            for index in range(2):
                db.add(
                    models.Marcacion(
                        trabajador_id=trabajador.id,
                        tipo="entrada",
                        fecha_hora=previous_month - timedelta(days=index),
                        latitud_marcada=-12.0464,
                        longitud_marcada=-77.0428,
                    )
                )
            for index in range(3):
                db.add(
                    models.Marcacion(
                        trabajador_id=trabajador.id,
                        tipo="entrada",
                        fecha_hora=start_of_month + timedelta(minutes=index),
                        latitud_marcada=-12.0464,
                        longitud_marcada=-77.0428,
                    )
                )
            db.add(
                models.Marcacion(
                    trabajador_id=trabajador.id,
                    tipo="salida",
                    fecha_hora=start_of_month + timedelta(minutes=3),
                    latitud_marcada=-12.0464,
                    longitud_marcada=-77.0428,
                )
            )
            db.commit()

            with (
                patch(
                    "app.routers.asistencia.verificar_identidad",
                    return_value=(True, 0.95, True),
                ),
                patch(
                    "app.routers.asistencia.detectar_rostro",
                    return_value=(object(), (0, 0, 1, 1)),
                ),
                patch(
                    "app.routers.asistencia.predecir_probabilidad_tardanza",
                    return_value=0.1,
                ) as predictor,
            ):
                marcar_asistencia(
                    trabajador_id=trabajador.id,
                    tipo="entrada",
                    latitud=-12.0464,
                    longitud=-77.0428,
                    foto=Mock(file=BytesIO(b"test image")),
                    db=db,
                    trabajador_actual=trabajador,
                )

            self.assertEqual(predictor.call_args.kwargs["tardanzas_previas_mes"], 3)
            self.assertEqual(predictor.call_args.kwargs["fecha_hora"].month, now.month)

    def test_attendance_query_applies_inclusive_date_range(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)

        with Session(engine) as db:
            trabajador = models.Trabajador(
                nombre_completo="Trabajador de prueba",
                dni="00000002",
                correo="rango@example.com",
                hashed_password="hash",
            )
            db.add(trabajador)
            db.flush()
            for fecha_hora in (
                datetime(2026, 9, 30, 23, 59),
                datetime(2026, 10, 1, 0, 0),
                datetime(2026, 10, 31, 23, 59),
                datetime(2026, 11, 1, 0, 0),
            ):
                db.add(
                    models.Marcacion(
                        trabajador_id=trabajador.id,
                        tipo="entrada",
                        fecha_hora=fecha_hora,
                        latitud_marcada=0,
                        longitud_marcada=0,
                    )
                )
            db.commit()

            resultados = _consultar_marcaciones(
                db,
                trabajador.id,
                desde=date(2026, 10, 1),
                hasta=date(2026, 10, 31),
            )

        self.assertEqual(
            [registro.fecha_hora for registro in resultados],
            [datetime(2026, 10, 1), datetime(2026, 10, 31, 23, 59)],
        )

    def test_hours_add_multiple_entry_exit_pairs_in_same_day(self):
        marcaciones = [
            SimpleNamespace(tipo="entrada", fecha_hora=datetime(2026, 10, 1, 8)),
            SimpleNamespace(tipo="salida", fecha_hora=datetime(2026, 10, 1, 12)),
            SimpleNamespace(tipo="entrada", fecha_hora=datetime(2026, 10, 1, 13)),
            SimpleNamespace(tipo="salida", fecha_hora=datetime(2026, 10, 1, 17)),
        ]

        dias, total = _resumir_marcaciones(marcaciones)

        self.assertEqual(total, 8.0)
        self.assertEqual(dias[0]["horas_trabajadas"], 8.0)
        self.assertEqual(dias[0]["hora_entrada"], "08:00:00")
        self.assertEqual(dias[0]["hora_salida"], "17:00:00")

    def test_overnight_hours_are_attributed_to_the_entry_date(self):
        marcaciones = [
            SimpleNamespace(tipo="entrada", fecha_hora=datetime(2026, 10, 1, 22)),
            SimpleNamespace(tipo="salida", fecha_hora=datetime(2026, 10, 2, 6)),
        ]

        dias, total = _resumir_marcaciones(marcaciones)

        self.assertEqual(total, 8.0)
        self.assertEqual(dias[0]["fecha"], "2026-10-01")
        self.assertEqual(dias[0]["horas_trabajadas"], 8.0)
        self.assertEqual(dias[1]["fecha"], "2026-10-02")
        self.assertIsNone(dias[1]["horas_trabajadas"])

    def test_report_includes_previous_night_exit_for_selected_date_range(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)

        with Session(engine) as db:
            trabajador = models.Trabajador(
                nombre_completo="Turno nocturno",
                dni="00000003",
                correo="noche@example.com",
                hashed_password="hash",
            )
            db.add(trabajador)
            db.flush()
            db.add_all(
                [
                    models.Marcacion(
                        trabajador_id=trabajador.id,
                        tipo="entrada",
                        fecha_hora=datetime(2026, 10, 1, 22),
                        latitud_marcada=0,
                        longitud_marcada=0,
                    ),
                    models.Marcacion(
                        trabajador_id=trabajador.id,
                        tipo="salida",
                        fecha_hora=datetime(2026, 10, 2, 6),
                        latitud_marcada=0,
                        longitud_marcada=0,
                    ),
                ]
            )
            db.commit()

            dias, total = _obtener_reporte_periodo(
                db,
                trabajador.id,
                desde=date(2026, 10, 2),
                hasta=date(2026, 10, 2),
            )

        self.assertEqual(total, 0)
        self.assertEqual(len(dias), 1)
        self.assertEqual(dias[0]["fecha"], "2026-10-02")
        self.assertIsNone(dias[0]["horas_trabajadas"])


if __name__ == "__main__":
    unittest.main()
