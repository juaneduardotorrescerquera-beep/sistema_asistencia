"""Create an isolated synthetic SQLite demo and export via the real report handler."""

import asyncio
import os
import sys
from datetime import date, datetime, time, timedelta
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path(__file__).resolve().parent
DATABASE = OUTPUT / "04_datos_demo.sqlite"
os.environ["DATABASE_URL"] = f"sqlite:///{DATABASE.as_posix()}"
sys.path.insert(0, str(ROOT))

from app import auth, models
from app.database import Base, engine as app_engine
from app.routers.asistencia import exportar_reporte_excel


def weekdays(start, count):
    results = []
    current = start
    while len(results) < count:
        if current.weekday() < 5:
            results.append(current)
        current += timedelta(days=1)
    return results


async def read_response(response):
    return b"".join([chunk async for chunk in response.body_iterator])


def main():
    if DATABASE.exists():
        DATABASE.unlink()
    Base.metadata.create_all(bind=app_engine)
    sites_data = [
        ("Sede de prueba A", "Dirección ficticia A, Lima", -12.1218, -77.0282, 150),
        ("Sede de prueba B", "Dirección ficticia B, Lima", -12.0436, -76.9527, 180),
        ("Sede de prueba C", "Dirección ficticia C, Lima", -12.0920, -77.0070, 150),
    ]
    dates = weekdays(date(2026, 11, 4), 20)
    labels = ("tienda", "almacen", "tecnico")

    with Session(app_engine) as db:
        admin = models.Trabajador(
            nombre_completo="Administración de prueba",
            dni="90000000",
            correo="admin@example.com",
            hashed_password=auth.hash_password("SoloDemo123"),
            cargo="Administración",
            tipo_personal="tienda",
            rol="admin",
            activo=True,
        )
        sites = [
            models.UbicacionPermitida(
                nombre=name,
                direccion=address,
                latitud=lat,
                longitud=lon,
                radio_metros=radius,
            )
            for name, address, lat, lon, radius in sites_data
        ]
        workers = [
            models.Trabajador(
                nombre_completo=f"Trabajador de prueba {index:02d}",
                dni=f"90000{index:03d}",
                correo=f"trabajador{index:02d}@example.com",
                hashed_password=auth.hash_password("SoloDemo123"),
                cargo=f"Personal {labels[(index - 1) % len(labels)]}",
                tipo_personal=labels[(index - 1) % len(labels)],
                rol="trabajador",
                activo=True,
            )
            for index in range(1, 16)
        ]
        db.add_all([admin, *sites, *workers])
        db.flush()

        for worker_index, worker in enumerate(workers):
            assigned_site = sites[worker_index % len(sites)]
            worker.ubicaciones = [assigned_site]
            for weekday in range(5):
                db.add(
                    models.HorarioTrabajador(
                        trabajador_id=worker.id,
                        dia_semana=weekday,
                        hora_entrada="08:00",
                        hora_salida="17:00",
                        tolerancia_minutos=10,
                    )
                )

            for day_index, workday in enumerate(dates):
                delay = 15 if (day_index + worker_index) % 6 == 0 else 0
                observed_location = (day_index * 3 + worker_index) % 29 == 0
                low_similarity = (day_index + worker_index) % 31 == 0
                entry_time = datetime.combine(workday, time(8, delay))
                exit_time = datetime.combine(workday, time(17, 0))
                distance = 1250.0 if observed_location else 35.0
                similarity = 0.42 if low_similarity else 0.88
                entry_review = (
                    "pendiente" if observed_location or low_similarity or delay else "aprobada"
                )
                for kind, timestamp in (("entrada", entry_time), ("salida", exit_time)):
                    is_entry = kind == "entrada"
                    db.add(
                        models.Marcacion(
                            trabajador_id=worker.id,
                            fecha_hora=timestamp,
                            tipo=kind,
                            latitud_marcada=assigned_site.latitud + (0.01 if observed_location and is_entry else 0),
                            longitud_marcada=assigned_site.longitud + (0.01 if observed_location and is_entry else 0),
                            distancia_metros=distance if is_entry else 35.0,
                            ubicacion_valida=not (observed_location and is_entry),
                            identidad_verificada=not (low_similarity and is_entry),
                            similitud_facial=similarity if is_entry else 0.88,
                            probabilidad_tardanza=0.72 if delay and is_entry else 0.12 if is_entry else None,
                            horario_estado="tardanza" if delay and is_entry else "puntual",
                            horario_entrada_programada="08:00",
                            horario_salida_programada="17:00",
                            minutos_tardanza=delay if is_entry else 0,
                            estado_revision=entry_review if is_entry else "aprobada",
                        )
                    )
        db.commit()

        report_response = exportar_reporte_excel(
            trabajador_id=workers[0].id,
            desde=dates[0],
            hasta=dates[-1],
            db=db,
            trabajador_actual=admin,
        )
        report_bytes = asyncio.run(read_response(report_response))

        workbook = load_workbook(BytesIO(report_bytes))
        meta = workbook.create_sheet("Datos de prueba")
        for row in (
            ("CLASIFICACIÓN", "DATOS DE PRUEBA (no reales)"),
            ("Trabajadores de prueba", len(workers)),
            ("Sedes de prueba", len(sites)),
            ("Días hábiles", len(dates)),
            ("Fecha inicial", dates[0].isoformat()),
            ("Fecha final", dates[-1].isoformat()),
            ("Marcaciones", len(workers) * len(dates) * 2),
            ("Reporte real", "Función exportar_reporte_excel del backend"),
        ):
            meta.append(row)

        roster = workbook.create_sheet("Trabajadores demo")
        roster.append(("ID", "Nombre de prueba", "Tipo", "Correo reservado"))
        for worker in workers:
            roster.append((worker.id, worker.nombre_completo, worker.tipo_personal, worker.correo))

        locations = workbook.create_sheet("Sedes demo")
        locations.append(("ID", "Nombre", "Dirección", "Latitud", "Longitud", "Radio m"))
        for site in sites:
            locations.append(
                (site.id, site.nombre, site.direccion, site.latitud, site.longitud, site.radio_metros)
            )

        attendance = workbook.create_sheet("Marcaciones demo")
        attendance.append(
            ("Trabajador", "Fecha/hora", "Tipo", "Geocerca válida", "Distancia m",
             "Similitud facial", "Identidad verificada", "Estado horario", "Minutos tardanza",
             "Revisión")
        )
        for worker in workers:
            for mark in (
                db.query(models.Marcacion)
                .filter(models.Marcacion.trabajador_id == worker.id)
                .order_by(models.Marcacion.fecha_hora)
                .all()
            ):
                attendance.append(
                    (
                        worker.nombre_completo,
                        mark.fecha_hora,
                        mark.tipo,
                        mark.ubicacion_valida,
                        mark.distancia_metros,
                        mark.similitud_facial,
                        mark.identidad_verificada,
                        mark.horario_estado,
                        mark.minutos_tardanza,
                        mark.estado_revision,
                    )
                )
        workbook.save(OUTPUT / "04_datos_demo.xlsx")
        workbook.close()
        print(f"database={DATABASE}")
        print(f"workers={len(workers)}; sites={len(sites)}; weekdays={len(dates)}")
        print(f"marks={len(workers) * len(dates) * 2}")
        print(f"report_worker={workers[0].nombre_completo}")
        print(f"report_period={dates[0]}..{dates[-1]}")
        print(f"xlsx={OUTPUT / '04_datos_demo.xlsx'}")

    app_engine.dispose()


if __name__ == "__main__":
    main()
