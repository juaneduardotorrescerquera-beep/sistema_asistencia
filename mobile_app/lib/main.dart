import 'dart:convert';
import 'dart:io';

import 'package:flutter/cupertino.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:geolocator/geolocator.dart';
import 'package:http/http.dart' as http;
import 'package:image_picker/image_picker.dart';
import 'package:share_plus/share_plus.dart';

const apiBaseUrl = String.fromEnvironment('API_BASE_URL');
const forest = Color(0xFF14284B);
const accent = Color(0xFF2F6DB5);
const ink = Color(0xFF1C2430);
const canvas = Color(0xFFF4F5F7);
const secureStorage = FlutterSecureStorage();

void main() {
  runApp(const MatlApp());
}

class ApiException implements Exception {
  const ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  @override
  String toString() => message;
}

class ApiClient {
  ApiClient({http.Client? client, String? baseUrl})
    : _client = client ?? http.Client(),
      _baseUrl = baseUrl ?? apiBaseUrl;

  final http.Client _client;
  final String _baseUrl;
  String? token;
  Map<String, dynamic>? profile;

  void close() => _client.close();

  Uri _uri(String path, [Map<String, String>? query]) {
    final base = _baseUrl.trim().replaceFirst(RegExp(r'/+$'), '');
    if (base.isEmpty) {
      throw const ApiException(
        'Falta configurar API_BASE_URL con la dirección HTTPS del servidor.',
      );
    }
    final parsed = Uri.tryParse(base);
    if (parsed == null ||
        !parsed.hasAuthority ||
        parsed.host.isEmpty ||
        !const {'http', 'https'}.contains(parsed.scheme)) {
      throw const ApiException(
        'API_BASE_URL debe ser una URL válida con esquema HTTPS.',
      );
    }
    final isExampleHost =
        parsed.host == 'example.com' ||
        parsed.host.endsWith('.example') ||
        parsed.host.endsWith('.example.com');
    if (kReleaseMode && (parsed.scheme != 'https' || isExampleHost)) {
      throw const ApiException(
        'Configura el dominio HTTPS real de MATL antes de usar producción.',
      );
    }
    return Uri.parse('$base$path').replace(queryParameters: query);
  }

  Map<String, String> get _headers => {
    if (token != null) 'Authorization': 'Bearer $token',
    'Accept': 'application/json',
  };

  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    final response = await _client
        .get(_uri(path, query), headers: _headers)
        .timeout(const Duration(seconds: 30));
    return _decode(response);
  }

  Future<dynamic> patch(String path, Map<String, dynamic> body) async {
    final response = await _client
        .patch(
          _uri(path),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 30));
    return _decode(response);
  }

  Future<dynamic> put(String path, Map<String, dynamic> body) async {
    final response = await _client
        .put(
          _uri(path),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 30));
    return _decode(response);
  }

  Future<dynamic> post(String path, Map<String, dynamic> body) async {
    final response = await _client
        .post(
          _uri(path),
          headers: {..._headers, 'Content-Type': 'application/json'},
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 30));
    return _decode(response);
  }

  Future<void> delete(String path) async {
    final response = await _client
        .delete(_uri(path), headers: _headers)
        .timeout(const Duration(seconds: 30));
    _decode(response);
  }

  Future<Map<String, dynamic>> uploadReferencePhoto(
    int workerId,
    XFile photo,
  ) async {
    final request =
        http.MultipartRequest(
            'POST',
            _uri('/trabajadores/$workerId/foto-referencia'),
          )
          ..headers.addAll(_headers)
          ..files.add(await http.MultipartFile.fromPath('archivo', photo.path));
    final response = await http.Response.fromStream(
      await request.send().timeout(const Duration(seconds: 45)),
    );
    return _decode(response) as Map<String, dynamic>;
  }

  Future<Uint8List> download(String path, {Map<String, String>? query}) async {
    final response = await _client
        .get(_uri(path, query), headers: _headers)
        .timeout(const Duration(seconds: 45));
    if (response.statusCode < 200 || response.statusCode >= 300) {
      final decoded = response.body.isEmpty ? null : jsonDecode(response.body);
      final message = decoded is Map<String, dynamic>
          ? decoded['detail']?.toString()
          : null;
      if (response.statusCode == 401) {
        throw const ApiException(
          'La sesión venció. Inicia sesión de nuevo.',
          statusCode: 401,
        );
      }
      throw ApiException(
        message ?? 'No se pudo descargar el archivo (${response.statusCode}).',
        statusCode: response.statusCode,
      );
    }
    return response.bodyBytes;
  }

  Future<Map<String, dynamic>> login(String email, String password) async {
    final response = await _client
        .post(
          _uri('/auth/login'),
          headers: {
            'Accept': 'application/json',
            'Content-Type': 'application/json',
          },
          body: jsonEncode({'correo': email, 'password': password}),
        )
        .timeout(const Duration(seconds: 30));
    final data = _decode(response) as Map<String, dynamic>;
    token = data['access_token'] as String?;
    if (token == null || token!.isEmpty) {
      throw const ApiException('El servidor no devolvió una sesión válida.');
    }
    await secureStorage.write(key: 'matl_access_token', value: token);
    return loadProfile();
  }

  Future<Map<String, dynamic>> loadProfile() async {
    final data = await get('/auth/me') as Map<String, dynamic>;
    profile = data;
    return data;
  }

  Future<void> restoreSession() async {
    token = await secureStorage.read(key: 'matl_access_token');
    if (token != null) await loadProfile();
  }

  Future<void> logout() async {
    token = null;
    profile = null;
    await secureStorage.delete(key: 'matl_access_token');
  }

  Future<Map<String, dynamic>> markAttendance(String type, XFile photo) async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      throw const ApiException(
        'Activa el servicio de ubicación del dispositivo.',
      );
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever) {
      throw const ApiException(
        'Permite el acceso a la ubicación para registrar asistencia.',
      );
    }
    final position = await Geolocator.getCurrentPosition();
    final request = http.MultipartRequest('POST', _uri('/asistencia/marcar'))
      ..headers.addAll(_headers)
      ..fields['trabajador_id'] = '${profile!['id']}'
      ..fields['tipo'] = type
      ..fields['latitud'] = '${position.latitude}'
      ..fields['longitud'] = '${position.longitude}'
      ..files.add(await http.MultipartFile.fromPath('foto', photo.path));
    final response = await http.Response.fromStream(
      await request.send().timeout(const Duration(seconds: 45)),
    );
    return _decode(response) as Map<String, dynamic>;
  }

  dynamic _decode(http.Response response) {
    final data = response.body.isEmpty ? null : jsonDecode(response.body);
    if (response.statusCode < 200 || response.statusCode >= 300) {
      final message = data is Map<String, dynamic>
          ? data['detail']?.toString()
          : null;
      if (response.statusCode == 401) {
        throw const ApiException(
          'La sesión venció. Inicia sesión de nuevo.',
          statusCode: 401,
        );
      }
      throw ApiException(
        message ?? 'Error del servidor (${response.statusCode}).',
        statusCode: response.statusCode,
      );
    }
    return data;
  }
}

class MatlApp extends StatefulWidget {
  const MatlApp({super.key});

  @override
  State<MatlApp> createState() => _MatlAppState();
}

class _MatlAppState extends State<MatlApp> {
  final _api = ApiClient();
  bool _loading = true;
  String? _startupError;

  @override
  void dispose() {
    _api.close();
    super.dispose();
  }

  @override
  void initState() {
    super.initState();
    _restore();
  }

  Future<void> _restore() async {
    try {
      await _api.restoreSession();
    } catch (error) {
      if (error is ApiException && error.statusCode == 401) {
        await _api.logout();
      }
      _api.profile = null;
      _startupError = error.toString();
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _login(String email, String password) async {
    await _api.login(email, password);
    if (mounted) setState(() => _startupError = null);
  }

  Future<void> _logout() async {
    await _api.logout();
    if (mounted) setState(() {});
  }

  @override
  Widget build(BuildContext context) {
    const scheme = ColorScheme(
      brightness: Brightness.light,
      primary: forest,
      onPrimary: Colors.white,
      secondary: Color(0xFF789663),
      onSecondary: Colors.white,
      error: Color(0xFFB3443A),
      onError: Colors.white,
      surface: Colors.white,
      onSurface: ink,
    );
    return MaterialApp(
      title: 'MATL Asistencia',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: scheme,
        scaffoldBackgroundColor: canvas,
        fontFamily: 'Inter',
        fontFamilyFallback: const ['Segoe UI', 'Arial'],
        visualDensity: VisualDensity.standard,
        appBarTheme: const AppBarTheme(
          backgroundColor: canvas,
          foregroundColor: ink,
          elevation: 0,
          centerTitle: false,
          titleTextStyle: TextStyle(
            color: ink,
            fontSize: 20,
            fontWeight: FontWeight.w600,
            letterSpacing: -0.5,
          ),
        ),
        textTheme: ThemeData.light().textTheme.copyWith(
          displaySmall: const TextStyle(
            fontWeight: FontWeight.w600,
            letterSpacing: -1.5,
            color: ink,
          ),
          titleLarge: const TextStyle(
            fontWeight: FontWeight.w600,
            letterSpacing: -0.6,
            color: ink,
          ),
          titleMedium: const TextStyle(
            fontWeight: FontWeight.w600,
            letterSpacing: -0.3,
            color: ink,
          ),
          bodyLarge: const TextStyle(
            fontWeight: FontWeight.w500,
            color: Color(0xFF737D79),
          ),
          bodyMedium: const TextStyle(
            fontWeight: FontWeight.w500,
            color: Color(0xFF5F6967),
          ),
        ),
        navigationBarTheme: const NavigationBarThemeData(
          elevation: 0,
          height: 72,
          labelBehavior: NavigationDestinationLabelBehavior.onlyShowSelected,
          indicatorColor: Color(0xFFEAF1ED),
          backgroundColor: Colors.white,
          surfaceTintColor: Colors.transparent,
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          contentPadding: const EdgeInsets.symmetric(
            horizontal: 16,
            vertical: 15,
          ),
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(15),
            borderSide: const BorderSide(color: Color(0xFFE3E8E5)),
          ),
          enabledBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(15),
            borderSide: const BorderSide(color: Color(0xFFE3E8E5)),
          ),
          focusedBorder: OutlineInputBorder(
            borderRadius: BorderRadius.circular(15),
            borderSide: const BorderSide(color: forest, width: 1.4),
          ),
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            minimumSize: const Size.fromHeight(52),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(16),
            ),
            textStyle: const TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w600,
            ),
          ),
        ),
        cardTheme: CardThemeData(
          color: Colors.white,
          elevation: 0,
          shadowColor: const Color(0x1F1C2B2A),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(22),
            side: const BorderSide(color: Color(0xFFE8ECE9)),
          ),
          margin: EdgeInsets.zero,
        ),
      ),
      home: _loading
          ? const _StartupScreen()
          : _api.profile == null
          ? _LoginScreen(onLogin: _login, error: _startupError)
          : _HomeScreen(api: _api, onLogout: _logout),
    );
  }
}

