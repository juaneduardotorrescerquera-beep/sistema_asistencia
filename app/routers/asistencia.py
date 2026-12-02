from fastapi.responses import StreamingResponse
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from io import BytesIO
from sqlalchemy import extract, or_
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from datetime import date, datetime, time, timedelta

from app.database import get_db
from app import models, schemas, auth
from app.geofencing import validar_geofencing
from app.facial_recognition import detectar_rostro, verificar_identidad
from app.ml_model import predecir_probabilidad_tardanza

router = APIRouter(prefix="/asistencia", tags=["Asistencia"])
MAX_FOTO_BYTES = 5 * 1024 * 1024


def _verificar_acceso_trabajador(
    trabajador_id: int,
    trabajador_actual: models.Trabajador,
) -> None:
    if trabajador_actual.rol != "admin" and trabajador_id != trabajador_actual.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo puedes consultar tu propia asistencia",
        )


def _evaluar_horario(
    horarios: list[models.HorarioTrabajador],
    fecha_hora: datetime,
    tipo: str,
) -> tuple[str, str | None, str | None, int | None]:
    if not horarios:
        return "sin_horario", None, None, None

    candidatos = []
    for dia_base in (fecha_hora.date(), fecha_hora.date() - timedelta(days=1)):
        horario = next(
            (item for item in horarios if item.dia_semana == dia_base.weekday()),
            None,
        )
        if horario is None:
            continue
        inicio = datetime.combine(
            dia_base,
            time.fromisoformat(horario.hora_entrada),
        )
        fin = datetime.combine(
            dia_base,
            time.fromisoformat(horario.hora_salida),
        )
        if fin <= inicio:
            fin += timedelta(days=1)
        candidatos.append((horario, inicio, fin))

    activos = [
        candidato
        for candidato in candidatos
        if (
            candidato[1] - timedelta(minutes=candidato[0].tolerancia_minutos)
            <= fecha_hora <= candidato[2]
            if tipo == "entrada"
            else candidato[1]
            <= fecha_hora
            <= candidato[2] + timedelta(minutes=candidato[0].tolerancia_minutos)
        )
    ]
    if activos:
        horario, inicio, fin = min(
            activos,
            key=lambda candidato: abs((fecha_hora - candidato[1]).total_seconds()),
        )
        tolerancia = timedelta(minutes=horario.tolerancia_minutos)
        if tipo == "entrada":
            if fecha_hora < inicio:
                estado = "anticipada"
                minutos_tardanza = None
            elif fecha_hora <= inicio + tolerancia:
                estado = "puntual"
                minutos_tardanza = 0
            else:
                minutos_tardanza = int(
                    (fecha_hora - inicio).total_seconds() // 60
                )
                estado = "tardanza"
        elif fecha_hora < fin:
            if fecha_hora >= fin - tolerancia:
                estado = "puntual"
                minutos_tardanza = 0
            else:
                estado = "salida_anticipada"
                minutos_tardanza = None
        elif fecha_hora <= fin + tolerancia:
            estado = "puntual"
            minutos_tardanza = 0
        else:
            estado = "fuera_horario"
            minutos_tardanza = None
        return (
            estado,
            horario.hora_entrada,
            horario.hora_salida,
            minutos_tardanza,
        )

    if candidatos:
        horario, _, _ = min(
            candidatos,
            key=lambda candidato: min(
                abs((fecha_hora - candidato[1]).total_seconds()),
                abs((fecha_hora - candidato[2]).total_seconds()),
            ),
        )
        return (
            "fuera_horario",
            horario.hora_entrada,
            horario.hora_salida,
            None,
        )

    return "fuera_horario", None, None, None


def _consultar_marcaciones(
    db: Session,
    trabajador_id: int,
    desde: date | None = None,
    hasta: date | None = None,
):
    consulta = db.query(models.Marcacion).filter(
        models.Marcacion.trabajador_id == trabajador_id
    )
    if desde is not None:
        consulta = consulta.filter(
            models.Marcacion.fecha_hora >= datetime.combine(desde, time.min)
        )
    if hasta is not None:
        consulta = consulta.filter(
            models.Marcacion.fecha_hora < datetime.combine(hasta + timedelta(days=1), time.min)
        )
    return consulta.order_by(models.Marcacion.fecha_hora.asc()).all()


