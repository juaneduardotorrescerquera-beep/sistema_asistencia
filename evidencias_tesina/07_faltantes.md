# 07 — Estado y estimaciones de mejoras

Las horas son **estimaciones de ingeniería**, no resultados medidos ni
compromisos. Suponen una persona desarrolladora que conoce el proyecto,
pruebas locales y criterios acordados. No incluyen revisión legal, costos de
infraestructura, licencias, certificación biométrica ni aceptación de MATL.

| Mejora solicitada | Estado observado | Estimación para completar/robustecer |
|---|---|---:|
| a) Aprobar/rechazar observadas | **Parcial**: API, comentario, revisor, fecha y auditoría existen y se probaron en la DB demo; no hay UI para descubrir/revisar desde el panel ni Flutter. | 6–10 h |
| b) Aviso y consentimiento biométrico | **Parcial**: aviso y casilla sobre ubicación/fotografía, guardados con versión/fecha; el texto menciona validación facial experimental. Falta documento de privacidad validado, detalle de finalidad/retención, derechos/retiro y evidencia específica para biometría. | 8–16 h, más revisión legal |
| c) Gráficos de asistencia, tardanzas y horas | **NO EXISTE** en el panel/app. Hay resumen numérico y alertas tabulares. | 8–14 h |
| d) Horas extras y horas pagables | **NO EXISTE**. Se suman intervalos de marcaciones; no hay jornada contractual/política de extras, descansos pagados ni cálculo de planilla. | 12–20 h tras definir reglas |
| e) Detección de vida | **Parcial/no robusta**: heurística Haar exige al menos un ojo visible. No hay anti-spoofing fiable ni prueba con ataques/dispositivos. | 24–48 h de integración y validación inicial; certificación queda fuera |
| f) HTTPS y nube | **NO EXISTE despliegue probado**. API local; `.env.example` usa SQLite y `SECRET_KEY` placeholder; app de release fuerza URL HTTPS, pero eso no entrega certificado ni infraestructura. | 16–32 h para un despliegue básico; costos y operación aparte |

## Lectura para la tesina

- Puede afirmarse que el proyecto tiene un backend local y flujos funcionales
  concretos, con limitaciones indicadas en `03_inventario.md`.
- No afirmar cumplimiento legal pleno, detección de vida robusta, multiempresa,
  conexión con planilla o rendimiento de producción.
- No sustituir las métricas sintéticas por métricas de campo: no se dispone de
  datos reales autorizados para medirlas.