class _StartupScreen extends StatelessWidget {
  const _StartupScreen();

  @override
  Widget build(BuildContext context) =>
      const Scaffold(body: Center(child: CircularProgressIndicator()));
}

class _LoginScreen extends StatefulWidget {
  const _LoginScreen({required this.onLogin, this.error});

  final Future<void> Function(String, String) onLogin;
  final String? error;

  @override
  State<_LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<_LoginScreen> {
  final _form = GlobalKey<FormState>();
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.onLogin(_email.text.trim(), _password.text);
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final message = _error ?? widget.error;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(24, 32, 24, 28),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 430),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    width: 58,
                    height: 58,
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(10),
                    ),
                    alignment: Alignment.center,
                    child: Image.asset(
                      'assets/branding/matl-app-icon.png',
                      width: 58,
                      height: 58,
                    ),
                  ),
                  const SizedBox(height: 46),
                  Text(
                    'MATL · ASISTENCIA INTELIGENTE',
                    style: Theme.of(context).textTheme.labelMedium?.copyWith(
                      color: const Color(0xFF6C7B73),
                      letterSpacing: 1.2,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'Tu jornada,\nen orden.',
                    style: Theme.of(context).textTheme.displaySmall?.copyWith(
                      height: 1.05,
                      fontWeight: FontWeight.w600,
                      letterSpacing: -1.5,
                    ),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'Accede con tu cuenta de trabajo para continuar.',
                    style: Theme.of(context).textTheme.bodyLarge
                        ?.copyWith(color: const Color(0xFF737D79), height: 1.5),
                  ),
                  const SizedBox(height: 30),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(20),
                      child: Form(
                        key: _form,
                        child: Column(
                          children: [
                            TextFormField(
                              controller: _email,
                              keyboardType: TextInputType.emailAddress,
                              autofillHints: const [AutofillHints.username],
                              decoration: const InputDecoration(
                                labelText: 'Correo de trabajo',
                                prefixIcon: Icon(CupertinoIcons.envelope),
                              ),
                              validator: (value) =>
                                  value == null || !value.contains('@')
                                  ? 'Escribe un correo válido'
                                  : null,
                            ),
                            const SizedBox(height: 14),
                            TextFormField(
                              controller: _password,
                              obscureText: true,
                              autofillHints: const [AutofillHints.password],
                              decoration: const InputDecoration(
                                labelText: 'Contraseña',
                                prefixIcon: Icon(CupertinoIcons.lock),
                              ),
                              validator: (value) =>
                                  value == null || value.isEmpty
                                  ? 'Escribe tu contraseña'
                                  : null,
                            ),
                            if (message != null) ...[
                              const SizedBox(height: 14),
                              _Notice(message: message, isError: true),
                            ],
                            const SizedBox(height: 20),
                            FilledButton(
                              onPressed: _busy ? null : _submit,
                              child: _busy
                                  ? const SizedBox(
                                      width: 22,
                                      height: 22,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2,
                                      ),
                                    )
                                  : const Text('Ingresar a mi espacio'),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 18),
                  const _Notice(
                    message: 'La app necesita conexión segura con el servidor de MATL.',
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _HomeScreen extends StatefulWidget {
  const _HomeScreen({required this.api, required this.onLogout});

  final ApiClient api;
  final Future<void> Function() onLogout;

  @override
  State<_HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<_HomeScreen> {
  int _index = 0;

  bool get _isAdmin => widget.api.profile?['rol'] == 'admin';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _checkConsent();
    });
  }

  Future<void> _checkConsent() async {
    try {
      final data = await widget.api.get('/auth/consentimiento');
      if (data['aceptado'] == true || !mounted) return;
      await showDialog<void>(
        context: context,
        barrierDismissible: false,
        builder: (_) => _PrivacyConsentDialog(api: widget.api),
      );
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    final pages = _isAdmin
        ? [
            _OverviewPage(api: widget.api, isAdmin: true),
            _MarkPage(api: widget.api),
            _HistoryPage(api: widget.api),
            _AdminDirectoryPage(api: widget.api),
            _LocationsPage(api: widget.api),
            _ReportPage(api: widget.api, isAdmin: true),
            _AccountPage(
              api: widget.api,
              profile: widget.api.profile!,
              onLogout: widget.onLogout,
            ),
          ]
        : [
            _OverviewPage(api: widget.api, isAdmin: false),
            _MarkPage(api: widget.api),
            _HistoryPage(api: widget.api),
            _ReportPage(api: widget.api, isAdmin: false),
            _AccountPage(
              api: widget.api,
              profile: widget.api.profile!,
              onLogout: widget.onLogout,
            ),
          ];
    final destinations = _isAdmin
        ? const [
            NavigationDestination(
              icon: Icon(CupertinoIcons.square_grid_2x2),
              label: 'Resumen',
            ),
            NavigationDestination(
              icon: Icon(CupertinoIcons.location_circle),
              label: 'Marcar',
            ),
            NavigationDestination(
              icon: Icon(CupertinoIcons.list_bullet),
              label: 'Historial',
            ),
            NavigationDestination(
              icon: Icon(CupertinoIcons.person_2),
              label: 'Equipo',
            ),
            NavigationDestination(
              icon: Icon(CupertinoIcons.location),
              label: 'Sedes',
            ),
            NavigationDestination(
              icon: Icon(CupertinoIcons.doc_text),
              label: 'Informes',
            ),
            NavigationDestination(
              icon: Icon(CupertinoIcons.person_crop_circle),
              label: 'Cuenta',
            ),
          ]
        : const [
            NavigationDestination(
              icon: Icon(CupertinoIcons.house),
              label: 'Inicio',
            ),
            NavigationDestination(
              icon: Icon(CupertinoIcons.location_circle),
              label: 'Marcar',
            ),
            NavigationDestination(
              icon: Icon(CupertinoIcons.list_bullet),
              label: 'Historial',
            ),
            NavigationDestination(
              icon: Icon(CupertinoIcons.doc_text),
              label: 'Informe',
            ),
            NavigationDestination(
              icon: Icon(CupertinoIcons.person_crop_circle),
              label: 'Cuenta',
            ),
          ];

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: IndexedStack(index: _index, children: pages),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (index) => setState(() => _index = index),
        destinations: destinations,
        backgroundColor: Colors.white,
        indicatorColor: const Color(0xFFEAF1ED),
        labelBehavior: NavigationDestinationLabelBehavior.onlyShowSelected,
        elevation: 0,
        height: 72,
      ),
    );
  }
}

class _PageFrame extends StatelessWidget {
  const _PageFrame({
    required this.title,
    required this.subtitle,
    required this.child,
  });

  final String title;
  final String subtitle;
  final Widget child;

  @override
  Widget build(BuildContext context) => CustomScrollView(
    slivers: [
      SliverAppBar(
        pinned: true,
        backgroundColor: canvas.withValues(alpha: .94),
        surfaceTintColor: Colors.transparent,
        titleSpacing: 22,
        title: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: ink,
                      fontSize: 20,
                      fontWeight: FontWeight.w600,
                      letterSpacing: -.5,
                    ),
                  ),
                  Text(
                    subtitle,
                    style: const TextStyle(
                      color: Color(0xFF737D79),
                      fontSize: 11,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
      SliverPadding(
        padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
        sliver: SliverToBoxAdapter(child: child),
      ),
    ],
  );
}

class _OverviewPage extends StatelessWidget {
  const _OverviewPage({required this.api, required this.isAdmin});

  final ApiClient api;
  final bool isAdmin;

  @override
  Widget build(BuildContext context) => _PageFrame(
    title:
        'Buen día, ${(api.profile?['nombre_completo'] as String? ?? '').split(' ').first}.',
    subtitle: isAdmin ? 'MATL · Operaciones' : 'MATL · Mi espacio',
    child: FutureBuilder<dynamic>(
      future: api.get('/asistencia/resumen'),
      builder: (context, snapshot) {
        if (snapshot.hasError) {
          return _LoadError(message: snapshot.error.toString());
        }
        if (!snapshot.hasData) {
          return const Center(
            child: Padding(
              padding: EdgeInsets.all(44),
              child: CircularProgressIndicator(),
            ),
          );
        }
        final data = snapshot.data as Map<String, dynamic>;
        final cards = <Widget>[
          _MetricCard(
            label: 'Horas de hoy',
            value: '${data['horas_trabajadas'] ?? '0.00'}',
            note: 'calculadas desde entrada y salida',
            featured: true,
          ),
          _MetricCard(
            label: 'Marcaciones',
            value: '${data['marcaciones'] ?? 0}',
            note:
                '${data['entradas'] ?? 0} entradas · ${data['salidas'] ?? 0} salidas',
          ),
          if (isAdmin)
            _MetricCard(
              label: 'Equipo activo',
              value: '${data['trabajadores_activos'] ?? 0}',
              note: 'personas habilitadas',
            ),
          _MetricCard(
            label: 'Por revisar',
            value: '${data['marcaciones_por_revisar'] ?? 0}',
            note: 'registros observados',
          ),
        ];
        return LayoutBuilder(
          builder: (context, constraints) {
            final crossAxisCount = constraints.maxWidth > 560 ? 2 : 1;
            return Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  isAdmin ? 'Todo en orden.' : 'Tu asistencia, clara y al día.',
                  style: Theme.of(context).textTheme.titleMedium
                      ?.copyWith(color: const Color(0xFF687671)),
                ),
                const SizedBox(height: 20),
                GridView.count(
                  crossAxisCount: crossAxisCount,
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  crossAxisSpacing: 12,
                  mainAxisSpacing: 12,
                  childAspectRatio: crossAxisCount == 2 ? 1.55 : 2.1,
                  children: cards,
                ),
                const SizedBox(height: 16),
                _SectionCard(
                  icon: CupertinoIcons.shield_lefthalf_fill,
                  title: 'Tu información, protegida',
                  subtitle: isAdmin
                      ? 'Gestiona los accesos y revisa los datos operativos autorizados.'
                      : 'Solo se consulta tu ubicación al registrar una marcación.',
                ),
                if (isAdmin) ...[
                  const SizedBox(height: 18),
                  const Text(
                    'Alertas operativas',
                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 10),
                  _AdminAlertsPanel(api: api),
                ],
              ],
            );
          },
        );
      },
    ),
  );
}

