import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import auth, models, schemas
from app.database import Base
from app.routers.trabajadores import (
    actualizar_horarios_trabajador,
    actualizar_ubicaciones_trabajador,
    actualizar_trabajador,
    obtener_horarios_trabajador,
    obtener_ubicaciones_trabajador,
)


class ActualizarTrabajadorTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.db = self.session_factory()
        self.admin = models.Trabajador(
            nombre_completo="Admin",
            dni="100",
            correo="admin@example.com",
            hashed_password="hashed-admin",
            rol="admin",
            activo=True,
        )
        self.worker = models.Trabajador(
            nombre_completo="Trabajador",
            dni="200",
            correo="worker@example.com",
            hashed_password="hashed-worker",
            rol="trabajador",
            activo=True,
        )
        self.db.add_all([self.admin, self.worker])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_admin_can_edit_worker_profile_and_reset_password(self):
        datos = schemas.TrabajadorActualizar(
            nombre_completo="  Nombre actualizado  ",
            dni="201",
            correo="nuevo@example.com",
            cargo="  Técnico  ",
            password="contraseña-segura",
        )

        actualizada = actualizar_trabajador(
            self.worker.id,
            datos,
            self.db,
            self.admin,
        )

        self.assertEqual(actualizada.nombre_completo, "Nombre actualizado")
        self.assertEqual(actualizada.dni, "201")
        self.assertEqual(actualizada.correo, "nuevo@example.com")
        self.assertEqual(actualizada.cargo, "Técnico")
        self.assertTrue(
            auth.verificar_password("contraseña-segura", actualizada.hashed_password)
        )
        self.assertNotIn("hashed_password", schemas.TrabajadorRespuesta.model_validate(
            actualizada
        ).model_dump())

    def test_admin_cannot_take_duplicate_email_or_document(self):
        for datos in (
            schemas.TrabajadorActualizar(correo="admin@example.com"),
            schemas.TrabajadorActualizar(dni="100"),
        ):
            with self.subTest(datos=datos.model_dump(exclude_unset=True)):
                with self.assertRaises(HTTPException) as error:
                    actualizar_trabajador(
                        self.worker.id,
                        datos,
                        self.db,
                        self.admin,
                    )
                self.assertEqual(error.exception.status_code, 409)

    def test_last_admin_cannot_be_demoted_or_deactivated(self):
        for datos in (
            schemas.TrabajadorActualizar(rol="trabajador"),
            schemas.TrabajadorActualizar(activo=False),
        ):
            with self.subTest(datos=datos.model_dump(exclude_unset=True)):
                with self.assertRaises(HTTPException) as error:
                    actualizar_trabajador(
                        self.admin.id,
                        datos,
                        self.db,
                        self.admin,
                    )
                self.assertEqual(error.exception.status_code, 400)

    def test_empty_update_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            actualizar_trabajador(
                self.worker.id,
                schemas.TrabajadorActualizar(),
                self.db,
                self.admin,
            )

        self.assertEqual(error.exception.status_code, 400)

    def test_admin_can_change_another_admin_role_without_locking_out_system(self):
        self.worker.rol = "admin"
        self.db.commit()

        actualizada = actualizar_trabajador(
            self.worker.id,
            schemas.TrabajadorActualizar(rol="trabajador"),
            self.db,
            self.admin,
        )

        self.assertEqual(actualizada.rol, "trabajador")

    def test_admin_can_replace_weekly_schedule_and_worker_can_read_it(self):
        datos = schemas.HorariosTrabajadorActualizar(
            horarios=[
                schemas.HorarioTrabajadorBase(
                    dia_semana=0,
                    hora_entrada="08:00",
                    hora_salida="17:00",
                    tolerancia_minutos=10,
                ),
                schemas.HorarioTrabajadorBase(
                    dia_semana=2,
                    hora_entrada="22:00",
                    hora_salida="06:00",
                    tolerancia_minutos=5,
                ),
            ]
        )

        guardados = actualizar_horarios_trabajador(
            self.worker.id,
            datos,
            self.db,
            self.admin,
        )
        leidos = obtener_horarios_trabajador(
            self.worker.id,
            self.db,
            self.worker,
        )

        self.assertEqual(
            [(item.dia_semana, item.hora_entrada, item.hora_salida) for item in leidos],
            [(0, "08:00", "17:00"), (2, "22:00", "06:00")],
        )
        self.assertEqual(guardados[0].tolerancia_minutos, 10)

    def test_worker_profile_response_includes_its_assigned_schedule(self):
        self.worker.horarios.append(
            models.HorarioTrabajador(
                dia_semana=0,
                hora_entrada="08:00",
                hora_salida="17:00",
                tolerancia_minutos=5,
            )
        )
        self.db.commit()

        respuesta = schemas.TrabajadorRespuesta.model_validate(self.worker)

        self.assertEqual(
            [
                (
                    horario.dia_semana,
                    horario.hora_entrada,
                    horario.hora_salida,
                    horario.tolerancia_minutos,
                )
                for horario in respuesta.horarios
            ],
            [(0, "08:00", "17:00", 5)],
        )

    def test_admin_can_assign_multiple_locations_and_worker_can_read_only_own(self):
        sede_a = models.UbicacionPermitida(
            nombre="Sede A",
            latitud=-12.0,
            longitud=-77.0,
            radio_metros=100,
        )
        sede_b = models.UbicacionPermitida(
            nombre="Obra B",
            latitud=-12.1,
            longitud=-77.1,
            radio_metros=150,
        )
        self.db.add_all([sede_a, sede_b])
        self.db.commit()

        asignadas = actualizar_ubicaciones_trabajador(
            self.worker.id,
            schemas.UbicacionesTrabajadorActualizar(
                ubicacion_ids=[sede_b.id, sede_a.id]
            ),
            self.db,
            self.admin,
        )
        propias = obtener_ubicaciones_trabajador(
            self.worker.id,
            self.db,
            self.worker,
        )
        otro_trabajador = models.Trabajador(
            nombre_completo="Otro",
            dni="301",
            correo="otro-sede@example.com",
            hashed_password="hashed",
            rol="trabajador",
        )
        self.db.add(otro_trabajador)
        self.db.commit()

        self.assertEqual(
            {ubicacion.nombre for ubicacion in asignadas},
            {"Sede A", "Obra B"},
        )
        self.assertEqual(
            {ubicacion.id for ubicacion in propias},
            {sede_a.id, sede_b.id},
        )
        with self.assertRaises(HTTPException) as error:
            obtener_ubicaciones_trabajador(
                self.worker.id,
                self.db,
                otro_trabajador,
            )
        self.assertEqual(error.exception.status_code, 403)

    def test_assigning_unknown_location_is_rejected_without_changing_assignments(self):
        sede = models.UbicacionPermitida(
            nombre="Sede",
            latitud=-12.0,
            longitud=-77.0,
            radio_metros=100,
        )
        self.db.add(sede)
        self.db.commit()
        self.worker.ubicaciones = [sede]
        self.db.commit()

        with self.assertRaises(HTTPException) as error:
            actualizar_ubicaciones_trabajador(
                self.worker.id,
                schemas.UbicacionesTrabajadorActualizar(ubicacion_ids=[999]),
                self.db,
                self.admin,
            )

        self.assertEqual(error.exception.status_code, 422)
        self.assertEqual([item.id for item in self.worker.ubicaciones], [sede.id])

    def test_worker_cannot_read_another_workers_schedule(self):
        otro_trabajador = models.Trabajador(
            nombre_completo="Otro",
            dni="300",
            correo="otro@example.com",
            hashed_password="hashed",
            rol="trabajador",
        )
        self.db.add(otro_trabajador)
        self.db.commit()

        with self.assertRaises(HTTPException) as error:
            obtener_horarios_trabajador(
                self.worker.id,
                self.db,
                otro_trabajador,
            )

        self.assertEqual(error.exception.status_code, 403)

    def test_weekly_schedule_rejects_duplicate_days_and_invalid_times(self):
        with self.assertRaises(ValueError):
            schemas.HorariosTrabajadorActualizar(
                horarios=[
                    schemas.HorarioTrabajadorBase(
                        dia_semana=0,
                        hora_entrada="08:00",
                        hora_salida="17:00",
                    ),
                    schemas.HorarioTrabajadorBase(
                        dia_semana=0,
                        hora_entrada="09:00",
                        hora_salida="18:00",
                    ),
                ]
            )
        with self.assertRaises(ValueError):
            schemas.HorarioTrabajadorBase(
                dia_semana=0,
                hora_entrada="25:00",
                hora_salida="17:00",
            )


if __name__ == "__main__":
    unittest.main()
