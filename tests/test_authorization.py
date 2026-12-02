import unittest

from app.main import app
from app import auth
from app.routers.asistencia import router as attendance_router
from app.routers.trabajadores import router as workers_router


class EndpointAuthorizationTests(unittest.TestCase):
    def test_admin_routes_depend_on_admin_guard(self):
        protected_routes = {
            ("/trabajadores/", "get"),
            ("/trabajadores/", "post"),
            ("/trabajadores/{trabajador_id}", "patch"),
            ("/trabajadores/{trabajador_id}/foto-referencia", "get"),
            ("/trabajadores/{trabajador_id}/foto-referencia", "post"),
            ("/trabajadores/{trabajador_id}/horarios", "put"),
            ("/trabajadores/{trabajador_id}/ubicaciones", "put"),
            ("/trabajadores/{trabajador_id}/estado", "patch"),
            ("/asistencia/reporte-horas/{trabajador_id}/exportar-excel", "get"),
            ("/asistencia/alertas-tardanza", "get"),
            ("/asistencia/ubicaciones", "post"),
            ("/asistencia/ubicaciones/{ubicacion_id}", "delete"),
        }
        paths = app.openapi()["paths"]

        for path, method in protected_routes:
            with self.subTest(route=(path, method)):
                operation = paths[path][method]
                self.assertTrue(
                    operation.get("security"),
                    f"{path} must require a bearer-authenticated account",
                )

    def test_location_creation_uses_admin_guard(self):
        route = next(
            route
            for route in attendance_router.routes
            if getattr(route, "path", None) == "/asistencia/ubicaciones"
            and "POST" in getattr(route, "methods", set())
        )
        dependencies = route.dependant.dependencies
        self.assertTrue(
            any(dependency.call is auth.obtener_administrador for dependency in dependencies),
            "Creating a location must require an administrator, not any signed-in user",
        )

    def test_worker_can_only_read_own_schedule(self):
        route = next(
            route
            for route in workers_router.routes
            if getattr(route, "path", None) == "/trabajadores/{trabajador_id}/horarios"
            and "GET" in getattr(route, "methods", set())
        )
        self.assertTrue(
            any(
                dependency.call is auth.obtener_trabajador_actual
                for dependency in route.dependant.dependencies
            ),
            "Reading a worker schedule must require an authenticated account",
        )

    def test_worker_location_read_requires_authenticated_account(self):
        route = next(
            route
            for route in workers_router.routes
            if getattr(route, "path", None) == "/trabajadores/{trabajador_id}/ubicaciones"
            and "GET" in getattr(route, "methods", set())
        )
        self.assertTrue(
            any(
                dependency.call is auth.obtener_trabajador_actual
                for dependency in route.dependant.dependencies
            )
        )

    def test_worker_location_assignment_requires_admin(self):
        route = next(
            route
            for route in workers_router.routes
            if getattr(route, "path", None) == "/trabajadores/{trabajador_id}/ubicaciones"
            and "PUT" in getattr(route, "methods", set())
        )
        self.assertTrue(
            any(
                dependency.call is auth.obtener_administrador
                for dependency in route.dependant.dependencies
            )
        )


if __name__ == "__main__":
    unittest.main()