def _resumir_marcaciones(marcaciones: list[models.Marcacion]):
    dias = {}
    entrada_abierta = None
    total_horas = 0.0

    for marcacion in marcaciones:
        fecha = marcacion.fecha_hora.date().isoformat()
        resumen = dias.setdefault(
            fecha,
            {
                "entrada": None,
                "salida": None,
                "horas_trabajadas": 0.0,
                "estados_horario": set(),
                "minutos_tardanza": 0,
            },
        )
        resumen["estados_horario"].add(
            getattr(marcacion, "horario_estado", "sin_horario") or "sin_horario"
        )
        resumen["minutos_tardanza"] += getattr(marcacion, "minutos_tardanza", None) or 0
        if marcacion.tipo == "entrada":
            if resumen["entrada"] is None:
                resumen["entrada"] = marcacion.fecha_hora
            if entrada_abierta is None:
                entrada_abierta = marcacion
        elif marcacion.tipo == "salida":
            resumen["salida"] = marcacion.fecha_hora
            if entrada_abierta is not None:
                horas = max(
                    0.0,
                    (marcacion.fecha_hora - entrada_abierta.fecha_hora).total_seconds() / 3600,
                )
                fecha_entrada = entrada_abierta.fecha_hora.date().isoformat()
                dias[fecha_entrada]["horas_trabajadas"] += horas
                total_horas += horas
                entrada_abierta = None

    reporte = [
        {
            "fecha": fecha,
            "hora_entrada": (
                resumen["entrada"].strftime("%H:%M:%S") if resumen["entrada"] else None
            ),
            "hora_salida": (
                resumen["salida"].strftime("%H:%M:%S") if resumen["salida"] else None
            ),
            "horas_trabajadas": (
                round(resumen["horas_trabajadas"], 2)
                if resumen["horas_trabajadas"]
                else None
            ),
            "estado_horario": ", ".join(sorted(resumen["estados_horario"])),
            "minutos_tardanza": resumen["minutos_tardanza"],
        }
        for fecha, resumen in sorted(dias.items())
    ]
    return reporte, round(total_horas, 2)


def _obtener_reporte_periodo(
    db: Session,
    trabajador_id: int,
    desde: date | None = None,
    hasta: date | None = None,
):
    fecha_consulta_desde = desde - timedelta(days=1) if desde is not None else None
    marcaciones = _consultar_marcaciones(
        db,
        trabajador_id,
        fecha_consulta_desde,
        hasta,
    )
    dias, _ = _resumir_marcaciones(marcaciones)
    dias = [
        dia for dia in dias
        if (desde is None or dia["fecha"] >= desde.isoformat())
        and (hasta is None or dia["fecha"] <= hasta.isoformat())
    ]
    total_horas = round(sum(dia["horas_trabajadas"] or 0 for dia in dias), 2)
    return dias, total_horas


