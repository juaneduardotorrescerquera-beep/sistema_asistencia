# Capturas no disponibles

## `M04_resultado_marcacion.png`

No se generó porque no pude completar una marcación auténtica desde la app:
el trabajador ficticio usado en las capturas no tiene foto de referencia y el
entorno no dispone de emulador Android/iOS ni de una cámara y GPS móviles para
confirmar una marcación real. La pantalla M03 muestra esta limitación en la
interfaz. No se fabricó un resultado ni se insertó una marcación para aparentar
que se completó el flujo.

Además, el Flutter actual no tiene una pantalla independiente de resultado: al
registrar correctamente, muestra el resultado como un mensaje temporal
(SnackBar). Por tanto, esa vista tampoco existe como pantalla navegable que se
pueda capturar después.

## Alcance de las capturas Flutter

El proyecto original no incluye la plataforma web de Flutter. Para capturar
las pantallas disponibles en Chrome se usó una copia temporal de los mismos
fuentes, con el soporte web generado fuera del repositorio. Las capturas son de
la app Flutter renderizada, en tamaño 390 × 844; no se modificó el proyecto.

La imagen `avatar_generico_demo.svg` se seleccionó en el campo de foto del panel
para ilustrar la carga de una imagen no real. No se subió ni se guardó en la
base de demostración.
