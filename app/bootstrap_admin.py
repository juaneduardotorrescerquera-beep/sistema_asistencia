import argparse
from getpass import getpass

from sqlalchemy import func, inspect, text

from app import auth, models
from app.database import Base, SessionLocal, engine
from app.schemas import TrabajadorCrear


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Crear el primer administrador o promover una cuenta existente."
    )
    parser.add_argument(
        "--promote-existing",
        metavar="EMAIL",
        help="Promueve una cuenta existente; requiere confirmación interactiva.",
    )
    args = parser.parse_args()
    Base.metadata.create_all(bind=engine)
    if "rol" not in {column["name"] for column in inspect(engine).get_columns("trabajadores")}:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE trabajadores "
                    "ADD COLUMN rol VARCHAR NOT NULL DEFAULT 'trabajador'"
                )
            )

    with SessionLocal() as db:
        if args.promote_existing:
            correo = args.promote_existing.strip().lower()
            trabajador = db.query(models.Trabajador).filter(
                func.lower(models.Trabajador.correo) == correo
            ).first()
            if trabajador is None:
                parser.error("No existe un trabajador con ese correo.")
            confirmacion = input(
                f"Escribe PROMOVER para dar permisos de administrador a {trabajador.correo}: "
            )
            if confirmacion != "PROMOVER":
                parser.exit(1, "No se realizaron cambios.\n")
        else:
            if db.query(models.Trabajador).count():
                parser.error(
                    "Ya hay trabajadores. Usa --promote-existing con una cuenta elegida."
                )
            nombre = input("Nombre completo del administrador: ").strip()
            dni = input("DNI: ").strip()
            correo = input("Correo: ").strip().lower()
            password = getpass("Contraseña (mínimo 8 caracteres): ")
            if len(password) < 8:
                parser.error("La contraseña debe tener al menos 8 caracteres.")
            confirmacion = getpass("Repite la contraseña: ")
            if password != confirmacion:
                parser.error("Las contraseñas no coinciden.")
            cuenta = TrabajadorCrear(
                nombre_completo=nombre,
                dni=dni,
                correo=correo,
                password=password,
            )
            trabajador = models.Trabajador(
                nombre_completo=cuenta.nombre_completo,
                dni=cuenta.dni,
                correo=str(cuenta.correo),
                hashed_password=auth.hash_password(cuenta.password),
                rol="admin",
                activo=True,
            )
            db.add(trabajador)

        trabajador.rol = "admin"
        db.commit()
        print(f"Permisos de administrador habilitados para {trabajador.correo}.")


if __name__ == "__main__":
    main()
