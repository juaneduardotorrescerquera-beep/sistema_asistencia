import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:matl_asistencia/main.dart';

void main() {
  test('API setup is explicit and never silently targets localhost', () async {
    await expectLater(
      ApiClient().get('/auth/me'),
      throwsA(
        isA<ApiException>().having(
          (error) => error.message,
          'message',
          contains('API_BASE_URL'),
        ),
      ),
    );
  });

  test(
    'authenticated API requests use the configured server and bearer token',
    () async {
      final client = MockClient((request) async {
        expect(
          request.url.toString(),
          'https://api.matl.example/asistencia/ubicaciones?tipo=principal',
        );
        expect(request.headers['Authorization'], 'Bearer test-token');
        return http.Response(
          jsonEncode([
            {'id': 1},
          ]),
          200,
        );
      });
      final api = ApiClient(client: client, baseUrl: 'https://api.matl.example')
        ..token = 'test-token';

      expect(
        await api.get(
          '/asistencia/ubicaciones',
          query: const {'tipo': 'principal'},
        ),
        [
          {'id': 1},
        ],
      );
      client.close();
    },
  );

  test('server validation errors are exposed to the app', () async {
    final client = MockClient(
      (_) async =>
          http.Response(jsonEncode({'detail': 'El documento ya existe'}), 409),
    );
    final api = ApiClient(client: client, baseUrl: 'https://api.matl.example');

    await expectLater(
      api.get('/trabajadores/'),
      throwsA(
        isA<ApiException>().having(
          (error) => error.message,
          'message',
          'El documento ya existe',
        ),
      ),
    );
    client.close();
  });

  test(
    'expired API sessions include their status code for safe recovery',
    () async {
      final client = MockClient(
        (_) async => http.Response(
          jsonEncode({'detail': 'No se pudo validar las credenciales'}),
          401,
        ),
      );
      final api = ApiClient(
        client: client,
        baseUrl: 'https://api.matl.example',
      );

      await expectLater(
        api.get('/auth/me'),
        throwsA(
          isA<ApiException>().having(
            (error) => error.statusCode,
            'statusCode',
            401,
          ),
        ),
      );
      client.close();
    },
  );

  test('binary report downloads preserve the Excel response bytes', () async {
    final bytes = <int>[0x50, 0x4b, 0x03, 0x04, 0x01];
    final client = MockClient((_) async => http.Response.bytes(bytes, 200));
    final api = ApiClient(client: client, baseUrl: 'https://api.matl.example');

    expect(
      await api.download('/asistencia/reporte-horas/3/exportar-excel'),
      bytes,
    );
    client.close();
  });
}
