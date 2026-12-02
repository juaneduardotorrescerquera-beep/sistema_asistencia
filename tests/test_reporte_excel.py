import asyncio
from datetime import date, datetime, time
from io import BytesIO
import unittest

import openpyxl
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import models
from app.database import Base
from app.routers.asistencia import exportar_reporte_excel


class ReporteExcelTests(unittest.TestCase):
    def test_excel_has_clear_metadata_filters_totals_and_incomplete_status(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=engine)

        with Session(engine) as db:
            trabajador = models.Trabajador(
                nombre_completo="Trabajador de prueba",
                dni="12345678",
                correo="excel@example.com",
                hashed_password="hash",
            )
            db.add(trabajador)
            db.flush()
            db.add_all(
                [
                    models.Marcacion(
                        trabajador_id=trabajador.id,
                        tipo="entrada",
                        fecha_hora=datetime(2026, 10, 1, 8),
                        latitud_marcada=0,
                        longitud_marcada=0,
                        horario_estado="tardanza",
                        minutos_tardanza=15,
                    ),
                    models.Marcacion(
                        trabajador_id=trabajador.id,
                        tipo="salida",
                        fecha_hora=datetime(2026, 10, 1, 16),
                        latitud_marcada=0,
                        longitud_marcada=0,
                        horario_estado="puntual",
                    ),
                    models.Marcacion(
                        trabajador_id=trabajador.id,
                        tipo="entrada",
                        fecha_hora=datetime(2026, 10, 2, 8),
                        latitud_marcada=0,
                        longitud_marcada=0,
                    ),
                ]
            )
            db.commit()

            respuesta = exportar_reporte_excel(
                trabajador_id=trabajador.id,
                desde=date(2026, 10, 1),
                hasta=date(2026, 10, 2),
                db=db,
                trabajador_actual=models.Trabajador(id=99, rol="admin"),
            )
            contenido = asyncio.run(
                self._leer_respuesta(respuesta.body_iterator)
            )

        libro = openpyxl.load_workbook(BytesIO(contenido), data_only=True)
        hoja = libro["Reporte de Horas"]
        self.assertEqual(hoja["A2"].value, "Trabajador")
        self.assertEqual(hoja["B2"].value, "Trabajador de prueba")
        self.assertEqual(hoja["E2"].value, "12345678")
        self.assertEqual(
            [hoja.cell(row=5, column=col).value for col in range(1, 8)],
            [
                "Fecha",
                "Entrada",
                "Salida",
                "Horas trabajadas",
                "Estado del registro",
                "Estado del horario",
                "Minutos de tardanza",
            ],
        )
        self.assertEqual(hoja["A6"].value.date(), date(2026, 10, 1))
        self.assertEqual(hoja["B6"].value, time(8))
        self.assertEqual(hoja["C6"].value, time(16))
        self.assertEqual(hoja["D6"].value, 8)
        self.assertEqual(hoja["E6"].value, "Completo")
        self.assertEqual(hoja["F6"].value, "puntual, tardanza")
        self.assertEqual(hoja["G6"].value, 15)
        self.assertEqual(hoja["E7"].value, "Falta salida")
        self.assertEqual(hoja["D8"].value, 8)
        self.assertEqual(hoja.freeze_panes, "A6")
        self.assertEqual(hoja.auto_filter.ref, "A5:G7")
        self.assertIn("No descuentan refrigerios", hoja["A13"].value)
        libro.close()
        engine.dispose()

    async def _leer_respuesta(self, iterator):
        return b"".join([chunk async for chunk in iterator])


if __name__ == "__main__":
    unittest.main()