class _MetricCard extends StatelessWidget {
  const _MetricCard({
    required this.label,
    required this.value,
    required this.note,
    this.featured = false,
  });

  final String label;
  final String value;
  final String note;
  final bool featured;

  @override
  Widget build(BuildContext context) => Container(
    decoration: BoxDecoration(
      borderRadius: BorderRadius.circular(24),
      color: featured ? forest : Colors.white,
      border: Border.all(
        color: featured ? Colors.transparent : const Color(0xFFE6EAE7),
      ),
      boxShadow: [
        BoxShadow(
          color: const Color(0x1A1F2B25),
          blurRadius: featured ? 18 : 10,
          offset: const Offset(0, 8),
        ),
      ],
    ),
    child: Padding(
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: TextStyle(
              color: featured ? Colors.white70 : const Color(0xFF737D79),
              fontSize: 13,
              fontWeight: FontWeight.w500,
            ),
          ),
          const SizedBox(height: 10),
          Text(
            value,
            style: TextStyle(
              color: featured ? Colors.white : ink,
              fontSize: 34,
              height: 1,
              fontWeight: FontWeight.w600,
              letterSpacing: -1,
            ),
          ),
          const SizedBox(height: 7),
          Text(
            note,
            style: TextStyle(
              color: featured ? Colors.white70 : const Color(0xFF737D79),
              fontSize: 12,
            ),
          ),
        ],
      ),
    ),
  );
}

String _scheduleStatusLabel(String? status, int? lateMinutes) {
  final label = switch (status) {
    'puntual' => 'A tiempo',
    'tardanza' => 'Tardanza',
    'anticipada' => 'Entrada anticipada',
    'salida_anticipada' => 'Salida anticipada',
    'fuera_horario' => 'Fuera de horario',
    'sin_horario' => 'Sin horario asignado',
    _ => 'Horario por revisar',
  };
  return status == 'tardanza' && lateMinutes != null
      ? '$label · $lateMinutes min'
      : label;
}

String _scheduleReportLabel(String? states) {
  if (states == null || states.isEmpty) return 'Sin horario asignado';
  return states
      .split(', ')
      .map((state) => _scheduleStatusLabel(state, null))
      .join(' · ');
}

class _MarkPage extends StatefulWidget {
  const _MarkPage({required this.api});

  final ApiClient api;

  @override
  State<_MarkPage> createState() => _MarkPageState();
}

class _MarkPageState extends State<_MarkPage> {
  final _picker = ImagePicker();
  late final Future<dynamic> _scheduleFuture;
  late final Future<dynamic> _locationsFuture;
  String _type = 'entrada';
  XFile? _photo;
  bool _busy = false;
  String? _message;
  bool _error = false;

  @override
  void initState() {
    super.initState();
    _scheduleFuture = widget.api.get(
      '/trabajadores/${widget.api.profile!['id']}/horarios',
    );
    _locationsFuture = widget.api.get('/asistencia/ubicaciones');
  }

  Future<void> _capture() async {
    try {
      final photo = await _picker.pickImage(
        source: ImageSource.camera,
        preferredCameraDevice: CameraDevice.front,
        imageQuality: 82,
        maxWidth: 1600,
      );
      if (photo != null && mounted) setState(() => _photo = photo);
    } catch (error) {
      if (mounted) _show(error.toString(), isError: true);
    }
  }

  Future<void> _submit() async {
    if (widget.api.profile?['tiene_foto_referencia'] != true) {
      _show(
        'Tu perfil aún no tiene foto de referencia. Solicita al administrador que la registre.',
        isError: true,
      );
      return;
    }
    if (_photo == null) {
      _show('Toma una foto para continuar.', isError: true);
      return;
    }
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final result = await widget.api.markAttendance(_type, _photo!);
      final location = result['ubicacion_valida'] == true
          ? 'Ubicación dentro de la sede'
          : 'Marcación registrada para revisión de ubicación';
      final identity = result['identidad_verificada'] == true
          ? 'Identidad verificada'
          : 'Identidad pendiente de revisión';
      final schedule = _scheduleStatusLabel(
        result['horario_estado'] as String?,
        result['minutos_tardanza'] as int?,
      );
      final scheduleNeedsReview = !const {
        'puntual',
        'anticipada',
      }.contains(result['horario_estado']);
      _show(
        '${scheduleNeedsReview ? 'Marcación registrada para revisión: ' : ''}$schedule · $location · $identity',
        isError: scheduleNeedsReview,
      );
      setState(() => _photo = null);
    } catch (error) {
      _show(error.toString(), isError: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _show(String text, {bool isError = false}) {
    setState(() {
      _message = text;
      _error = isError;
    });
  }

  @override
  Widget build(BuildContext context) => _PageFrame(
    title: 'Registrar asistencia',
    subtitle: 'La cámara y el GPS solo se usan al confirmar.',
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Card(
          color: forest,
          child: Padding(
            padding: const EdgeInsets.all(22),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(
                  CupertinoIcons.location_solid,
                  color: Color(0xFFE4EDBD),
                ),
                const SizedBox(height: 16),
                Text(
                  'Una marcación simple y segura.',
                  style: Theme.of(context).textTheme.titleLarge?.copyWith(
                    color: Colors.white,
                    fontWeight: FontWeight.w600,
                    letterSpacing: -.5,
                  ),
                ),
                const SizedBox(height: 7),
                const Text(
                  'Confirma tu rostro y ubicación para guardar la entrada o salida.',
                  style: TextStyle(color: Colors.white70, height: 1.45),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),
        if (widget.api.profile?['tiene_foto_referencia'] != true) ...[
          const _Notice(
            message: 'Tu administrador debe registrar una foto de referencia antes de habilitar la marcación facial.',
            isError: true,
          ),
          const SizedBox(height: 14),
        ],
        FutureBuilder<dynamic>(
          future: _scheduleFuture,
          builder: (context, snapshot) {
            if (snapshot.hasError) {
              return _Notice(
                message: 'No se pudo cargar tu horario: ${snapshot.error}',
                isError: true,
              );
            }
            if (!snapshot.hasData) {
              return const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: LinearProgressIndicator(),
                ),
              );
            }
            final schedules = snapshot.data as List<dynamic>;
            if (schedules.isEmpty) {
              return const _Notice(
                message: 'No tienes un horario asignado. Podrás marcar, pero el registro quedará sin horario para revisión.',
                isError: true,
              );
            }
            const days = [
              'Lunes',
              'Martes',
              'Miércoles',
              'Jueves',
              'Viernes',
              'Sábado',
              'Domingo',
            ];
            return Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Tu horario asignado',
                      style: TextStyle(fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 8),
                    ...schedules.map((item) {
                      final schedule = item as Map<String, dynamic>;
                      return Padding(
                        padding: const EdgeInsets.symmetric(vertical: 3),
                        child: Text(
                          '${days[schedule['dia_semana'] as int]} · ${schedule['hora_entrada']}–${schedule['hora_salida']} · tolerancia ${schedule['tolerancia_minutos']} min',
                        ),
                      );
                    }),
                    const SizedBox(height: 5),
                    const Text(
                      'Puedes marcar fuera de este horario; se mostrará como observado.',
                      style: TextStyle(color: Color(0xFF737D79), fontSize: 12),
                    ),
                  ],
                ),
              ),
            );
          },
        ),
        const SizedBox(height: 14),
        FutureBuilder<dynamic>(
          future: _locationsFuture,
          builder: (context, snapshot) {
            if (snapshot.hasError) {
              return _Notice(
                message:
                    'No se pudieron cargar tus sedes autorizadas: ${snapshot.error}',
                isError: true,
              );
            }
            if (!snapshot.hasData) {
              return const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: LinearProgressIndicator(),
                ),
              );
            }
            final locations = snapshot.data as List<dynamic>;
            return Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Sedes u obras autorizadas',
                      style: TextStyle(fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 8),
                    if (locations.isEmpty)
                      const Text(
                        'No tienes sedes asignadas. Podrás marcar, pero la ubicación quedará observada.',
                        style: TextStyle(color: Color(0xFFA96D21)),
                      )
                    else
                      ...locations.map((item) {
                        final location = item as Map<String, dynamic>;
                        return Padding(
                          padding: const EdgeInsets.symmetric(vertical: 3),
                          child: Text(
                            '${location['nombre']} · radio ${location['radio_metros']} m',
                          ),
                        );
                      }),
                  ],
                ),
              ),
            );
          },
        ),
        const SizedBox(height: 14),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text(
                  'Tipo de marcación',
                  style: TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
                ),
                const SizedBox(height: 10),
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(
                      value: 'entrada',
                      label: Text('Entrada'),
                      icon: Icon(CupertinoIcons.arrow_down_to_line),
                    ),
                    ButtonSegment(
                      value: 'salida',
                      label: Text('Salida'),
                      icon: Icon(CupertinoIcons.arrow_up_to_line),
                    ),
                  ],
                  selected: {_type},
                  onSelectionChanged: (value) =>
                      setState(() => _type = value.first),
                ),
                const SizedBox(height: 20),
                OutlinedButton.icon(
                  onPressed: _busy ? null : _capture,
                  icon: const Icon(CupertinoIcons.camera),
                  label: Text(_photo == null ? 'Tomar foto' : 'Cambiar foto'),
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size.fromHeight(52),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(16),
                    ),
                  ),
                ),
                if (_photo != null) ...[
                  const SizedBox(height: 12),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(16),
                    child: Image.file(
                      File(_photo!.path),
                      height: 180,
                      fit: BoxFit.cover,
                    ),
                  ),
                ],
                if (_message != null) ...[
                  const SizedBox(height: 14),
                  _Notice(message: _message!, isError: _error),
                ],
                const SizedBox(height: 20),
                FilledButton.icon(
                  onPressed: _busy ? null : _submit,
                  icon: const Icon(CupertinoIcons.checkmark_shield),
                  label: Text(
                    _busy ? 'Registrando…' : 'Obtener GPS y registrar',
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    ),
  );
}

