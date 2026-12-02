import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException

from app import auth, models, schemas
from app.routers.auth_router import cambiar_contrasena, obtener_perfil_actual


class CurrentProfileTests(unittest.TestCase):
    def test_admin_accounts_can_be_created_by_an_existing_admin(self):
        datos = schemas.TrabajadorCrear(
            nombre_completo="Administradora",
            dni="00000008",
            correo="admin@example.com",
            password="segura123",
            rol="admin",
        )

        self.assertEqual(datos.rol, "admin")

    def test_profile_endpoint_returns_the_authenticated_worker(self):
        trabajador = models.Trabajador(id=7, nombre_completo="Trabajador")

        self.assertIs(obtener_perfil_actual(trabajador_actual=trabajador), trabajador)

    def test_worker_can_change_password_after_current_password_is_verified(self):
        trabajador = models.Trabajador(id=7, hashed_password="old-hash")
        db = Mock()
        datos = schemas.CambioContrasenaRequest(
            contrasena_actual="actual123",
            contrasena_nueva="nueva1234",
        )

        with (
            patch("app.routers.auth_router.auth.verificar_password", side_effect=[True, False]),
            patch("app.routers.auth_router.auth.hash_password", return_value="new-hash"),
        ):
            resultado = cambiar_contrasena(
                datos=datos,
                trabajador_actual=trabajador,
                db=db,
            )

        self.assertEqual(resultado["mensaje"], "Contraseña actualizada correctamente")
        self.assertEqual(trabajador.hashed_password, "new-hash")
        db.commit.assert_called_once()

    def test_password_change_rejects_an_incorrect_current_password(self):
        trabajador = models.Trabajador(id=7, hashed_password="old-hash")
        datos = schemas.CambioContrasenaRequest(
            contrasena_actual="incorrecta",
            contrasena_nueva="nueva1234",
        )

        with patch("app.routers.auth_router.auth.verificar_password", return_value=False):
            with self.assertRaises(HTTPException) as error:
                cambiar_contrasena(
                    datos=datos,
                    trabajador_actual=trabajador,
                    db=Mock(),
                )

        self.assertEqual(error.exception.status_code, 400)

    def test_worker_response_does_not_expose_stored_photo_path(self):
        trabajador = models.Trabajador(
            id=7,
            nombre_completo="Trabajador",
            dni="00000007",
            correo="trabajador@example.com",
            cargo="Técnico",
            activo=True,
            rol="trabajador",
            ruta_foto_referencia="private/foto.jpg",
        )
        respuesta = schemas.TrabajadorRespuesta.model_validate(trabajador)

        self.assertTrue(respuesta.tiene_foto_referencia)
        self.assertNotIn("ruta_foto_referencia", respuesta.model_dump())

    def test_non_admin_cannot_use_admin_dependencies(self):
        trabajador = models.Trabajador(id=7, nombre_completo="Trabajador", rol="trabajador")

        with self.assertRaises(HTTPException) as error:
            auth.obtener_administrador(trabajador_actual=trabajador)

        self.assertEqual(error.exception.status_code, 403)

    def test_admin_can_use_admin_dependencies(self):
        administrador = models.Trabajador(id=1, nombre_completo="Administradora", rol="admin")

        self.assertIs(auth.obtener_administrador(trabajador_actual=administrador), administrador)


if __name__ == "__main__":
    unittest.main()
