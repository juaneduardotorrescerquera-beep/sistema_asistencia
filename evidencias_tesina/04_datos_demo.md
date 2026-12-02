# 04 — Datos de demostración

**DATOS DE PRUEBA (no reales).** Se generaron en
[`04_datos_demo.sqlite`](./04_datos_demo.sqlite) usando nombres ficticios,
documentos/correos reservados para ejemplos, y registros creados para esta
evidencia. No se usaron rostros ni información de trabajadores reales.

## Contenido verificado en la base aislada

| Dato | Resultado observado |
|---|---:|
| Trabajadores de prueba | 15 |
| Cuenta administrativa de demostración | 1 |
| Cuentas totales en la tabla de trabajadores | 16 |
| Sedes de prueba | 3 |
| Días hábiles | 20 (04/11/2026–01/12/2026) |
| Marcaciones | 600 (15 × 20 × entrada/salida) |
| Entradas clasificadas tardanza | 50 |
| Marcaciones fuera de radio | 11 |
| Marcaciones con similitud facial sintética menor a 0.6 | 4 |

Las ubicaciones tienen radios de 150, 180 y 150 metros. Sus coordenadas se
tomaron de las ubicaciones de demostración ya definidas en
`app/seed_demo.py`; las direcciones añadidas en este archivo se señalan como
ficticias y no se verificó la dirección postal.

Los valores de geocerca, similitud, identidad y riesgo del conjunto de
demostración se asignaron de forma determinista para exhibir estados. **No se
ejecutó OpenCV ni se tomaron fotos** para esas 600 filas. El seed del proyecto
tampoco es el generador de este archivo: `app/seed_demo.py` crea 14
trabajadores, mientras que esta base aislada crea 15.

## Reporte de horas

El reporte se generó mediante la función real
`exportar_reporte_excel` del router de asistencia, después se añadieron hojas
marcadas como demo con el padrón, sedes y detalle sintético. Se verificó
además el endpoint real `GET /asistencia/reporte-horas/{id}`:

```text
Trabajador de prueba 01 | 20 días | 179.0 horas
Primer día: 04/11/2026, 08:15–17:00, 8.75 h, 15 min de tardanza
Último día: 01/12/2026, 08:00–17:00, 9.0 h
```

El valor representa la diferencia entre entradas y salidas guardadas; no
descuenta refrigerios, no calcula horas extras y no es una liquidación de
planilla.

La exportación del endpoint HTTP se probó con autenticación y devolvió
**200 OK**, tipo MIME XLSX, hoja `Reporte de Horas`, trabajador
`Trabajador de prueba 01` y período `2026-11-04 a 2026-12-01`. La descarga
verificada tuvo 6,824 bytes.

Archivo exportado: [04_datos_demo.xlsx](./04_datos_demo.xlsx). Hojas:
`Reporte de Horas` (exportador del backend), `Datos de prueba`,
`Trabajadores demo`, `Sedes demo` y `Marcaciones demo`.

## Revisión probada

Se autenticó con el admin de la base aislada, se consultó la lista de
observadas y se aprobó una marcación en el endpoint real:

```text
observed_before=20; reviewed_id=239; result=aprobada; reviewer_id=1
```

El comentario, `revisada_en` y el registro en `registro_auditoria` se
persistieron solo en esta base sintética. La web no ofrece controles de
revisión, aunque el endpoint del backend sí existe.

## Acceso local de demostración

| Cuenta | Correo | Contraseña |
|---|---|---|
| Admin demo | `admin@example.com` | `SoloDemo123` |
| Trabajador demo 01 | `trabajador01@example.com` | `SoloDemo123` |

No reutilizar esas credenciales fuera de la base y servidor locales de
demostración.

No se ejecutó una marcación física con estos perfiles: no tienen foto facial
de referencia y no se simuló cámara ni GPS real. La interfaz efectivamente
renderizada muestra el aviso de foto de referencia faltante; ver
`capturas/12_formulario_marcacion_web.png`.