class _HistoryPage extends StatelessWidget {
  const _HistoryPage({required this.api});

  final ApiClient api;

  @override
  Widget build(BuildContext context) => _PageFrame(
    title: 'Tu historial',
    subtitle: 'Tus entradas y salidas recientes.',
    child: FutureBuilder<dynamic>(
      future: api.get('/asistencia/historial/${api.profile!['id']}'),
      builder: (context, snapshot) {
        if (snapshot.hasError) return _LoadError(message: '${snapshot.error}');
        if (!snapshot.hasData) {
          return const Center(
            child: Padding(
              padding: EdgeInsets.all(40),
              child: CircularProgressIndicator(),
            ),
          );
        }
        final rows = snapshot.data as List<dynamic>;
        if (rows.isEmpty) {
          return const _SectionCard(
            icon: CupertinoIcons.calendar,
            title: 'Aún no hay marcaciones',
            subtitle: 'Cuando registres asistencia, aparecerá aquí.',
          );
        }
        return Column(
          children: rows
              .map((item) => _AttendanceRow(item: item as Map<String, dynamic>))
              .toList(),
        );
      },
    ),
  );
}

class _AttendanceRow extends StatelessWidget {
  const _AttendanceRow({required this.item});

  final Map<String, dynamic> item;

  @override
  Widget build(BuildContext context) {
    final date = DateTime.tryParse('${item['fecha_hora']}')?.toLocal();
    final dateLabel = date == null
        ? 'Fecha no disponible'
        : '${date.day.toString().padLeft(2, '0')}/${date.month.toString().padLeft(2, '0')}/${date.year} · ${date.hour.toString().padLeft(2, '0')}:${date.minute.toString().padLeft(2, '0')}';
    final type = item['tipo'] == 'entrada' ? 'Entrada' : 'Salida';
    final valid = item['ubicacion_valida'] == true;
    final verified = item['identidad_verificada'] == true;
    final schedule = _scheduleStatusLabel(
      item['horario_estado'] as String?,
      item['minutos_tardanza'] as int?,
    );
    final scheduleNeedsReview = !const {
      'puntual',
      'anticipada',
    }.contains(item['horario_estado']);
    final entry = item['horario_entrada_programada'];
    final exit = item['horario_salida_programada'];
    final shift = entry != null && exit != null ? ' · Turno $entry–$exit' : '';
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Card(
        child: ListTile(
          contentPadding: const EdgeInsets.symmetric(
            horizontal: 16,
            vertical: 7,
          ),
          leading: CircleAvatar(
            backgroundColor: const Color(0xFFEAF1ED),
            foregroundColor: forest,
            child: Icon(
              item['tipo'] == 'entrada'
                  ? CupertinoIcons.arrow_down_to_line
                  : CupertinoIcons.arrow_up_to_line,
              size: 18,
            ),
          ),
          title: Text(
            type,
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
          subtitle: Text(
            '$dateLabel\n$schedule$shift\n${valid ? 'Sede válida' : 'Ubicación observada'} · ${verified ? 'Identidad verificada' : 'Identidad por revisar'}',
          ),
          isThreeLine: true,
          trailing: Icon(
            valid && verified && !scheduleNeedsReview
                ? CupertinoIcons.check_mark_circled_solid
                : CupertinoIcons.exclamationmark_circle,
            color: valid && verified && !scheduleNeedsReview
                ? forest
                : const Color(0xFFA96D21),
          ),
        ),
      ),
    );
  }
}

String _assignedLocationNames(dynamic locations) {
  if (locations is! List || locations.isEmpty) return 'Sin sede asignada';
  return locations
      .whereType<Map<String, dynamic>>()
      .map((location) => '${location['nombre']}')
      .join(' · ');
}

class _AdminDirectoryPage extends StatefulWidget {
  const _AdminDirectoryPage({required this.api});

  final ApiClient api;

  @override
  State<_AdminDirectoryPage> createState() => _AdminDirectoryPageState();
}

class _AdminDirectoryPageState extends State<_AdminDirectoryPage> {
  late Future<List<dynamic>> _workers;

  @override
  void initState() {
    super.initState();
    _load();
  }

  void _load() {
    _workers = widget.api
        .get('/trabajadores/')
        .then((data) => data as List<dynamic>);
  }

  Future<void> _editWorker([Map<String, dynamic>? worker]) async {
    final saved = await showDialog<bool>(
      context: context,
      builder: (context) => _WorkerFormDialog(
        api: widget.api,
        worker: worker,
        onSave: (data, workerId) async {
          final response = workerId == null
              ? await widget.api.post('/trabajadores/', data)
              : await widget.api.patch('/trabajadores/$workerId', data);
          return (response as Map<String, dynamic>)['id'] as int;
        },
      ),
    );
    if (saved == true && mounted) {
      if (worker?['id'] == widget.api.profile?['id']) {
        await widget.api.loadProfile();
      }
      setState(_load);
    }
  }

  @override
  Widget build(BuildContext context) => _PageFrame(
    title: 'El equipo',
    subtitle: 'Altas, perfiles, roles y acceso.',
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        FilledButton.icon(
          onPressed: () => _editWorker(),
          icon: const Icon(CupertinoIcons.person_add),
          label: const Text('Registrar persona'),
        ),
        const SizedBox(height: 16),
        FutureBuilder<List<dynamic>>(
          future: _workers,
          builder: (context, snapshot) {
            if (snapshot.hasError) {
              return _LoadError(message: '${snapshot.error}');
            }
            if (!snapshot.hasData) {
              return const Center(
                child: Padding(
                  padding: EdgeInsets.all(40),
                  child: CircularProgressIndicator(),
                ),
              );
            }
            final people = snapshot.data!;
            if (people.isEmpty) {
              return const _SectionCard(
                icon: CupertinoIcons.person_2,
                title: 'No hay perfiles',
                subtitle: 'Registra a la primera persona del equipo.',
              );
            }
            return Column(
              children: people.map((item) {
                final person = item as Map<String, dynamic>;
                final name = '${person['nombre_completo']}'.trim();
                return Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Card(
                    child: ListTile(
                      contentPadding: const EdgeInsets.only(
                        left: 16,
                        top: 6,
                        bottom: 6,
                        right: 6,
                      ),
                      leading: person['tiene_foto_referencia'] == true
                          ? _AuthenticatedWorkerAvatar(
                              api: widget.api,
                              workerId: person['id'] as int,
                              fallback: name.isEmpty ? 'M' : name[0],
                            )
                          : CircleAvatar(
                              backgroundColor: const Color(0xFFEAF1ED),
                              foregroundColor: forest,
                              child: Text(
                                name.isEmpty ? 'M' : name[0].toUpperCase(),
                                style: const TextStyle(
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                            ),
                      title: Text(
                        name,
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                      subtitle: Text(
                        '${person['cargo'] ?? 'Personal'} · ${person['correo']}\n'
                        '${person['rol'] == 'admin' ? 'Administración' : 'Trabajador'}'
                        ' · ${person['activo'] == true ? 'Activo' : 'Inactivo'}'
                        ' · ${person['tiene_foto_referencia'] == true ? 'Foto lista' : 'Falta foto'}'
                        '\nSedes: ${_assignedLocationNames(person['ubicaciones'])}',
                      ),
                      isThreeLine: true,
                      trailing: IconButton(
                        tooltip: 'Editar perfil',
                        onPressed: () => _editWorker(person),
                        icon: const Icon(CupertinoIcons.pencil),
                      ),
                    ),
                  ),
                );
              }).toList(),
            );
          },
        ),
      ],
    ),
  );
}

class _WorkerFormDialog extends StatefulWidget {
  const _WorkerFormDialog({
    required this.api,
    required this.onSave,
    this.worker,
  });

  final ApiClient api;
  final Map<String, dynamic>? worker;
  final Future<int> Function(Map<String, dynamic>, int?) onSave;

  @override
  State<_WorkerFormDialog> createState() => _WorkerFormDialogState();
}

class _ScheduleDayData {
  _ScheduleDayData(this.day, {required this.enabled});

  final int day;
  bool enabled;
  final entry = TextEditingController(text: '08:00');
  final exit = TextEditingController(text: '17:00');
  final tolerance = TextEditingController(text: '5');

  void dispose() {
    entry.dispose();
    exit.dispose();
    tolerance.dispose();
  }
}

