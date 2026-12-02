import os
import cv2
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app import auth, models, schemas
from app.facial_recognition import detectar_rostro

router = APIRouter(prefix="/trabajadores", tags=["Trabajadores"])

CARPETA_FOTOS = os.path.join(os.path.dirname(__file__), "..", "fotos_referencia")
os.makedirs(CARPETA_FOTOS, exist_ok=True)


@router.post("/", response_model=schemas.TrabajadorRespuesta)
def crear_trabajador(
    datos: schemas.TrabajadorCrear,
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    existe = db.query(models.Trabajador).filter(
        (models.Trabajador.correo == datos.correo) | (models.Trabajador.dni == datos.dni)
    ).first()
    if existe:
        raise HTTPException(status_code=400, detail="Ya existe un trabajador con ese correo o DNI")

    nuevo_trabajador = models.Trabajador(
        nombre_completo=datos.nombre_completo,
        dni=datos.dni,
        correo=datos.correo,
        cargo=datos.cargo,
        tipo_personal=datos.tipo_personal or "tienda",
        hashed_password=auth.hash_password(datos.password),
        rol=datos.rol,
    )
    db.add(nuevo_trabajador)
    db.commit()
    db.refresh(nuevo_trabajador)
    return nuevo_trabajador


@router.get("/", response_model=list[schemas.TrabajadorRespuesta])
def listar_trabajadores(
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    return (
        db.query(models.Trabajador)
        .options(
            selectinload(models.Trabajador.horarios),
            selectinload(models.Trabajador.ubicaciones),
        )
        .order_by(models.Trabajador.nombre_completo)
        .all()
    )


@router.get("/{trabajador_id}", response_model=schemas.TrabajadorRespuesta)
def obtener_trabajador(
    trabajador_id: int,
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    trabajador = db.query(models.Trabajador).filter(models.Trabajador.id == trabajador_id).first()
    if not trabajador:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")
    return trabajador


@router.get(
    "/{trabajador_id}/horarios",
    response_model=list[schemas.HorarioTrabajadorRespuesta],
)
def obtener_horarios_trabajador(
    trabajador_id: int,
    db: Session = Depends(get_db),
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
):
    trabajador = db.query(models.Trabajador).filter(
        models.Trabajador.id == trabajador_id
    ).first()
    if trabajador is None:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")
    if trabajador_actual.rol != "admin" and trabajador_actual.id != trabajador_id:
        raise HTTPException(
            status_code=403,
            detail="Solo puedes consultar tu propio horario",
        )
    return (
        db.query(models.HorarioTrabajador)
        .filter(models.HorarioTrabajador.trabajador_id == trabajador_id)
        .order_by(models.HorarioTrabajador.dia_semana)
        .all()
    )


@router.get(
    "/{trabajador_id}/ubicaciones",
    response_model=list[schemas.UbicacionPermitidaRespuesta],
)
def obtener_ubicaciones_trabajador(
    trabajador_id: int,
    db: Session = Depends(get_db),
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
):
    trabajador = (
        db.query(models.Trabajador)
        .options(selectinload(models.Trabajador.ubicaciones))
        .filter(models.Trabajador.id == trabajador_id)
        .first()
    )
    if trabajador is None:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")
    if trabajador_actual.rol != "admin" and trabajador_actual.id != trabajador_id:
        raise HTTPException(
            status_code=403,
            detail="Solo puedes consultar tus propias sedes asignadas",
        )
    return trabajador.ubicaciones


@router.put(
    "/{trabajador_id}/ubicaciones",
    response_model=list[schemas.UbicacionPermitidaRespuesta],
)
def actualizar_ubicaciones_trabajador(
    trabajador_id: int,
    datos: schemas.UbicacionesTrabajadorActualizar,
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    trabajador = (
        db.query(models.Trabajador)
        .options(selectinload(models.Trabajador.ubicaciones))
        .filter(models.Trabajador.id == trabajador_id)
        .first()
    )
    if trabajador is None:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")

    ubicaciones = (
        db.query(models.UbicacionPermitida)
        .filter(models.UbicacionPermitida.id.in_(datos.ubicacion_ids))
        .order_by(models.UbicacionPermitida.nombre)
        .all()
        if datos.ubicacion_ids
        else []
    )
    if len(ubicaciones) != len(datos.ubicacion_ids):
        raise HTTPException(
            status_code=422,
            detail="Una o más sedes indicadas no existen",
        )

    trabajador.ubicaciones = ubicaciones
    db.commit()
    return trabajador.ubicaciones


@router.put(
    "/{trabajador_id}/horarios",
    response_model=list[schemas.HorarioTrabajadorRespuesta],
)
def actualizar_horarios_trabajador(
    trabajador_id: int,
    datos: schemas.HorariosTrabajadorActualizar,
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    trabajador = db.query(models.Trabajador).filter(
        models.Trabajador.id == trabajador_id
    ).first()
    if trabajador is None:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")

    db.query(models.HorarioTrabajador).filter(
        models.HorarioTrabajador.trabajador_id == trabajador_id
    ).delete(synchronize_session=False)
    nuevos_horarios = [
        models.HorarioTrabajador(
            trabajador_id=trabajador_id,
            **horario.model_dump(),
        )
        for horario in datos.horarios
    ]
    db.add_all(nuevos_horarios)
    db.commit()
    return (
        db.query(models.HorarioTrabajador)
        .filter(models.HorarioTrabajador.trabajador_id == trabajador_id)
        .order_by(models.HorarioTrabajador.dia_semana)
        .all()
    )


@router.patch("/{trabajador_id}", response_model=schemas.TrabajadorRespuesta)
def actualizar_trabajador(
    trabajador_id: int,
    datos: schemas.TrabajadorActualizar,
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    trabajador = db.query(models.Trabajador).filter(
        models.Trabajador.id == trabajador_id
    ).first()
    if trabajador is None:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")

    cambios = datos.model_dump(exclude_unset=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="Indica al menos un dato para actualizar")
    campos_requeridos = {"nombre_completo", "dni", "correo", "rol", "activo", "password"}
    if any(campo in cambios and cambios[campo] is None for campo in campos_requeridos):
        raise HTTPException(status_code=422, detail="Los datos indicados no pueden quedar vacíos")

    if "nombre_completo" in cambios:
        cambios["nombre_completo"] = cambios["nombre_completo"].strip()
        if not cambios["nombre_completo"]:
            raise HTTPException(status_code=422, detail="El nombre no puede estar vacío")
    if "dni" in cambios:
        cambios["dni"] = cambios["dni"].strip()
        if not cambios["dni"]:
            raise HTTPException(status_code=422, detail="El documento no puede estar vacío")
    if "correo" in cambios:
        cambios["correo"] = str(cambios["correo"]).strip().lower()
    if "cargo" in cambios and cambios["cargo"] is not None:
        cambios["cargo"] = cambios["cargo"].strip() or None
    if "password" in cambios:
        cambios["hashed_password"] = auth.hash_password(cambios.pop("password"))

    identidad_cambiada = {
        campo: cambios[campo]
        for campo in ("correo", "dni")
        if campo in cambios
    }
    if identidad_cambiada:
        condiciones = []
        if "correo" in identidad_cambiada:
            condiciones.append(
                func.lower(models.Trabajador.correo) == identidad_cambiada["correo"]
            )
        if "dni" in identidad_cambiada:
            condiciones.append(models.Trabajador.dni == identidad_cambiada["dni"])
        duplicado = db.query(models.Trabajador).filter(
            models.Trabajador.id != trabajador_id,
            or_(*condiciones),
        ).first()
        if duplicado is not None:
            raise HTTPException(
                status_code=409,
                detail="Ya existe una cuenta con ese correo o documento",
            )

    if trabajador.id == administrador.id and (
        cambios.get("activo") is False or cambios.get("rol") == "trabajador"
    ):
        raise HTTPException(
            status_code=400,
            detail="No puedes desactivar ni quitar el rol de tu propia cuenta",
        )
    deja_de_ser_admin_activo = (
        trabajador.rol == "admin"
        and trabajador.activo
        and (
            cambios.get("activo") is False
            or cambios.get("rol") == "trabajador"
        )
    )
    if deja_de_ser_admin_activo:
        administradores_activos = db.query(models.Trabajador).filter(
            models.Trabajador.rol == "admin",
            models.Trabajador.activo.is_(True),
        ).count()
        if administradores_activos <= 1:
            raise HTTPException(
                status_code=400,
                detail="No se puede quitar o desactivar al último administrador activo",
            )

    for campo, valor in cambios.items():
        setattr(trabajador, campo, valor)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Ya existe una cuenta con ese correo o documento",
        ) from error
    db.refresh(trabajador)
    return trabajador


@router.post("/{trabajador_id}/foto-referencia")
def subir_foto_referencia(
    trabajador_id: int,
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    trabajador = db.query(models.Trabajador).filter(models.Trabajador.id == trabajador_id).first()
    if not trabajador:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")

    imagen_bytes = archivo.file.read(5 * 1024 * 1024 + 1)
    if len(imagen_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="La foto no puede superar 5 MB")
    rostro, _ = detectar_rostro(imagen_bytes)
    if rostro is None:
        raise HTTPException(
            status_code=400,
            detail="La foto debe ser una imagen válida que contenga un rostro detectable",
        )
    jpeg_ok, jpeg_bytes = cv2.imencode(".jpg", rostro)
    if not jpeg_ok:
        raise HTTPException(
            status_code=400,
            detail="No se pudo procesar la foto de referencia",
        )

    ruta_destino = os.path.join(CARPETA_FOTOS, f"trabajador_{trabajador_id}.jpg")
    with open(ruta_destino, "wb") as buffer:
        buffer.write(jpeg_bytes.tobytes())

    trabajador.ruta_foto_referencia = ruta_destino
    db.commit()

    return {"mensaje": "Foto de referencia guardada correctamente"}


@router.get("/{trabajador_id}/foto-referencia")
def obtener_foto_referencia(
    trabajador_id: int,
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    trabajador = db.query(models.Trabajador).filter(
        models.Trabajador.id == trabajador_id
    ).first()
    if trabajador is None:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")
    if not trabajador.ruta_foto_referencia or not os.path.isfile(
        trabajador.ruta_foto_referencia
    ):
        raise HTTPException(status_code=404, detail="El trabajador no tiene foto de referencia")
    return FileResponse(
        trabajador.ruta_foto_referencia,
        media_type="image/jpeg",
        filename=f"foto_referencia_{trabajador_id}.jpg",
    )


@router.patch("/{trabajador_id}/estado", response_model=schemas.TrabajadorRespuesta)
def actualizar_estado_trabajador(
    trabajador_id: int,
    activo: bool,
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    trabajador = db.query(models.Trabajador).filter(
        models.Trabajador.id == trabajador_id
    ).first()
    if trabajador is None:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")
    if trabajador.id == administrador.id and not activo:
        raise HTTPException(
            status_code=400,
            detail="No puedes desactivar tu propia cuenta de administrador",
        )
    if not activo and trabajador.rol == "admin":
        administradores_activos = db.query(models.Trabajador).filter(
            models.Trabajador.rol == "admin",
            models.Trabajador.activo.is_(True),
        ).count()
        if administradores_activos <= 1:
            raise HTTPException(
                status_code=400,
                detail="No se puede desactivar al último administrador activo",
            )
    trabajador.activo = activo
    db.commit()
    db.refresh(trabajador)
    return trabajador