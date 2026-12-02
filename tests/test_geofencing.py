import unittest
from pydantic import ValidationError

from app.geofencing import calcular_distancia_haversine, validar_geofencing
from app.schemas import MarcacionCrear, UbicacionPermitidaCrear


class GeofencingTests(unittest.TestCase):
    def test_same_coordinates_have_zero_distance(self):
        self.assertEqual(
            calcular_distancia_haversine(-12.0464, -77.0428, -12.0464, -77.0428),
            0,
        )

    def test_one_degree_of_latitude_is_about_111_kilometres(self):
        distance = calcular_distancia_haversine(0, 0, 1, 0)

        self.assertAlmostEqual(distance, 111_195, delta=100)

    def test_geofence_includes_points_at_or_inside_radius(self):
        inside, distance = validar_geofencing(-12.0464, -77.0428, -12.0464, -77.0428, 100)
        boundary_distance = calcular_distancia_haversine(
            -12.0464, -77.0428, -12.0464, -77.0423
        )
        boundary, _ = validar_geofencing(
            -12.0464, -77.0428, -12.0464, -77.0423, boundary_distance
        )
        outside, _ = validar_geofencing(-12.0464, -77.0428, -12.0364, -77.0428, 100)

        self.assertTrue(inside)
        self.assertEqual(distance, 0)
        self.assertTrue(boundary)
        self.assertFalse(outside)

    def test_rejects_coordinates_outside_geographic_ranges(self):
        with self.assertRaises(ValidationError):
            MarcacionCrear(
                trabajador_id=1,
                tipo="entrada",
                latitud=91,
                longitud=-77,
            )

        with self.assertRaises(ValidationError):
            UbicacionPermitidaCrear(
                nombre="Ubicación inválida",
                latitud=-12,
                longitud=-181,
            )

    def test_rejects_non_positive_geofence_radius(self):
        with self.assertRaises(ValidationError):
            UbicacionPermitidaCrear(
                nombre="Ubicación inválida",
                latitud=-12,
                longitud=-77,
                radio_metros=0,
            )


if __name__ == "__main__":
    unittest.main()