@router.post("/marcar", response_model=schemas.MarcacionRespuesta)
def marcar_asistencia(
    trabajador_id: int = Form(...),
    tipo: str = Form(...),
    latitud: float = Form(..., ge=-90, le=90),
    longitud: float = Form(..., ge=-180, le=180),
    foto: UploadFile = File(...),
    db: Session = Depends(get_db),
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
):
    if trabajador_id != trabajador_actual.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No puedes registrar asistencia por otro trabajador",
        )

    trabajador = db.query(models.Trabajador).filter(models.Trabajador.id == trabajador_id).first()
    if not trabajador:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")

    if tipo not in ("entrada", "salida"):
        raise HTTPException(status_code=400, detail="El tipo debe ser 'entrada' o 'salida'")

    ultima_marcacion = (
        db.query(models.Marcacion)
        .filter(models.Marcacion.trabajador_id == trabajador_id)
        .order_by(
            models.Marcacion.fecha_hora.desc(),
            models.Marcacion.id.desc(),
        )
        .first()
    )
    if ultima_marcacion is not None and ultima_marcacion.tipo == tipo:
        siguiente_tipo = "salida" if tipo == "entrada" else "entrada"
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Ya registraste una {tipo}. Registra una {siguiente_tipo} "
                f"antes de volver a marcar {tipo}."
            ),
        )

    horarios = (
        db.query(models.HorarioTrabajador)
        .filter(models.HorarioTrabajador.trabajador_id == trabajador_id)
        .order_by(models.HorarioTrabajador.dia_semana)
        .all()
    )
    fecha_hora_actual = models.hora_peru()
    (
        horario_estado,
        horario_entrada_programada,
        horario_salida_programada,
        minutos_tardanza,
    ) = _evaluar_horario(horarios, fecha_hora_actual, tipo)

    ubicaciones = trabajador.ubicaciones
    mejor_distancia = None
    ubicacion_valida = False

    for ubicacion in ubicaciones:
        es_valido, distancia = validar_geofencing(
            latitud, longitud,
            ubicacion.latitud, ubicacion.longitud,
            ubicacion.radio_metros,
        )
        if mejor_distancia is None or distancia < mejor_distancia:
            mejor_distancia = distancia
        if es_valido:
            ubicacion_valida = True
            break

    imagen_bytes = foto.file.read(MAX_FOTO_BYTES + 1)
    if len(imagen_bytes) > MAX_FOTO_BYTES:
        raise HTTPException(status_code=413, detail="La foto no puede superar 5 MB")
    rostro_capturado, _ = detectar_rostro(imagen_bytes)
    if rostro_capturado is None:
        raise HTTPException(
            status_code=400,
            detail="La foto debe ser una imagen válida que contenga un rostro detectable",
        )
    identidad_verificada = False
    similitud = 0.0

    if trabajador.ruta_foto_referencia:
        identidad_verificada, similitud, _vida = verificar_identidad(
            imagen_bytes, trabajador.ruta_foto_referencia
        )
    else:
        raise HTTPException(
            status_code=400,
            detail="El trabajador no tiene una foto de referencia registrada",
        )

    probabilidad_tardanza = None
    if tipo == "entrada":
        tardanzas_previas = db.query(models.Marcacion).filter(
            models.Marcacion.trabajador_id == trabajador_id,
            models.Marcacion.tipo == "entrada",
            extract("year", models.Marcacion.fecha_hora) == fecha_hora_actual.year,
            extract("month", models.Marcacion.fecha_hora) == fecha_hora_actual.month,
        ).count()

        probabilidad_tardanza = predecir_probabilidad_tardanza(
            distancia_metros=mejor_distancia or 0,
            tardanzas_previas_mes=min(tardanzas_previas, 10),
            fecha_hora=fecha_hora_actual,
        )

    nueva_marcacion = models.Marcacion(
        trabajador_id=trabajador_id,
        tipo=tipo,
        latitud_marcada=latitud,
        longitud_marcada=longitud,
        distancia_metros=mejor_distancia,
        ubicacion_valida=ubicacion_valida,
        identidad_verificada=identidad_verificada,
        similitud_facial=similitud,
        probabilidad_tardanza=probabilidad_tardanza,
        horario_estado=horario_estado,
        horario_entrada_programada=horario_entrada_programada,
        horario_salida_programada=horario_salida_programada,
        minutos_tardanza=minutos_tardanza,
        estado_revision=(
            "pendiente"
            if not ubicacion_valida
            or not identidad_verificada
            or horario_estado not in ("puntual", "anticipada")
            else "aprobada"
        ),
    )
    db.add(nueva_marcacion)
    db.commit()
    db.refresh(nueva_marcacion)

    return nueva_marcacion


