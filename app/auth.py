import os
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from dotenv import load_dotenv

from app.database import get_db
from app import models

load_dotenv()

logger = logging.getLogger(__name__)
SECRET_KEY = os.getenv("SECRET_KEY", "clave_temporal_insegura")
if SECRET_KEY in ("", "clave_temporal_insegura") or SECRET_KEY.startswith("replace-with-"):
    logger.warning("Using the development SECRET_KEY; configure a random secret before deployment.")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 60))

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security_scheme = HTTPBearer()


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verificar_password(password_plano: str, password_hash: str) -> bool:
    try:
        return pwd_context.verify(password_plano, password_hash)
    except (ValueError, TypeError):
        return False


def crear_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def obtener_trabajador_actual(
    credenciales: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> models.Trabajador:
    token = credenciales.credentials
    credenciales_excepcion = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudo validar las credenciales",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        trabajador_id = int(payload["sub"])
        if trabajador_id <= 0:
            raise credenciales_excepcion
    except (JWTError, KeyError, TypeError, ValueError):
        raise credenciales_excepcion

    trabajador = db.query(models.Trabajador).filter(
        models.Trabajador.id == int(trabajador_id)
    ).first()
    if trabajador is None or not trabajador.activo:
        raise credenciales_excepcion
    return trabajador


def obtener_administrador(
    trabajador_actual: models.Trabajador = Depends(obtener_trabajador_actual),
) -> models.Trabajador:
    if trabajador_actual.rol != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador",
        )
    return trabajador_actual