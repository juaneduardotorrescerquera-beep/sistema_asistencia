from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from datetime import timedelta

from app.database import get_db
from app import models, schemas, auth

router = APIRouter(prefix="/auth", tags=["Autenticación"])
_intentos_login = {}
_max_intentos_login = 5
_bloqueo_minutos = 15


@router.post("/login", response_model=schemas.Token)
def login(datos: schemas.LoginRequest, db: Session = Depends(get_db)):
    correo = datos.correo.lower()
    ahora = models.hora_peru()
    intento = _intentos_login.get(correo)
    if intento and ahora < intento["hasta"]:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiados intentos. Espera 15 minutos antes de volver a iniciar sesión.",
        )
    if intento and ahora >= intento["hasta"]:
        _intentos_login.pop(correo, None)
    trabajador = db.query(models.Trabajador).filter(
        models.Trabajador.correo == datos.correo
    ).first()

    if not trabajador or not auth.verificar_password(datos.password, trabajador.hashed_password):
        actual = _intentos_login.get(correo)
        fallos = (actual["fallos"] + 1 if actual else 1)
        hasta = ahora
        if fallos >= _max_intentos_login:
            hasta = ahora.replace(second=0, microsecond=0) + timedelta(
                minutes=_bloqueo_minutos
            )
        _intentos_login[correo] = {"fallos": fallos, "hasta": hasta}
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos",
        )

    if not trabajador.activo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El trabajador se encuentra inactivo",
        )

    access_token = auth.crear_access_token(data={"sub": str(trabajador.id)})
    _intentos_login.pop(correo, None)
    return schemas.Token(access_token=access_token)


@router.get("/me", response_model=schemas.TrabajadorRespuesta)
def obtener_perfil_actual(
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
):
    return trabajador_actual


@router.post("/change-password")
def cambiar_contrasena(
    datos: schemas.CambioContrasenaRequest,
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
    db: Session = Depends(get_db),
):
    if not auth.verificar_password(
        datos.contrasena_actual,
        trabajador_actual.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña actual no es correcta",
        )
    if auth.verificar_password(
        datos.contrasena_nueva,
        trabajador_actual.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña nueva debe ser diferente",
        )

    trabajador_actual.hashed_password = auth.hash_password(datos.contrasena_nueva)
    db.add(trabajador_actual)
    db.commit()
    return {"mensaje": "Contraseña actualizada correctamente"}


@router.get("/consentimiento")
def obtener_consentimiento(
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
    db: Session = Depends(get_db),
):
    consentimiento = (
        db.query(models.Consentimiento)
        .filter(models.Consentimiento.trabajador_id == trabajador_actual.id)
        .first()
    )
    return {
        "aceptado": bool(consentimiento and consentimiento.aceptado),
        "version": consentimiento.version if consentimiento else None,
        "aceptado_en": consentimiento.aceptado_en if consentimiento else None,
    }


@router.post("/consentimiento")
def registrar_consentimiento(
    datos: schemas.ConsentimientoRequest,
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
    db: Session = Depends(get_db),
):
    consentimiento = (
        db.query(models.Consentimiento)
        .filter(models.Consentimiento.trabajador_id == trabajador_actual.id)
        .first()
    )
    if consentimiento is None:
        consentimiento = models.Consentimiento(
            trabajador_id=trabajador_actual.id,
        )
        db.add(consentimiento)
    consentimiento.aceptado = True
    consentimiento.version = datos.version
    consentimiento.aceptado_en = models.hora_peru()
    db.commit()
    return {
        "aceptado": True,
        "version": datos.version,
        "aceptado_en": consentimiento.aceptado_en,
    }