@router.get("/historial/{trabajador_id}", response_model=list[schemas.MarcacionRespuesta])
def historial_marcaciones(
    trabajador_id: int,
    desde: date | None = None,
    hasta: date | None = None,
    db: Session = Depends(get_db),
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
):
    _verificar_acceso_trabajador(trabajador_id, trabajador_actual)
    if desde is not None and hasta is not None and desde > hasta:
        raise HTTPException(status_code=422, detail="'desde' no puede ser posterior a 'hasta'")
    return list(reversed(_consultar_marcaciones(db, trabajador_id, desde, hasta)))


@router.patch("/marcaciones/{marcacion_id}/revisar", response_model=schemas.MarcacionRespuesta)
def revisar_marcacion(
    marcacion_id: int,
    datos: schemas.RevisarMarcacionRequest,
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    marcacion = db.query(models.Marcacion).filter(
        models.Marcacion.id == marcacion_id
    ).first()
    if marcacion is None:
        raise HTTPException(status_code=404, detail="Marcación no encontrada")

    marcacion.estado_revision = datos.decision
    marcacion.comentario_revision = datos.comentario.strip() if datos.comentario else None
    marcacion.revisada_por_id = administrador.id
    marcacion.revisada_en = models.hora_peru()
    db.add(models.RegistroAuditoria(
        trabajador_id=administrador.id,
        accion="revision_marcacion",
        detalle=(
            f"Marcación {marcacion_id}: {datos.decision}"
            + (f"; {datos.comentario.strip()}" if datos.comentario else "")
        ),
    ))
    db.commit()
    db.refresh(marcacion)
    return marcacion


@router.get("/marcaciones/observadas", response_model=list[schemas.MarcacionRespuesta])
def listar_marcaciones_observadas(
    pagina: int = Query(default=1, ge=1),
    tamano: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    consulta = db.query(models.Marcacion).filter(
        or_(
            models.Marcacion.ubicacion_valida.is_(False),
            models.Marcacion.identidad_verificada.is_(False),
            models.Marcacion.estado_revision.in_(["pendiente", "rechazada"]),
        )
    )
    return (
        consulta.order_by(models.Marcacion.fecha_hora.desc())
        .offset((pagina - 1) * tamano)
        .limit(tamano)
        .all()
    )


@router.get("/marcaciones/{marcacion_id}", response_model=schemas.MarcacionRespuesta)
def detalle_marcacion(
    marcacion_id: int,
    db: Session = Depends(get_db),
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
):
    marcacion = db.query(models.Marcacion).filter(
        models.Marcacion.id == marcacion_id
    ).first()
    if marcacion is None:
        raise HTTPException(status_code=404, detail="Marcación no encontrada")
    _verificar_acceso_trabajador(marcacion.trabajador_id, trabajador_actual)
    return marcacion


@router.post("/ubicaciones", response_model=schemas.UbicacionPermitidaRespuesta)
def crear_ubicacion_permitida(
    datos: schemas.UbicacionPermitidaCrear,
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    nueva_ubicacion = models.UbicacionPermitida(**datos.model_dump())
    db.add(nueva_ubicacion)
    db.commit()
    db.refresh(nueva_ubicacion)
    return nueva_ubicacion


@router.get("/ubicaciones", response_model=list[schemas.UbicacionPermitidaRespuesta])
def listar_ubicaciones(
    db: Session = Depends(get_db),
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
):
    if trabajador_actual.rol == "admin":
        return (
            db.query(models.UbicacionPermitida)
            .order_by(models.UbicacionPermitida.nombre)
            .all()
        )
    return trabajador_actual.ubicaciones


@router.delete("/ubicaciones/{ubicacion_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_ubicacion_permitida(
    ubicacion_id: int,
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    ubicacion = db.query(models.UbicacionPermitida).filter(
        models.UbicacionPermitida.id == ubicacion_id
    ).first()
    if ubicacion is None:
        raise HTTPException(status_code=404, detail="Ubicación permitida no encontrada")
    db.delete(ubicacion)
    db.commit()


@router.get("/reporte-horas/{trabajador_id}")
def reporte_horas_trabajador(
    trabajador_id: int,
    desde: date | None = None,
    hasta: date | None = None,
    db: Session = Depends(get_db),
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
):
    _verificar_acceso_trabajador(trabajador_id, trabajador_actual)
    if desde is not None and hasta is not None and desde > hasta:
        raise HTTPException(status_code=422, detail="'desde' no puede ser posterior a 'hasta'")

    trabajador = db.query(models.Trabajador).filter(models.Trabajador.id == trabajador_id).first()
    if not trabajador:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")

    resumen_dias, total_horas = _obtener_reporte_periodo(
        db, trabajador_id, desde, hasta
    )

    return {
        "trabajador_id": trabajador_id,
        "nombre_completo": trabajador.nombre_completo,
        "dias": resumen_dias,
        "total_horas_periodo": total_horas,
    }


@router.get("/alertas-tardanza")
def alertas_tardanza(
    umbral: float = Query(default=0.5, ge=0, le=1),
    db: Session = Depends(get_db),
    administrador: models.Trabajador = Depends(auth.obtener_administrador),
):
    """Lista entradas con probabilidad de tardanza superior al umbral."""
    consulta = db.query(models.Marcacion).filter(
        models.Marcacion.tipo == "entrada",
        models.Marcacion.probabilidad_tardanza >= umbral,
    )
    marcaciones_riesgo = consulta.order_by(models.Marcacion.fecha_hora.desc()).all()

    resultado = []
    for m in marcaciones_riesgo:
        resultado.append({
            "marcacion_id": m.id,
            "trabajador_id": m.trabajador_id,
            "nombre_completo": m.trabajador.nombre_completo,
            "fecha_hora": m.fecha_hora,
            "probabilidad_tardanza": m.probabilidad_tardanza,
            "ubicacion_valida": m.ubicacion_valida,
        })

    return {"umbral_usado": umbral, "total_alertas": len(resultado), "alertas": resultado}


@router.get("/resumen")
def resumen_asistencia(
    fecha: date = Query(default_factory=lambda: models.hora_peru().date()),
    db: Session = Depends(get_db),
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
):
    trabajador_id = None if trabajador_actual.rol == "admin" else trabajador_actual.id
    desde = datetime.combine(fecha - timedelta(days=1), time.min)
    hasta = datetime.combine(fecha + timedelta(days=1), time.min)
    consulta = db.query(models.Marcacion).filter(
        models.Marcacion.fecha_hora >= desde,
        models.Marcacion.fecha_hora < hasta,
    )
    if trabajador_id is not None:
        consulta = consulta.filter(models.Marcacion.trabajador_id == trabajador_id)
    marcaciones = consulta.order_by(models.Marcacion.fecha_hora.asc()).all()

    marcas_del_dia = [
        marcacion for marcacion in marcaciones if marcacion.fecha_hora.date() == fecha
    ]
    resumen_dias, _ = _resumir_marcaciones(marcaciones)
    horas_hoy = sum(
        dia["horas_trabajadas"] or 0
        for dia in resumen_dias
        if dia["fecha"] == fecha.isoformat()
    )
    resultado = {
        "fecha": fecha.isoformat(),
        "marcaciones": len(marcas_del_dia),
        "entradas": sum(m.tipo == "entrada" for m in marcas_del_dia),
        "salidas": sum(m.tipo == "salida" for m in marcas_del_dia),
        "ubicaciones_observadas": sum(not m.ubicacion_valida for m in marcas_del_dia),
        "identidades_no_verificadas": sum(
            not m.identidad_verificada for m in marcas_del_dia
        ),
        "marcaciones_por_revisar": sum(
            not m.ubicacion_valida
            or not m.identidad_verificada
            or getattr(m, "horario_estado", "sin_horario")
            not in ("puntual", "anticipada")
            for m in marcas_del_dia
        ),
        "horas_trabajadas": round(horas_hoy, 2),
    }
    if trabajador_actual.rol == "admin":
        resultado["trabajadores_activos"] = db.query(models.Trabajador).filter(
            models.Trabajador.activo.is_(True)
        ).count()
    return resultado

@router.get("/reporte-horas/{trabajador_id}/exportar-excel")
def exportar_reporte_excel(
    trabajador_id: int,
    desde: date | None = None,
    hasta: date | None = None,
    db: Session = Depends(get_db),
    trabajador_actual: models.Trabajador = Depends(auth.obtener_trabajador_actual),
):
    _verificar_acceso_trabajador(trabajador_id, trabajador_actual)
    if desde is not None and hasta is not None and desde > hasta:
        raise HTTPException(status_code=422, detail="'desde' no puede ser posterior a 'hasta'")

    trabajador = db.query(models.Trabajador).filter(models.Trabajador.id == trabajador_id).first()
    if not trabajador:
        raise HTTPException(status_code=404, detail="Trabajador no encontrado")

    resumen_dias, total_horas = _obtener_reporte_periodo(
        db, trabajador_id, desde, hasta
    )

    wb = openpyxl.Workbook()
    hoja = wb.active
    hoja.title = "Reporte de Horas"

    verde = "173C35"
    verde_claro = "EAF0E9"
    linea = "DDE3DA"
    hoja.merge_cells("A1:G1")
    titulo = hoja["A1"]
    titulo.value = "MATL SECURITY AND NETWORK E.I.R.L. | REPORTE DE ASISTENCIA"
    titulo.font = Font(bold=True, size=15, color="FFFFFF")
    titulo.fill = PatternFill(start_color=verde, end_color=verde, fill_type="solid")
    titulo.alignment = Alignment(horizontal="left", vertical="center")
    hoja.row_dimensions[1].height = 30

    hoja["A2"] = "Trabajador"
    hoja["B2"] = trabajador.nombre_completo
    hoja["D2"] = "Documento"
    hoja["E2"] = trabajador.dni
    hoja["A3"] = "Periodo"
    hoja["B3"] = (
        f"{desde.isoformat() if desde else 'Inicio'} a {hasta.isoformat() if hasta else 'Hoy'}"
    )
    hoja["D3"] = "Generado"
    hoja["E3"] = models.hora_peru()
    hoja["E3"].number_format = "dd/mm/yyyy hh:mm"
    for fila in (2, 3):
        for celda in hoja[fila]:
            celda.alignment = Alignment(vertical="center")
        for columna in ("A", "D"):
            celda = hoja[f"{columna}{fila}"]
            celda.font = Font(bold=True, color=verde)

    encabezados = [
        "Fecha",
        "Entrada",
        "Salida",
        "Horas trabajadas",
        "Estado del registro",
        "Estado del horario",
        "Minutos de tardanza",
    ]
    fila_encabezado = 5
    for col, texto in enumerate(encabezados, start=1):
        celda = hoja.cell(row=fila_encabezado, column=col, value=texto)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill(start_color=verde, end_color=verde, fill_type="solid")
        celda.alignment = Alignment(horizontal="center", vertical="center")
        celda.border = openpyxl.styles.Border(bottom=openpyxl.styles.Side(style="medium", color=verde))
    hoja.row_dimensions[fila_encabezado].height = 24

    fila_actual = fila_encabezado + 1
    dias_completos = 0
    dias_incompletos = 0
    for indice, dia in enumerate(resumen_dias):
        tiene_entrada = dia["hora_entrada"] is not None
        tiene_salida = dia["hora_salida"] is not None
        if tiene_entrada and tiene_salida:
            estado = "Completo"
            dias_completos += 1
        elif tiene_entrada:
            estado = "Falta salida"
            dias_incompletos += 1
        elif tiene_salida:
            estado = "Falta entrada"
            dias_incompletos += 1
        else:
            estado = "Sin marcaciones"
            dias_incompletos += 1
        hoja.cell(
            row=fila_actual,
            column=1,
            value=date.fromisoformat(dia["fecha"]),
        ).number_format = "dd/mm/yyyy"
        for columna, clave in ((2, "hora_entrada"), (3, "hora_salida")):
            valor = dia[clave]
            celda = hoja.cell(
                row=fila_actual,
                column=columna,
                value=time.fromisoformat(valor) if valor else None,
            )
            celda.number_format = "hh:mm:ss"
        celda_horas = hoja.cell(
            row=fila_actual,
            column=4,
            value=dia["horas_trabajadas"],
        )
        celda_horas.number_format = "0.00"
        hoja.cell(row=fila_actual, column=5, value=estado)
        hoja.cell(row=fila_actual, column=6, value=dia["estado_horario"])
        hoja.cell(row=fila_actual, column=7, value=dia["minutos_tardanza"])
        if indice % 2 == 1:
            for celda in hoja[fila_actual]:
                celda.fill = PatternFill(
                    start_color=verde_claro,
                    end_color=verde_claro,
                    fill_type="solid",
                )
        for celda in hoja[fila_actual]:
            celda.border = openpyxl.styles.Border(
                bottom=openpyxl.styles.Side(style="hair", color=linea)
            )
        fila_actual += 1

    ultima_fila_datos = fila_actual - 1
    fila_total = fila_actual
    hoja.merge_cells(start_row=fila_total, start_column=1, end_row=fila_total, end_column=3)
    hoja.cell(row=fila_total, column=1, value="TOTAL DE HORAS REGISTRADAS")
    hoja.cell(row=fila_total, column=4, value=total_horas).number_format = "0.00"
    for celda in hoja[fila_total]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill(start_color=verde, end_color=verde, fill_type="solid")
    fila_resumen = fila_total + 2
    hoja.cell(row=fila_resumen, column=1, value="Días completos")
    hoja.cell(row=fila_resumen, column=2, value=dias_completos)
    hoja.cell(row=fila_resumen + 1, column=1, value="Registros incompletos")
    hoja.cell(row=fila_resumen + 1, column=2, value=dias_incompletos)
    for fila in (fila_resumen, fila_resumen + 1):
        hoja.cell(row=fila, column=1).font = Font(bold=True, color=verde)
    fila_nota = fila_resumen + 3
    hoja.merge_cells(
        start_row=fila_nota,
        start_column=1,
        end_row=fila_nota,
        end_column=7,
    )
    nota = hoja.cell(
        row=fila_nota,
        column=1,
        value=(
            "Las horas se calculan como tiempo transcurrido entre entrada y salida. "
            "No descuentan refrigerios, descansos ni constituyen por sí solas una liquidación de planilla. "
            "Revisa los registros incompletos antes de usar este reporte."
        ),
    )
    nota.alignment = Alignment(wrap_text=True, vertical="top")
    nota.font = Font(italic=True, color="68766D", size=10)
    hoja.row_dimensions[fila_nota].height = 34

    hoja.freeze_panes = "A6"
    hoja.auto_filter.ref = f"A{fila_encabezado}:G{max(ultima_fila_datos, fila_encabezado)}"
    hoja.sheet_view.showGridLines = False
    hoja.print_title_rows = f"1:{fila_encabezado}"
    hoja.page_setup.orientation = "landscape"
    hoja.page_setup.fitToWidth = 1
    hoja.sheet_properties.pageSetUpPr.fitToPage = True
    hoja.column_dimensions["A"].width = 17
    hoja.column_dimensions["B"].width = 18
    hoja.column_dimensions["C"].width = 18
    hoja.column_dimensions["D"].width = 21
    hoja.column_dimensions["E"].width = 23
    hoja.column_dimensions["F"].width = 30
    hoja.column_dimensions["G"].width = 23
    hoja.sheet_properties.tabColor = verde

    archivo_temporal = BytesIO()
    wb.save(archivo_temporal)
    archivo_temporal.seek(0)
    nombre_archivo = f"reporte_horas_trabajador_{trabajador_id}.xlsx"
    return StreamingResponse(
        archivo_temporal,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nombre_archivo}"'},
    )