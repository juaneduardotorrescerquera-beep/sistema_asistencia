# MATL Asistencia — aplicación móvil

Aplicación Flutter para Android y iOS, integrada con la API FastAPI del
proyecto. Usa tipografía y controles nativos de cada plataforma, almacenamiento
seguro para la sesión y solicita ubicación/foto al registrar asistencia.

## Configurar y ejecutar

Desde esta carpeta, configura la URL accesible de la API:

```powershell
flutter pub get
flutter run --dart-define=API_BASE_URL=https://api.example.com
```

Reemplaza el dominio por el HTTPS real de la instalación. Solo para desarrollo
en Android se puede usar `http://10.0.2.2:8000` en un emulador (el permiso HTTP
está limitado a builds debug); para un teléfono físico usa una dirección
alcanzable. No configures `localhost` para el teléfono: apunta al propio
dispositivo. Las builds release requieren HTTPS. La aplicación no contiene
una URL de servidor implícita y muestra un error si falta el define.

## Funciones actuales

- Inicio de sesión y restauración del token desde almacenamiento seguro.
- Inicio y navegación adaptados al rol del usuario.
- Trabajador: marcación de entrada/salida con foto/GPS, historial e informe
  propio por fechas; ve su horario semanal y el estado del turno en la
  marcación, historial e informe.
- Administrador: altas y edición de cuentas, cambio de rol/estado/contraseña,
  carga de foto de referencia, horario semanal por día con tolerancia y
  visualización del equipo con fotos y turnos asignados; asigna una o varias
  sedes/obras autorizadas por trabajador.
- Administración de sedes: alta por coordenadas manuales o GPS y eliminación;
  la API exige rol de administrador también en el servidor y solo esas sedes
  asignadas cuentan para validar la geocerca de cada trabajador.
- Consulta de informes de horas por persona/periodo, totales, días incompletos
  y exportación/compartir del Excel generado por el backend; el reporte incluye
  clasificación horaria y minutos de tardanza.
- Alertas operativas en el resumen de administración, con aviso de que la
  estimación predictiva no se debe usar para decisiones laborales.
- Validación de errores y conexión con tiempo límite; release solo permite
  conectarse a un dominio HTTPS.

## Validación y compilación

```powershell
flutter analyze
flutter test
flutter build apk --debug --dart-define=API_BASE_URL=https://api.example.com
```

Android compila contra API 36 y release exige una clave de distribución propia;
no reutiliza la firma debug. Antes de generar la clave, confirma que
`com.matlsecurity.asistencia` sea el identificador definitivo y que pertenezca
a la cuenta Play Console de MATL. Después crea y respalda la clave fuera del
repositorio:

```powershell
keytool -genkey -v -keystore android\app\matl-upload-key.jks -keyalg RSA -keysize 2048 -validity 10000 -alias matl-upload
```

Crea `android\key.properties` (está excluido por `.gitignore`) con los valores
de tu clave y nunca lo compartas ni lo subas:

```properties
storePassword=VALOR_PRIVADO
keyPassword=VALOR_PRIVADO
keyAlias=matl-upload
storeFile=matl-upload-key.jks
```

Con HTTPS real y la firma configurada, crea el paquete para Play:

```powershell
flutter build appbundle --release --dart-define=API_BASE_URL=https://api.tu-dominio.pe
```

La compilación iOS y su firma requieren macOS, Xcode y el equipo de Apple
Developer; en Windows no se puede verificar ni firmar una entrega para App
Store. El identificador iOS actual también debe pertenecer a ese equipo.

## Pendiente antes de producción/tiendas

La app ya ofrece marcación e historial para el trabajador, y administración
móvil de personas, fotos de referencia, sedes, informes por periodo, Excel y
alertas experimentales para el administrador. Aun así, compilar no equivale a
tener aprobación de tienda ni despliegue listo. Antes de publicar faltan
configurar el servidor público HTTPS persistente, cuentas y firma de ambas
tiendas, política de privacidad pública y veraz con retención/contacto
confirmados por MATL, declaraciones de datos y permisos, fichas y capturas de
tienda, y pruebas en dispositivos físicos y distribución beta. No declares
que ubicación o foto se recopilan solo para el uso descrito sin validar el
despliegue y sus registros. La predicción del backend usa datos sintéticos y
no debe emplearse para decisiones laborales.
