import os
import logging

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import engine, Base, get_db
from app.routers import auth_router, trabajadores, asistencia

logger = logging.getLogger(__name__)

ubicaciones_trabajador_existia = inspect(engine).has_table("trabajador_ubicacion")
Base.metadata.create_all(bind=engine)
if not ubicaciones_trabajador_existia:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO trabajador_ubicacion (trabajador_id, ubicacion_id) "
                "SELECT trabajadores.id, ubicaciones_permitidas.id "
                "FROM trabajadores CROSS JOIN ubicaciones_permitidas"
            )
        )
if "rol" not in {column["name"] for column in inspect(engine).get_columns("trabajadores")}:
    with engine.begin() as connection:
        connection.execute(
            text(
                "ALTER TABLE trabajadores "
                "ADD COLUMN rol VARCHAR NOT NULL DEFAULT 'trabajador'"
            )
        )

columnas_marcaciones = {
    column["name"] for column in inspect(engine).get_columns("marcaciones")
}
columnas_horario = {
    "horario_estado": "VARCHAR NOT NULL DEFAULT 'sin_horario'",
    "horario_entrada_programada": "VARCHAR(5)",
    "horario_salida_programada": "VARCHAR(5)",
    "minutos_tardanza": "INTEGER",
}
with engine.begin() as connection:
    for nombre, definicion in columnas_horario.items():
        if nombre not in columnas_marcaciones:
            connection.execute(
                text(f"ALTER TABLE marcaciones ADD COLUMN {nombre} {definicion}")
            )

columnas_marcacion_revision = {
    "estado_revision": "VARCHAR(20) NOT NULL DEFAULT 'pendiente'",
    "comentario_revision": "VARCHAR",
    "revisada_por_id": "INTEGER",
    "revisada_en": "DATETIME",
}
columnas_marcaciones = {
    column["name"] for column in inspect(engine).get_columns("marcaciones")
}
with engine.begin() as connection:
    for nombre, definicion in columnas_marcacion_revision.items():
        if nombre not in columnas_marcaciones:
            connection.execute(
                text(f"ALTER TABLE marcaciones ADD COLUMN {nombre} {definicion}")
            )

trabajador_columns = {
    column["name"] for column in inspect(engine).get_columns("trabajadores")
}
if "tipo_personal" not in trabajador_columns:
    with engine.begin() as connection:
        connection.execute(
            text(
                "ALTER TABLE trabajadores "
                "ADD COLUMN tipo_personal VARCHAR(20) NOT NULL DEFAULT 'tienda'"
            )
        )

ubicacion_columns = {
    column["name"] for column in inspect(engine).get_columns("ubicaciones_permitidas")
}
if "direccion" not in ubicacion_columns:
    with engine.begin() as connection:
        connection.execute(
            text("ALTER TABLE ubicaciones_permitidas ADD COLUMN direccion VARCHAR")
        )

admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
if admin_email:
    with engine.begin() as connection:
        result = connection.execute(
            text(
                "UPDATE trabajadores SET rol = 'admin' "
                "WHERE lower(correo) = :correo"
            ),
            {"correo": admin_email},
        )
        if result.rowcount == 0:
            logger.warning(
                "ADMIN_EMAIL does not match an existing worker; no administrator was promoted."
            )

app = FastAPI(
    title="Sistema de Asistencia Inteligente - MATL Security and Network E.I.R.L.",
    description=(
        "API de asistencia con geolocalización y comparación facial experimental. "
        "La predicción de tardanzas es demostrativa y fue entrenada con datos sintéticos; "
        "no debe usarse para decisiones laborales."
    ),
    version="0.2.0 (avance)",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:8000,http://127.0.0.1:8000",
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(trabajadores.router)
app.include_router(asistencia.router)


@app.get("/health", tags=["Salud"])
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        logger.exception("Health check could not reach the database.")
        raise HTTPException(
            status_code=503,
            detail="El servicio de base de datos no está disponible",
        ) from error
    return {"status": "ok", "database": "ok"}


@app.get("/panel", include_in_schema=False)
def panel_web():
    return FileResponse(
        os.path.join(os.path.dirname(__file__), "..", "panel_web", "index.html"),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/panel/matl-favicon.svg", include_in_schema=False)
def favicon():
    return FileResponse(
        os.path.join(os.path.dirname(__file__), "..", "panel_web", "matl-favicon.svg"),
        media_type="image/svg+xml",
    )


@app.get("/panel/assets/{nombre_archivo}", include_in_schema=False)
def asset_panel(nombre_archivo: str):
    ruta = os.path.join(os.path.dirname(__file__), "..", "panel_web", "assets", nombre_archivo)
    if not os.path.isfile(ruta):
        raise HTTPException(status_code=404, detail="Archivo no encontrado")
    media_type = "font/ttf" if nombre_archivo.endswith(".ttf") else "application/octet-stream"
    return FileResponse(ruta, media_type=media_type)


@app.get("/panel/admin", include_in_schema=False)
@app.get("/panel/trabajador", include_in_schema=False)
def panel_por_rol():
    return panel_web()


@app.get("/")
def raiz():
    return {
        "mensaje": "Sistema de Asistencia Inteligente - API funcionando correctamente",
        "documentacion": "/docs",
    }