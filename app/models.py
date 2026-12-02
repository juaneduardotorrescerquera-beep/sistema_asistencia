from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    ForeignKey,
    Boolean,
    UniqueConstraint,
    Table,
)
from sqlalchemy.orm import relationship
from datetime import datetime
from zoneinfo import ZoneInfo

from app.database import Base

ZONA_HORARIA_PERU = ZoneInfo("America/Lima")

trabajador_ubicacion = Table(
    "trabajador_ubicacion",
    Base.metadata,
    Column(
        "trabajador_id",
        Integer,
        ForeignKey("trabajadores.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "ubicacion_id",
        Integer,
        ForeignKey("ubicaciones_permitidas.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


def hora_peru():
    return datetime.now(ZONA_HORARIA_PERU).replace(tzinfo=None)


class Trabajador(Base):
    __tablename__ = "trabajadores"

    id = Column(Integer, primary_key=True, index=True)
    nombre_completo = Column(String, nullable=False)
    dni = Column(String, unique=True, nullable=False)
    correo = Column(String, unique=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    cargo = Column(String, nullable=True)
    tipo_personal = Column(String(20), nullable=False, default="tienda")
    ruta_foto_referencia = Column(String, nullable=True)
    activo = Column(Boolean, default=True)
    rol = Column(String, nullable=False, default="trabajador")

    marcaciones = relationship(
        "Marcacion",
        back_populates="trabajador",
        foreign_keys="Marcacion.trabajador_id",
    )
    horarios = relationship(
        "HorarioTrabajador",
        back_populates="trabajador",
        cascade="all, delete-orphan",
        order_by="HorarioTrabajador.dia_semana",
    )
    ubicaciones = relationship(
        "UbicacionPermitida",
        secondary=trabajador_ubicacion,
        back_populates="trabajadores",
        order_by="UbicacionPermitida.nombre",
    )

    @property
    def tiene_foto_referencia(self) -> bool:
        return bool(self.ruta_foto_referencia)


class UbicacionPermitida(Base):
    __tablename__ = "ubicaciones_permitidas"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False)
    direccion = Column(String, nullable=True)
    latitud = Column(Float, nullable=False)
    longitud = Column(Float, nullable=False)
    radio_metros = Column(Float, default=100.0)
    trabajadores = relationship(
        "Trabajador",
        secondary=trabajador_ubicacion,
        back_populates="ubicaciones",
    )


class HorarioTrabajador(Base):
    __tablename__ = "horarios_trabajador"
    __table_args__ = (
        UniqueConstraint("trabajador_id", "dia_semana", name="uq_horario_trabajador_dia"),
    )

    id = Column(Integer, primary_key=True, index=True)
    trabajador_id = Column(
        Integer,
        ForeignKey("trabajadores.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dia_semana = Column(Integer, nullable=False)
    hora_entrada = Column(String(5), nullable=False)
    hora_salida = Column(String(5), nullable=False)
    tolerancia_minutos = Column(Integer, nullable=False, default=5)

    trabajador = relationship("Trabajador", back_populates="horarios")


class Marcacion(Base):
    __tablename__ = "marcaciones"

    id = Column(Integer, primary_key=True, index=True)
    trabajador_id = Column(Integer, ForeignKey("trabajadores.id"))
    fecha_hora = Column(DateTime, default=hora_peru)
    tipo = Column(String, nullable=False)

    latitud_marcada = Column(Float, nullable=False)
    longitud_marcada = Column(Float, nullable=False)
    distancia_metros = Column(Float, nullable=True)
    ubicacion_valida = Column(Boolean, default=False)

    identidad_verificada = Column(Boolean, default=False)
    similitud_facial = Column(Float, nullable=True)

    probabilidad_tardanza = Column(Float, nullable=True)
    horario_estado = Column(String, nullable=False, default="sin_horario")
    horario_entrada_programada = Column(String(5), nullable=True)
    horario_salida_programada = Column(String(5), nullable=True)
    minutos_tardanza = Column(Integer, nullable=True)
    estado_revision = Column(String(20), nullable=False, default="pendiente")
    comentario_revision = Column(String, nullable=True)
    revisada_por_id = Column(Integer, ForeignKey("trabajadores.id"), nullable=True)
    revisada_en = Column(DateTime, nullable=True)

    trabajador = relationship(
        "Trabajador",
        back_populates="marcaciones",
        foreign_keys=[trabajador_id],
    )


class Consentimiento(Base):
    __tablename__ = "consentimientos"

    id = Column(Integer, primary_key=True)
    trabajador_id = Column(Integer, ForeignKey("trabajadores.id"), nullable=False, unique=True)
    aceptado = Column(Boolean, nullable=False, default=False)
    version = Column(String(20), nullable=False, default="1.0")
    aceptado_en = Column(DateTime, nullable=True)


class RegistroAuditoria(Base):
    __tablename__ = "registro_auditoria"

    id = Column(Integer, primary_key=True)
    trabajador_id = Column(Integer, ForeignKey("trabajadores.id"), nullable=True)
    accion = Column(String, nullable=False)
    detalle = Column(String, nullable=True)
    fecha_hora = Column(DateTime, default=hora_peru)