class _WorkerFormDialogState extends State<_WorkerFormDialog> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _dni = TextEditingController();
  final _email = TextEditingController();
  final _role = TextEditingController();
  final _password = TextEditingController();
  final _picker = ImagePicker();
  String _roleValue = 'trabajador';
  bool _active = true;
  bool _busy = false;
  String? _error;
  XFile? _photo;
  int? _savedWorkerId;
  late Future<List<dynamic>> _scheduleFuture;
  late Future<List<dynamic>> _locationsFuture;
  late List<_ScheduleDayData> _scheduleRows;
  bool _scheduleRowsLoaded = false;
  final Set<int> _selectedLocationIds = {};

  static const _weekdayNames = [
    'Lunes',
    'Martes',
    'Miércoles',
    'Jueves',
    'Viernes',
    'Sábado',
    'Domingo',
  ];

  @override
  void initState() {
    super.initState();
    _scheduleRows = List.generate(
      7,
      (day) => _ScheduleDayData(day, enabled: day < 5),
    );
    _scheduleRowsLoaded = widget.worker == null;
    _scheduleFuture = widget.worker == null
        ? Future.value([])
        : widget.api.get('/trabajadores/${widget.worker!['id']}/horarios').then(
            (data) {
              final schedules = data as List<dynamic>;
              _initializeScheduleRows(schedules);
              return schedules;
            },
          );
    _locationsFuture = widget.api
        .get('/asistencia/ubicaciones')
        .then((data) => data as List<dynamic>);
    final worker = widget.worker;
    if (worker == null) return;
    _name.text = '${worker['nombre_completo']}';
    _dni.text = '${worker['dni']}';
    _email.text = '${worker['correo']}';
    _role.text = '${worker['cargo'] ?? ''}';
    _roleValue = '${worker['rol']}';
    _active = worker['activo'] == true;
    _savedWorkerId = worker['id'] as int;
    final assignedLocations = worker['ubicaciones'];
    if (assignedLocations is List) {
      _selectedLocationIds.addAll(
        assignedLocations.whereType<Map<String, dynamic>>().map(
          (location) => location['id'] as int,
        ),
      );
    }
  }

  void _initializeScheduleRows(List<dynamic> schedules) {
    if (_scheduleRowsLoaded) return;
    for (final row in _scheduleRows) {
      row.enabled = false;
    }
    for (final item in schedules) {
      final schedule = item as Map<String, dynamic>;
      final day = schedule['dia_semana'] as int;
      final row = _scheduleRows[day];
      row.enabled = true;
      row.entry.text = '${schedule['hora_entrada']}';
      row.exit.text = '${schedule['hora_salida']}';
      row.tolerance.text = '${schedule['tolerancia_minutos']}';
    }
    _scheduleRowsLoaded = true;
  }

  List<Map<String, dynamic>> _schedulePayload() => _scheduleRows
      .where((row) => row.enabled)
      .map(
        (row) => {
          'dia_semana': row.day,
          'hora_entrada': row.entry.text.trim(),
          'hora_salida': row.exit.text.trim(),
          'tolerancia_minutos': int.tryParse(row.tolerance.text.trim()) ?? -1,
        },
      )
      .toList();

  String? _validateSchedule() {
    for (final row in _scheduleRows.where((item) => item.enabled)) {
      final validTime = RegExp(r'^(?:[01]\d|2[0-3]):[0-5]\d$');
      if (!validTime.hasMatch(row.entry.text.trim()) ||
          !validTime.hasMatch(row.exit.text.trim())) {
        return 'Revisa las horas de entrada y salida de ${_weekdayNames[row.day]}. Usa HH:mm.';
      }
      if (row.entry.text.trim() == row.exit.text.trim()) {
        return 'La entrada y salida no pueden ser iguales (${_weekdayNames[row.day]}).';
      }
      final tolerance = int.tryParse(row.tolerance.text.trim());
      if (tolerance == null || tolerance < 0 || tolerance > 180) {
        return 'La tolerancia debe estar entre 0 y 180 minutos (${_weekdayNames[row.day]}).';
      }
    }
    return null;
  }

  @override
  void dispose() {
    _name.dispose();
    _dni.dispose();
    _email.dispose();
    _role.dispose();
    _password.dispose();
    for (final day in _scheduleRows) {
      day.dispose();
    }
    super.dispose();
  }

  Future<void> _choosePhoto() async {
    final source = await showModalBottomSheet<ImageSource>(
      context: context,
      builder: (context) => SafeArea(
        child: Wrap(
          children: [
            ListTile(
              leading: const Icon(CupertinoIcons.camera),
              title: const Text('Tomar foto'),
              onTap: () => Navigator.pop(context, ImageSource.camera),
            ),
            ListTile(
              leading: const Icon(CupertinoIcons.photo),
              title: const Text('Elegir de fotos'),
              onTap: () => Navigator.pop(context, ImageSource.gallery),
            ),
          ],
        ),
      ),
    );
    if (source == null) return;
    try {
      final photo = await _picker.pickImage(
        source: source,
        preferredCameraDevice: CameraDevice.front,
        imageQuality: 82,
        maxWidth: 1600,
      );
      if (photo == null) return;
      if (await File(photo.path).length() > 5 * 1024 * 1024) {
        setState(() => _error = 'La foto no puede superar 5 MB.');
        return;
      }
      if (mounted) setState(() => _photo = photo);
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    }
  }

  Future<void> _submit() async {
    if (!_form.currentState!.validate()) return;
    if (widget.worker == null &&
        _savedWorkerId == null &&
        _password.text.length < 8) {
      setState(
        () => _error = 'La contraseña debe tener al menos 8 caracteres.',
      );
      return;
    }
    if (widget.worker == null && _photo == null) {
      setState(
        () => _error =
            'Agrega una foto de referencia para habilitar la marcación facial.',
      );
      return;
    }
    final scheduleError = _validateSchedule();
    if (scheduleError != null) {
      setState(() => _error = scheduleError);
      return;
    }
    if (_roleValue == 'trabajador' && _selectedLocationIds.isEmpty) {
      setState(
        () => _error = 'Asigna al menos una sede u obra para este trabajador.',
      );
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    var profileSaved = false;
    var photoSaved = _photo == null;
    var scheduleSaved = false;
    var locationsSaved = false;
    try {
      await _locationsFuture;
      final data = <String, dynamic>{
        'nombre_completo': _name.text.trim(),
        'dni': _dni.text.trim(),
        'correo': _email.text.trim(),
        'cargo': _role.text.trim().isEmpty ? null : _role.text.trim(),
        'rol': _roleValue,
        if ((widget.worker == null && _savedWorkerId == null) ||
            _password.text.isNotEmpty)
          'password': _password.text,
        if (widget.worker != null) 'activo': _active,
      };
      _savedWorkerId = await widget.onSave(data, _savedWorkerId);
      profileSaved = true;
      if (_photo != null) {
        await widget.api.uploadReferencePhoto(_savedWorkerId!, _photo!);
        photoSaved = true;
      }
      await widget.api.put('/trabajadores/$_savedWorkerId/horarios', {
        'horarios': _schedulePayload(),
      });
      scheduleSaved = true;
      await widget.api.put('/trabajadores/$_savedWorkerId/ubicaciones', {
        'ubicacion_ids': _selectedLocationIds.toList(),
      });
      locationsSaved = true;
      if (mounted) Navigator.pop(context, true);
    } catch (error) {
      if (mounted) {
        final saved = <String>[
          if (profileSaved) 'perfil',
          if (photoSaved && _photo != null) 'foto',
          if (scheduleSaved) 'horario',
          if (locationsSaved) 'sedes',
        ];
        final pending = <String>[
          if (_photo != null && !photoSaved) 'foto',
          if (!scheduleSaved) 'horario',
          if (!locationsSaved) 'sedes',
        ];
        setState(
          () => _error = profileSaved
              ? 'Se guardó ${saved.join(' y ')}; no se pudo completar ${pending.join(' y ')}. Puedes reintentar sin volver a crear la cuenta. $error'
              : error.toString(),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  String? _required(String? value, String label) =>
      value == null || value.trim().isEmpty ? 'Ingresa $label.' : null;

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.worker == null ? 'Registrar persona' : 'Editar perfil'),
    content: SizedBox(
      width: 430,
      child: SingleChildScrollView(
        child: Form(
          key: _form,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextFormField(
                controller: _name,
                textCapitalization: TextCapitalization.words,
                decoration: const InputDecoration(labelText: 'Nombre completo'),
                validator: (value) => _required(value, 'el nombre'),
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _dni,
                decoration: const InputDecoration(labelText: 'DNI / documento'),
                validator: (value) => _required(value, 'el documento'),
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _email,
                keyboardType: TextInputType.emailAddress,
                decoration: const InputDecoration(labelText: 'Correo'),
                validator: (value) => value == null || !value.contains('@')
                    ? 'Escribe un correo válido.'
                    : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _role,
                decoration: const InputDecoration(
                  labelText: 'Cargo (opcional)',
                ),
              ),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                initialValue: _roleValue,
                decoration: const InputDecoration(labelText: 'Nivel de acceso'),
                items: const [
                  DropdownMenuItem(
                    value: 'trabajador',
                    child: Text('Trabajador'),
                  ),
                  DropdownMenuItem(
                    value: 'admin',
                    child: Text('Administrador'),
                  ),
                ],
                onChanged: (value) {
                  if (value != null) setState(() => _roleValue = value);
                },
              ),
              if (widget.worker == null && _savedWorkerId == null) ...[
                const SizedBox(height: 10),
                TextFormField(
                  controller: _password,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'Contraseña inicial (mín. 8 caracteres)',
                  ),
                  validator: (value) => value == null || value.length < 8
                      ? 'Usa al menos 8 caracteres.'
                      : null,
                ),
              ],
              if (widget.worker != null) ...[
                const SizedBox(height: 10),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Acceso habilitado'),
                  value: _active,
                  onChanged: (value) => setState(() => _active = value),
                ),
                TextFormField(
                  controller: _password,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'Nueva contraseña (opcional)',
                  ),
                  validator: (value) =>
                      value != null && value.isNotEmpty && value.length < 8
                      ? 'Usa al menos 8 caracteres.'
                      : null,
                ),
              ],
              const SizedBox(height: 14),
              const Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  'Horario semanal',
                  style: TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
              const SizedBox(height: 4),
              const Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  'Fuera de este horario podrá marcar, pero quedará observado.',
                  style: TextStyle(color: Color(0xFF737D79), fontSize: 12),
                ),
              ),
              const SizedBox(height: 8),
              FutureBuilder<List<dynamic>>(
                future: _scheduleFuture,
                builder: (context, snapshot) {
                  if (snapshot.hasError) {
                    return _LoadError(
                      message:
                          'No se pudo cargar el horario: ${snapshot.error}',
                    );
                  }
                  if (!snapshot.hasData || !_scheduleRowsLoaded) {
                    return const Padding(
                      padding: EdgeInsets.all(18),
                      child: Center(child: CircularProgressIndicator()),
                    );
                  }
                  return Column(
                    children: _scheduleRows.map((row) {
                      final dayName = _weekdayNames[row.day];
                      return Card(
                        margin: const EdgeInsets.only(bottom: 7),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 10,
                            vertical: 6,
                          ),
                          child: Column(
                            children: [
                              CheckboxListTile(
                                contentPadding: EdgeInsets.zero,
                                dense: true,
                                title: Text(dayName),
                                value: row.enabled,
                                onChanged: (value) => setState(
                                  () => row.enabled = value ?? false,
                                ),
                              ),
                              if (row.enabled)
                                Row(
                                  children: [
                                    Expanded(
                                      child: TextField(
                                        controller: row.entry,
                                        keyboardType: TextInputType.datetime,
                                        decoration: const InputDecoration(
                                          labelText: 'Entrada',
                                          hintText: '08:00',
                                          isDense: true,
                                        ),
                                        onChanged: (_) => setState(() {}),
                                      ),
                                    ),
                                    const SizedBox(width: 7),
                                    Expanded(
                                      child: TextField(
                                        controller: row.exit,
                                        keyboardType: TextInputType.datetime,
                                        decoration: const InputDecoration(
                                          labelText: 'Salida',
                                          hintText: '17:00',
                                          isDense: true,
                                        ),
                                        onChanged: (_) => setState(() {}),
                                      ),
                                    ),
                                    const SizedBox(width: 7),
                                    SizedBox(
                                      width: 70,
                                      child: TextField(
                                        controller: row.tolerance,
                                        keyboardType: TextInputType.number,
                                        decoration: const InputDecoration(
                                          labelText: 'Tol. min',
                                          isDense: true,
                                        ),
                                        onChanged: (_) => setState(() {}),
                                      ),
                                    ),
                                  ],
                                ),
                            ],
                          ),
                        ),
                      );
                    }).toList(),
                  );
                },
              ),
              const SizedBox(height: 10),
              const Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  'Sedes u obras autorizadas',
                  style: TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
              const SizedBox(height: 4),
              const Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  'La ubicación se valida solo contra las sedes asignadas.',
                  style: TextStyle(color: Color(0xFF737D79), fontSize: 12),
                ),
              ),
              const SizedBox(height: 8),
              FutureBuilder<List<dynamic>>(
                future: _locationsFuture,
                builder: (context, snapshot) {
                  if (snapshot.hasError) {
                    return _LoadError(
                      message:
                          'No se pudieron cargar las sedes: ${snapshot.error}',
                    );
                  }
                  if (!snapshot.hasData) {
                    return const Padding(
                      padding: EdgeInsets.all(18),
                      child: Center(child: CircularProgressIndicator()),
                    );
                  }
                  final locations = snapshot.data!;
                  if (locations.isEmpty) {
                    return const _Notice(
                      message: 'No hay sedes registradas. Crea una sede desde el panel antes de asignarla.',
                      isError: true,
                    );
                  }
                  return Column(
                    children: locations.map((item) {
                      final location = item as Map<String, dynamic>;
                      final id = location['id'] as int;
                      return CheckboxListTile(
                        contentPadding: const EdgeInsets.symmetric(
                          horizontal: 8,
                        ),
                        value: _selectedLocationIds.contains(id),
                        title: Text('${location['nombre']}'),
                        subtitle: Text(
                          'Radio permitido: ${location['radio_metros']} m',
                        ),
                        onChanged: (selected) => setState(() {
                          if (selected == true) {
                            _selectedLocationIds.add(id);
                          } else {
                            _selectedLocationIds.remove(id);
                          }
                        }),
                      );
                    }).toList(),
                  );
                },
              ),
              const SizedBox(height: 12),
              OutlinedButton.icon(
                onPressed: _busy ? null : _choosePhoto,
                icon: const Icon(CupertinoIcons.camera),
                label: Text(
                  _photo == null
                      ? (widget.worker?['tiene_foto_referencia'] == true
                            ? 'Cambiar foto de referencia'
                            : 'Agregar foto de referencia')
                      : 'Cambiar foto seleccionada',
                ),
              ),
              if (_photo != null) ...[
                const SizedBox(height: 8),
                ClipRRect(
                  borderRadius: BorderRadius.circular(12),
                  child: Image.file(
                    File(_photo!.path),
                    height: 120,
                    width: double.infinity,
                    fit: BoxFit.cover,
                  ),
                ),
              ],
              if (_error != null) ...[
                const SizedBox(height: 12),
                _Notice(message: _error!, isError: true),
              ],
            ],
          ),
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: _busy ? null : () => Navigator.pop(context),
        child: const Text('Cancelar'),
      ),
      FilledButton(
        onPressed: _busy || !_scheduleRowsLoaded ? null : _submit,
        child: Text(_busy ? 'Guardando…' : 'Guardar'),
      ),
    ],
  );
}

