import argparse
from datetime import datetime, timedelta
import random

from app import auth, models
from app.database import Base, SessionLocal, engine


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if args.reset:
            db.query(models.RegistroAuditoria).delete()
            db.query(models.Consentimiento).delete()
            db.query(models.Marcacion).delete()
            db.query(models.HorarioTrabajador).delete()
            db.query(models.UbicacionPermitida).delete()
            db.query(models.Trabajador).delete()
            db.commit()

        if db.query(models.Trabajador).count():
            parser.exit(
                1,
                "La base ya tiene datos. Ejecuta de nuevo con --reset para reemplazar la demo.\n",
            )

        admin = models.Trabajador(
            nombre_completo="Gerencia MATL",
            dni="70000001",
            correo="admin@matl.demo",
            hashed_password=auth.hash_password("Admin1234"),
            cargo="Gerencia",
            tipo_personal="tienda",
            rol="admin",
            activo=True,
        )
        db.add(admin)

        sedes = [
            models.UbicacionPermitida(
                nombre="Tienda MATL Miraflores",
                direccion="Av. Larco, Miraflores",
                latitud=-12.1218,
                longitud=-77.0282,
                radio_metros=150,
            ),
            models.UbicacionPermitida(
                nombre="Almacén MATL Ate",
                direccion="Av. La Molina, Ate",
                latitud=-12.0436,
                longitud=-76.9527,
                radio_metros=180,
            ),
            models.UbicacionPermitida(
                nombre="Base Técnica San Borja",
                direccion="Av. San Luis, San Borja",
                latitud=-12.0920,
                longitud=-77.0070,
                radio_metros=150,
            ),
        ]
        db.add_all(sedes)

        nombres = [
            ("Lucía Ramos", "Vendedora", "tienda"),
            ("Carlos Mendoza", "Asistente de tienda", "tienda"),
            ("Ana Flores", "Cajera", "tienda"),
            ("Miguel Torres", "Supervisor de tienda", "tienda"),
            ("Jorge Paredes", "Almacenero", "almacen"),
            ("Mariela Soto", "Despacho", "almacen"),
            ("Pedro Quispe", "Inventario", "almacen"),
            ("Diana Chávez", "Recepción", "almacen"),
            ("Luis Vega", "Técnico instalador", "tecnico"),
            ("Renzo Díaz", "Técnico de redes", "tecnico"),
            ("Natalia Rivas", "Técnica de equipos", "tecnico"),
            ("Kevin Huamán", "Técnico de campo", "tecnico"),
            ("Sofía León", "Coordinadora técnica", "tecnico"),
            ("Raúl Campos", "Técnico soporte", "tecnico"),
        ]
        trabajadores = []
        for index, (nombre, cargo, tipo) in enumerate(nombres, start=1):
            trabajador = models.Trabajador(
                nombre_completo=nombre,
                dni=f"71000{index:03d}",
                correo=f"trabajador{index}@matl.demo",
                hashed_password=auth.hash_password("MATL2026"),
                cargo=cargo,
                tipo_personal=tipo,
                rol="trabajador",
                activo=True,
            )
            db.add(trabajador)
            trabajadores.append(trabajador)

        db.flush()
        for index, trabajador in enumerate(trabajadores):
            if trabajador.tipo_personal == "tienda":
                asignadas = [sedes[0]]
            elif trabajador.tipo_personal == "almacen":
                asignadas = [sedes[1]]
            else:
                asignadas = [sedes[2], sedes[0]]
            trabajador.ubicaciones = asignadas
            for dia in range(6 if index % 5 else 5):
                db.add(
                    models.HorarioTrabajador(
                        trabajador_id=trabajador.id,
                        dia_semana=dia,
                        hora_entrada="08:00",
                        hora_salida="17:00",
                        tolerancia_minutos=10,
                    )
                )

        random.seed(2026)
        hoy = models.hora_peru().replace(hour=0, minute=0, second=0, microsecond=0)
        for index, trabajador in enumerate(trabajadores):
            for offset in range(21, -1, -1):
                fecha = hoy - timedelta(days=offset)
                if fecha.weekday() >= 6:
                    continue

                sede = trabajador.ubicaciones[0]
                tardanza = random.choice([0, 0, 0, 8, 12, 20, 35])
                entrada = fecha.replace(hour=8, minute=tardanza)
                salida = fecha.replace(hour=17, minute=random.choice([0, 5, 55]))
                entrada_valida = random.random() > 0.08
                identidad_valida = random.random() > 0.12
                observada = random.random() < 0.04

                if observada:
                    latitud = sede.latitud + 0.01
                    longitud = sede.longitud + 0.01
                    distancia = 1400.0
                elif entrada_valida:
                    latitud = sede.latitud
                    longitud = sede.longitud
                    distancia = random.choice([12.0, 28.0, 55.0, 82.0])
                else:
                    latitud = sede.latitud + 0.002
                    longitud = sede.longitud + 0.002
                    distancia = 260.0

                entrada_estado = "tardanza" if tardanza > 10 else "puntual"
                db.add_all([
                    models.Marcacion(
                        trabajador_id=trabajador.id,
                        fecha_hora=entrada,
                        tipo="entrada",
                        latitud_marcada=latitud,
                        longitud_marcada=longitud,
                        distancia_metros=distancia,
                        ubicacion_valida=entrada_valida and not observada,
                        identidad_verificada=identidad_valida,
                        similitud_facial=round(random.uniform(0.62, 0.98), 4),
                        probabilidad_tardanza=round(random.uniform(0.15, 0.85), 4),
                        horario_estado=entrada_estado,
                        horario_entrada_programada="08:00",
                        horario_salida_programada="17:00",
                        minutos_tardanza=tardanza if tardanza > 10 else 0,
                        estado_revision="pendiente" if observada or not identidad_valida else "aprobada",
                    ),
                    models.Marcacion(
                        trabajador_id=trabajador.id,
                        fecha_hora=salida,
                        tipo="salida",
                        latitud_marcada=sede.latitud,
                        longitud_marcada=sede.longitud,
                        distancia_metros=random.choice([12.0, 28.0, 55.0, 82.0]),
                        ubicacion_valida=True,
                        identidad_verificada=random.random() > 0.08,
                        similitud_facial=round(random.uniform(0.62, 0.98), 4),
                        horario_estado="puntual",
                        horario_entrada_programada="08:00",
                        horario_salida_programada="17:00",
                        estado_revision="pendiente",
                    ),
                ])

        db.commit()
        print("Demostración creada.")
        print("Admin: admin@matl.demo")
        print("Contraseña admin: Admin1234")
        print("Trabajador: trabajador1@matl.demo")
        print("Contraseña trabajador: MATL2026")


if __name__ == "__main__":
    main()
