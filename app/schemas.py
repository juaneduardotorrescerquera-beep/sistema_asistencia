from pydantic import BaseModel, EmailStr, Field, model_validator
from datetime import datetime
from typing import Literal, Optional


class TrabajadorBase(BaseModel):
    nombre_completo: str
    dni: str
    correo: EmailStr
    cargo: Optional[str] = None
    tipo_personal: Optional[Literal["tienda", "almacen", "tecnico"]] = "tienda"


class TrabajadorCrear(TrabajadorBase):
    password: str = Field(min_length=8, max_length=128)
    rol: Literal["trabajador", "admin"] = "trabajador"


class TrabajadorActualizar(BaseModel):
    nombre_completo: Optional[str] = Field(default=None, min_length=1, max_length=150)
    dni: Optional[str] = Field(default=None, min_length=1, max_length=30)
    correo: Optional[EmailStr] = None
    cargo: Optional[str] = Field(default=None, max_length=100)
    tipo_personal: Optional[Literal["tienda", "almacen", "tecnico"]] = None
    rol: Optional[Literal["trabajador", "admin"]] = None
    activo: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class HorarioTrabajadorBase(BaseModel):
    dia_semana: int = Field(ge=0, le=6)
    hora_entrada: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    hora_salida: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    tolerancia_minutos: int = Field(default=5, ge=0, le=180)

    @model_validator(mode="after")
    def validar_rango_horario(self):
        if self.hora_entrada == self.hora_salida:
            raise ValueError("La hora de entrada y salida no pueden ser iguales")
        return self


class HorarioTrabajadorRespuesta(HorarioTrabajadorBase):
    id: int

    model_config = {"from_attributes": True}


class HorariosTrabajadorActualizar(BaseModel):
    horarios: list[HorarioTrabajadorBase] = Field(max_length=7)

    @model_validator(mode="after")
    def validar_dias_unicos(self):
        dias = [horario.dia_semana for horario in self.horarios]
        if len(dias) != len(set(dias)):
            raise ValueError("Solo se puede asignar un horario por día")
        return self


class LoginRequest(BaseModel):
    correo: EmailStr
    password: str


class CambioContrasenaRequest(BaseModel):
    contrasena_actual: str
    contrasena_nueva: str = Field(min_length=8, max_length=128)


class ConsentimientoRequest(BaseModel):
    aceptado: Literal[True]
    version: str = Field(default="1.0", max_length=20)


class RevisarMarcacionRequest(BaseModel):
    decision: Literal["aprobada", "rechazada"]
    comentario: Optional[str] = Field(default=None, max_length=500)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UbicacionPermitidaCrear(BaseModel):
    nombre: str
    direccion: Optional[str] = Field(default=None, max_length=255)
    latitud: float = Field(ge=-90, le=90)
    longitud: float = Field(ge=-180, le=180)
    radio_metros: float = Field(default=100.0, gt=0)


class UbicacionPermitidaRespuesta(UbicacionPermitidaCrear):
    id: int

    model_config = {"from_attributes": True}


class UbicacionesTrabajadorActualizar(BaseModel):
    ubicacion_ids: list[int] = Field(max_length=100)

    @model_validator(mode="after")
    def validar_ubicaciones_unicas(self):
        if len(self.ubicacion_ids) != len(set(self.ubicacion_ids)):
            raise ValueError("No se puede asignar dos veces la misma sede")
        return self


class TrabajadorRespuesta(TrabajadorBase):
    id: int
    activo: bool
    rol: str
    tiene_foto_referencia: bool
    horarios: list[HorarioTrabajadorRespuesta] = Field(default_factory=list)
    ubicaciones: list[UbicacionPermitidaRespuesta] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class MarcacionCrear(BaseModel):
    trabajador_id: int
    tipo: str
    latitud: float = Field(ge=-90, le=90)
    longitud: float = Field(ge=-180, le=180)


class MarcacionRespuesta(BaseModel):
    id: int
    trabajador_id: int
    fecha_hora: datetime
    tipo: str
    latitud_marcada: float
    longitud_marcada: float
    distancia_metros: Optional[float]
    ubicacion_valida: bool
    identidad_verificada: bool
    similitud_facial: Optional[float]
    probabilidad_tardanza: Optional[float]
    horario_estado: str = "sin_horario"
    horario_entrada_programada: Optional[str] = None
    horario_salida_programada: Optional[str] = None
    minutos_tardanza: Optional[int] = None
    estado_revision: str = "pendiente"
    comentario_revision: Optional[str] = None
    revisada_por_id: Optional[int] = None
    revisada_en: Optional[datetime] = None

    model_config = {"from_attributes": True}