class _AuthenticatedWorkerAvatar extends StatefulWidget {
  const _AuthenticatedWorkerAvatar({
    required this.api,
    required this.workerId,
    required this.fallback,
  });

  final ApiClient api;
  final int workerId;
  final String fallback;

  @override
  State<_AuthenticatedWorkerAvatar> createState() =>
      _AuthenticatedWorkerAvatarState();
}

class _AuthenticatedWorkerAvatarState
    extends State<_AuthenticatedWorkerAvatar> {
  late Future<Uint8List> _photo;

  @override
  void initState() {
    super.initState();
    _load();
  }

  void _load() {
    _photo = widget.api.download(
      '/trabajadores/${widget.workerId}/foto-referencia',
    );
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<Uint8List>(
    future: _photo,
    builder: (context, snapshot) {
      if (snapshot.hasData) {
        return CircleAvatar(
          backgroundColor: const Color(0xFFEAF1ED),
          backgroundImage: MemoryImage(snapshot.data!),
        );
      }
      return CircleAvatar(
        backgroundColor: const Color(0xFFEAF1ED),
        foregroundColor: forest,
        child: Text(
          widget.fallback.toUpperCase(),
          style: const TextStyle(fontWeight: FontWeight.w600),
        ),
      );
    },
  );
}

class _LocationsPage extends StatefulWidget {
  const _LocationsPage({required this.api});

  final ApiClient api;

  @override
  State<_LocationsPage> createState() => _LocationsPageState();
}

class _LocationsPageState extends State<_LocationsPage> {
  late Future<List<dynamic>> _locations;

  @override
  void initState() {
    super.initState();
    _load();
  }

  void _load() {
    _locations = widget.api
        .get('/asistencia/ubicaciones')
        .then((data) => data as List<dynamic>);
  }

  Future<void> _create() async {
    final data = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (context) => const _LocationFormDialog(),
    );
    if (data == null) return;
    try {
      await widget.api.post('/asistencia/ubicaciones', data);
      if (mounted) {
        setState(_load);
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Sede registrada correctamente.')),
        );
      }
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('No se pudo registrar: $error')));
      }
    }
  }

  Future<void> _remove(Map<String, dynamic> location) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Eliminar sede'),
        content: Text('¿Quieres eliminar "${location['nombre']}"?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Eliminar'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      await widget.api.delete('/asistencia/ubicaciones/${location['id']}');
      if (mounted) setState(_load);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('No se pudo eliminar: $error')));
      }
    }
  }

  @override
  Widget build(BuildContext context) => _PageFrame(
    title: 'Sedes',
    subtitle: 'Geocercas de asistencia configuradas.',
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        FilledButton.icon(
          onPressed: _create,
          icon: const Icon(CupertinoIcons.add),
          label: const Text('Registrar sede'),
        ),
        const SizedBox(height: 16),
        FutureBuilder<List<dynamic>>(
          future: _locations,
          builder: (context, snapshot) {
            if (snapshot.hasError) {
              return _LoadError(message: '${snapshot.error}');
            }
            if (!snapshot.hasData) {
              return const Center(
                child: Padding(
                  padding: EdgeInsets.all(40),
                  child: CircularProgressIndicator(),
                ),
              );
            }
            final locations = snapshot.data!;
            if (locations.isEmpty) {
              return const _SectionCard(
                icon: CupertinoIcons.location,
                title: 'No hay sedes configuradas',
                subtitle:
                    'Registra las sedes donde el equipo realiza marcaciones.',
              );
            }
            return Column(
              children: locations.map((item) {
                final location = item as Map<String, dynamic>;
                return Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: _SectionCard(
                    icon: CupertinoIcons.location_fill,
                    title: '${location['nombre']}',
                    subtitle:
                        'Radio ${location['radio_metros']} m · '
                        '${location['latitud']}, ${location['longitud']}',
                    trailing: IconButton(
                      tooltip: 'Eliminar sede',
                      onPressed: () => _remove(location),
                      icon: const Icon(
                        CupertinoIcons.trash,
                        color: Color(0xFF9D3E36),
                      ),
                    ),
                  ),
                );
              }).toList(),
            );
          },
        ),
      ],
    ),
  );
}

class _LocationFormDialog extends StatefulWidget {
  const _LocationFormDialog();

  @override
  State<_LocationFormDialog> createState() => _LocationFormDialogState();
}

class _LocationFormDialogState extends State<_LocationFormDialog> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _latitude = TextEditingController();
  final _longitude = TextEditingController();
  final _radius = TextEditingController(text: '100');
  bool _locating = false;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _latitude.dispose();
    _longitude.dispose();
    _radius.dispose();
    super.dispose();
  }

  Future<void> _useCurrentLocation() async {
    setState(() {
      _locating = true;
      _error = null;
    });
    try {
      if (!await Geolocator.isLocationServiceEnabled()) {
        throw const ApiException(
          'Activa el servicio de ubicación del dispositivo.',
        );
      }
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        throw const ApiException(
          'Se requiere permiso de ubicación para obtener el GPS.',
        );
      }
      final position = await Geolocator.getCurrentPosition();
      _latitude.text = position.latitude.toStringAsFixed(7);
      _longitude.text = position.longitude.toStringAsFixed(7);
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _locating = false);
    }
  }

  String? _validCoordinate(String? value, double min, double max) {
    final number = double.tryParse(value ?? '');
    if (number == null || !number.isFinite || number < min || number > max) {
      return 'Ingresa una coordenada entre $min y $max.';
    }
    return null;
  }

  void _save() {
    if (!_form.currentState!.validate()) return;
    Navigator.pop(context, <String, dynamic>{
      'nombre': _name.text.trim(),
      'latitud': double.parse(_latitude.text),
      'longitud': double.parse(_longitude.text),
      'radio_metros': double.parse(_radius.text),
    });
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Registrar sede'),
    content: SizedBox(
      width: 430,
      child: SingleChildScrollView(
        child: Form(
          key: _form,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextFormField(
                controller: _name,
                decoration: const InputDecoration(labelText: 'Nombre de sede'),
                validator: (value) => value == null || value.trim().isEmpty
                    ? 'Ingresa un nombre.'
                    : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _latitude,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                  signed: true,
                ),
                decoration: const InputDecoration(labelText: 'Latitud'),
                validator: (value) => _validCoordinate(value, -90, 90),
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _longitude,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                  signed: true,
                ),
                decoration: const InputDecoration(labelText: 'Longitud'),
                validator: (value) => _validCoordinate(value, -180, 180),
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: _radius,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Radio permitido (m)',
                ),
                validator: (value) {
                  final radius = double.tryParse(value ?? '');
                  return radius == null || !radius.isFinite || radius <= 0
                      ? 'El radio debe ser mayor que cero.'
                      : null;
                },
              ),
              const SizedBox(height: 10),
              OutlinedButton.icon(
                onPressed: _locating ? null : _useCurrentLocation,
                icon: _locating
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(CupertinoIcons.location),
                label: const Text('Usar mi ubicación actual'),
              ),
              if (_error != null) ...[
                const SizedBox(height: 10),
                _Notice(message: _error!, isError: true),
              ],
            ],
          ),
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancelar'),
      ),
      FilledButton(onPressed: _save, child: const Text('Guardar sede')),
    ],
  );
}

class _ReportPage extends StatefulWidget {
  const _ReportPage({required this.api, required this.isAdmin});

  final ApiClient api;
  final bool isAdmin;

  @override
  State<_ReportPage> createState() => _ReportPageState();
}

class _ReportPageState extends State<_ReportPage> {
  late Future<List<dynamic>> _workers;
  Future<dynamic>? _report;
  int? _workerId;
  DateTime? _from;
  DateTime? _to;
  bool _exporting = false;

  @override
  void initState() {
    super.initState();
    if (widget.isAdmin) {
      _workers = widget.api
          .get('/trabajadores/')
          .then((data) => data as List<dynamic>);
    } else {
      final profile = widget.api.profile!;
      _workerId = profile['id'] as int;
      _workers = Future.value([profile]);
      _loadReport();
    }
  }

  Map<String, String> get _query => {
    if (_from != null) 'desde': _dateParameter(_from!),
    if (_to != null) 'hasta': _dateParameter(_to!),
  };

  String _dateParameter(DateTime date) =>
      '${date.year.toString().padLeft(4, '0')}-'
      '${date.month.toString().padLeft(2, '0')}-'
      '${date.day.toString().padLeft(2, '0')}';

  String _dateLabel(DateTime? date) {
    if (date == null) return 'Sin límite';
    return '${date.day.toString().padLeft(2, '0')}/'
        '${date.month.toString().padLeft(2, '0')}/${date.year}';
  }

  void _loadReport() {
    final id = _workerId;
    if (id == null) {
      _report = null;
      return;
    }
    if (_from != null && _to != null && _from!.isAfter(_to!)) {
      _report = Future.error(
        const ApiException(
          'La fecha inicial debe ser anterior a la fecha final.',
        ),
      );
      return;
    }
    _report = widget.api.get('/asistencia/reporte-horas/$id', query: _query);
  }

  Future<void> _chooseDate({required bool from}) async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: (from ? _from : _to) ?? now,
      firstDate: DateTime(2000),
      lastDate: DateTime(now.year + 2),
    );
    if (picked == null) return;
    setState(() {
      if (from) {
        _from = picked;
      } else {
        _to = picked;
      }
      _loadReport();
    });
  }

  Future<void> _export() async {
    if (_workerId == null) return;
    setState(() => _exporting = true);
    try {
      final bytes = await widget.api.download(
        '/asistencia/reporte-horas/$_workerId/exportar-excel',
        query: _query,
      );
      final name = 'reporte_horas_trabajador_$_workerId.xlsx';
      final file = XFile.fromData(
        bytes,
        name: name,
        mimeType:
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      );
      await SharePlus.instance.share(
        ShareParams(files: [file], subject: 'Reporte de asistencia MATL'),
      );
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('No se pudo compartir el informe: $error')),
        );
      }
    } finally {
      if (mounted) setState(() => _exporting = false);
    }
  }

  @override
  Widget build(BuildContext context) => _PageFrame(
    title: 'Informe de horas',
    subtitle: widget.isAdmin
        ? 'Consulta al equipo por periodo y exporta Excel.'
        : 'Consulta y comparte tu asistencia.',
    child: FutureBuilder<List<dynamic>>(
      future: _workers,
      builder: (context, workerSnapshot) {
        if (workerSnapshot.hasError) {
          return _LoadError(message: '${workerSnapshot.error}');
        }
        if (!workerSnapshot.hasData) {
          return const Center(
            child: Padding(
              padding: EdgeInsets.all(40),
              child: CircularProgressIndicator(),
            ),
          );
        }
        final workers = workerSnapshot.data!;
        if (workers.isEmpty) {
          return const _SectionCard(
            icon: CupertinoIcons.doc_text,
            title: 'No hay personas para consultar',
            subtitle: 'Registra al equipo antes de generar informes.',
          );
        }
        if (_workerId == null) {
          WidgetsBinding.instance.addPostFrameCallback((_) {
            if (!mounted || _workerId != null) return;
            setState(() {
              _workerId = (workers.first as Map<String, dynamic>)['id'] as int;
              _loadReport();
            });
          });
        }
        final selectedId =
            _workerId ?? (workers.first as Map<String, dynamic>)['id'] as int;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (widget.isAdmin)
              DropdownButtonFormField<int>(
                initialValue: selectedId,
                decoration: const InputDecoration(
                  labelText: 'Trabajador',
                  prefixIcon: Icon(CupertinoIcons.person),
                ),
                items: workers.map((item) {
                  final person = item as Map<String, dynamic>;
                  return DropdownMenuItem<int>(
                    value: person['id'] as int,
                    child: Text(
                      '${person['nombre_completo']}',
                      overflow: TextOverflow.ellipsis,
                    ),
                  );
                }).toList(),
                onChanged: (value) {
                  if (value == null) return;
                  setState(() {
                    _workerId = value;
                    _loadReport();
                  });
                },
              ),
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => _chooseDate(from: true),
                    icon: const Icon(CupertinoIcons.calendar),
                    label: Text('Desde\n${_dateLabel(_from)}'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => _chooseDate(from: false),
                    icon: const Icon(CupertinoIcons.calendar),
                    label: Text('Hasta\n${_dateLabel(_to)}'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            OutlinedButton.icon(
              onPressed: _from == null && _to == null
                  ? null
                  : () {
                      setState(() {
                        _from = null;
                        _to = null;
                        _loadReport();
                      });
                    },
              icon: const Icon(CupertinoIcons.clear),
              label: const Text('Limpiar periodo'),
            ),
            const SizedBox(height: 16),
            if (_report != null)
              FutureBuilder<dynamic>(
                future: _report,
                builder: (context, reportSnapshot) {
                  if (reportSnapshot.hasError) {
                    return _LoadError(message: '${reportSnapshot.error}');
                  }
                  if (!reportSnapshot.hasData) {
                    return const Center(
                      child: Padding(
                        padding: EdgeInsets.all(30),
                        child: CircularProgressIndicator(),
                      ),
                    );
                  }
                  final report = reportSnapshot.data as Map<String, dynamic>;
                  final days = report['dias'] as List<dynamic>? ?? [];
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      _MetricCard(
                        label: 'Total del periodo',
                        value: '${report['total_horas_periodo'] ?? '0.00'} h',
                        note: '${report['nombre_completo'] ?? 'Trabajador'}',
                        featured: true,
                      ),
                      const SizedBox(height: 14),
                      FilledButton.icon(
                        onPressed: _exporting ? null : _export,
                        icon: _exporting
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : const Icon(CupertinoIcons.share),
                        label: Text(
                          _exporting ? 'Preparando Excel…' : 'Compartir Excel',
                        ),
                      ),
                      const SizedBox(height: 14),
                      if (days.isEmpty)
                        const _SectionCard(
                          icon: CupertinoIcons.calendar,
                          title: 'Sin marcaciones en el periodo',
                          subtitle:
                              'Prueba otras fechas o revisa más adelante.',
                        )
                      else
                        ...days.map((item) {
                          final day = item as Map<String, dynamic>;
                          final date = DateTime.tryParse('${day['fecha']}');
                          return Padding(
                            padding: const EdgeInsets.only(bottom: 9),
                            child: _SectionCard(
                              icon: CupertinoIcons.calendar_today,
                              title: date == null
                                  ? '${day['fecha']}'
                                  : _dateLabel(date),
                              subtitle:
                                  'Entrada: ${day['hora_entrada'] ?? '—'}'
                                  ' · Salida: ${day['hora_salida'] ?? '—'}'
                                  '\nHoras computadas: '
                                  '${day['horas_trabajadas'] ?? '—'}'
                                  '\nHorario: ${_scheduleReportLabel(day['estado_horario'] as String?)}'
                                  ' · Tardanza: ${day['minutos_tardanza'] ?? 0} min',
                            ),
                          );
                        }),
                      const SizedBox(height: 10),
                      const _Notice(
                        message: 'Las horas se calculan entre entrada y salida; no descuentan refrigerios ni reemplazan una liquidación de planilla.',
                      ),
                    ],
                  );
                },
              )
            else
              const _SectionCard(
                icon: CupertinoIcons.doc_text,
                title: 'Selecciona un periodo',
                subtitle: 'Elige un rango de fechas para generar el informe.',
              ),
          ],
        );
      },
    ),
  );
}

class _AdminAlertsPanel extends StatelessWidget {
  const _AdminAlertsPanel({required this.api});

  final ApiClient api;

  @override
  Widget build(BuildContext context) => FutureBuilder<dynamic>(
    future: api.get(
      '/asistencia/alertas-tardanza',
      query: const {'umbral': '0.5'},
    ),
    builder: (context, snapshot) {
      if (snapshot.hasError) return _LoadError(message: '${snapshot.error}');
      if (!snapshot.hasData) {
        return const Padding(
          padding: EdgeInsets.all(24),
          child: Center(child: CircularProgressIndicator()),
        );
      }
      final data = snapshot.data as Map<String, dynamic>;
      final alerts = data['alertas'] as List<dynamic>? ?? [];
      if (alerts.isEmpty) {
        return const _SectionCard(
          icon: CupertinoIcons.check_mark_circled,
          title: 'Sin alertas que mostrar',
          subtitle: 'No hay marcaciones sobre el umbral configurado.',
        );
      }
      return Column(
        children: [
          const _Notice(
            message: 'Prototipo – datos sintéticos. No uses esta probabilidad para decisiones laborales.',
          ),
          const SizedBox(height: 10),
          ...alerts.map((item) {
            final alert = item as Map<String, dynamic>;
            final date = DateTime.tryParse('${alert['fecha_hora']}')?.toLocal();
            final probability =
                (alert['probabilidad_tardanza'] as num?)?.toDouble() ?? 0;
            return Padding(
              padding: const EdgeInsets.only(bottom: 9),
              child: _SectionCard(
                icon: CupertinoIcons.exclamationmark_circle,
                title: '${alert['nombre_completo']}',
                subtitle:
                    '${date == null ? 'Fecha no disponible' : _formatDateTime(date)}'
                    ' · Riesgo estimado ${(probability * 100).toStringAsFixed(0)}%'
                    '\n${alert['ubicacion_valida'] == true ? 'Sede válida' : 'Ubicación observada'}',
              ),
            );
          }),
        ],
      );
    },
  );

  String _formatDateTime(DateTime date) =>
      '${date.day.toString().padLeft(2, '0')}/'
      '${date.month.toString().padLeft(2, '0')}/${date.year} '
      '${date.hour.toString().padLeft(2, '0')}:'
      '${date.minute.toString().padLeft(2, '0')}';
}

class _AccountPage extends StatelessWidget {
  const _AccountPage({
    required this.api,
    required this.profile,
    required this.onLogout,
  });

  final ApiClient api;
  final Map<String, dynamic> profile;
  final Future<void> Function() onLogout;

  @override
  Widget build(BuildContext context) => _PageFrame(
    title: 'Tu cuenta',
    subtitle: 'Perfil de MATL Asistencia.',
    child: Column(
      children: [
        _SectionCard(
          icon: CupertinoIcons.person_crop_circle,
          title: '${profile['nombre_completo']}',
          subtitle:
              '${profile['cargo'] ?? (profile['rol'] == 'admin' ? 'Administración' : 'Personal')}\n${profile['correo']}',
        ),
        const SizedBox(height: 14),
        const _SectionCard(
          icon: CupertinoIcons.lock_shield,
          title: 'Sesión protegida',
          subtitle: 'Las credenciales se guardan en el almacenamiento seguro del dispositivo.',
        ),
        const SizedBox(height: 18),
        OutlinedButton.icon(
          onPressed: () => showDialog<void>(
            context: context,
            builder: (_) => _ChangePasswordDialog(api: api),
          ),
          icon: const Icon(CupertinoIcons.lock_rotation),
          label: const Text('Cambiar contraseña'),
          style: OutlinedButton.styleFrom(
            minimumSize: const Size.fromHeight(50),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(16),
            ),
          ),
        ),
        const SizedBox(height: 10),
        OutlinedButton.icon(
          onPressed: onLogout,
          icon: const Icon(CupertinoIcons.square_arrow_left),
          label: const Text('Cerrar sesión'),
          style: OutlinedButton.styleFrom(
            minimumSize: const Size.fromHeight(50),
            foregroundColor: const Color(0xFF9D3E36),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(16),
            ),
          ),
        ),
      ],
    ),
  );
}

class _PrivacyConsentDialog extends StatefulWidget {
  const _PrivacyConsentDialog({required this.api});

  final ApiClient api;

  @override
  State<_PrivacyConsentDialog> createState() => _PrivacyConsentDialogState();
}

class _PrivacyConsentDialogState extends State<_PrivacyConsentDialog> {
  bool _accepted = false;
  bool _busy = false;
  String? _error;

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.api.post('/auth/consentimiento', {
        'aceptado': true,
        'version': '1.0',
      });
      if (mounted) Navigator.of(context).pop();
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Uso de ubicación y fotografía'),
    content: SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          const Text(
            'MATL utilizará tu ubicación y fotografía para registrar asistencia, validar la sede y conservar evidencia operativa.',
          ),
          const SizedBox(height: 10),
          const Text(
            'La validación facial y la predicción de tardanza son experimentales. Puedes solicitar revisión o corrección de tus datos.',
          ),
          const SizedBox(height: 12),
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            value: _accepted,
            controlAffinity: ListTileControlAffinity.leading,
            title: const Text('He leído y acepto el uso indicado'),
            onChanged: (value) => setState(() => _accepted = value == true),
          ),
          if (_error != null) ...[
            const SizedBox(height: 8),
            _Notice(message: _error!, isError: true),
          ],
        ],
      ),
    ),
    actions: [
      FilledButton(
        onPressed: !_accepted || _busy ? null : _submit,
        child: _busy
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : const Text('Aceptar y continuar'),
      ),
    ],
  );
}

class _ChangePasswordDialog extends StatefulWidget {
  const _ChangePasswordDialog({required this.api});

  final ApiClient api;

  @override
  State<_ChangePasswordDialog> createState() => _ChangePasswordDialogState();
}

class _ChangePasswordDialogState extends State<_ChangePasswordDialog> {
  final _current = TextEditingController();
  final _next = TextEditingController();
  final _confirmation = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _current.dispose();
    _next.dispose();
    _confirmation.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_next.text.length < 8) {
      setState(() => _error = 'La contraseña nueva debe tener al menos 8 caracteres.');
      return;
    }
    if (_next.text != _confirmation.text) {
      setState(() => _error = 'Las contraseñas nuevas no coinciden.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.api.post('/auth/change-password', {
        'contrasena_actual': _current.text,
        'contrasena_nueva': _next.text,
      });
      if (!mounted) return;
      Navigator.of(context).pop();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Contraseña actualizada correctamente.')),
      );
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Cambiar contraseña'),
    content: SingleChildScrollView(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: _current,
            obscureText: true,
            decoration: const InputDecoration(labelText: 'Contraseña actual'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _next,
            obscureText: true,
            decoration: const InputDecoration(labelText: 'Nueva contraseña'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _confirmation,
            obscureText: true,
            decoration: const InputDecoration(labelText: 'Repite la contraseña nueva'),
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            _Notice(message: _error!, isError: true),
          ],
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: _busy ? null : () => Navigator.of(context).pop(),
        child: const Text('Cancelar'),
      ),
      FilledButton(
        onPressed: _busy ? null : _submit,
        child: _busy
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : const Text('Guardar'),
      ),
    ],
  );
}

class _SectionCard extends StatelessWidget {
  const _SectionCard({
    required this.icon,
    required this.title,
    required this.subtitle,
    this.trailing,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) => Container(
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(22),
      border: Border.all(color: const Color(0xFFE8ECE9)),
      boxShadow: const [
        BoxShadow(
          color: Color(0x0F16211A),
          blurRadius: 12,
          offset: Offset(0, 6),
        ),
      ],
    ),
    child: Padding(
      padding: const EdgeInsets.all(18),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 42,
            height: 42,
            decoration: BoxDecoration(
              color: const Color(0xFFEAF1ED),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Icon(icon, color: forest, size: 19),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 5),
                Text(
                  subtitle,
                  style: const TextStyle(
                    color: Color(0xFF737D79),
                    fontSize: 12,
                    height: 1.45,
                  ),
                ),
              ],
            ),
          ),
          if (trailing != null) ...[const SizedBox(width: 4), trailing!],
        ],
      ),
    ),
  );
}

class _Notice extends StatelessWidget {
  const _Notice({required this.message, this.isError = false});

  final String message;
  final bool isError;

  @override
  Widget build(BuildContext context) => Container(
    width: double.infinity,
    padding: const EdgeInsets.all(13),
    decoration: BoxDecoration(
      color: isError ? const Color(0xFFFFF2F0) : const Color(0xFFEDF4EE),
      borderRadius: BorderRadius.circular(13),
    ),
    child: Text(
      message,
      style: TextStyle(
        color: isError ? const Color(0xFF9D3E36) : const Color(0xFF526A5A),
        fontSize: 12,
        height: 1.45,
      ),
    ),
  );
}

class _LoadError extends StatelessWidget {
  const _LoadError({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) =>
      _Notice(message: message, isError: true);
}
