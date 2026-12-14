import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:cgo_v2_frontend/api.dart';
import 'package:cgo_v2_frontend/main.dart';

CgoApi fixtureApi(List<String> paths, {bool available = true}) => CgoApi(
  base: Uri.parse('https://fixture.invalid/api/v2/'),
  client: MockClient((request) async {
    paths.add(request.url.path);
    final payload = request.url.path.endsWith('/version')
        ? {
            'version': '1',
            'state': 'actualizado',
            'last_success_at': '2026-12-13T13:00:00Z',
          }
        : {
            'available': available,
            'observed_at': '2026-12-13T13:00:00Z',
            'state': 'actualizado',
            'summary': available
                ? {
                    'agenda_actual': 42,
                    'agenda_buckets': {
                      'HOY': 10,
                      'MANANA': 12,
                      'PASADO_MANANA_O_MAS': 20,
                    },
                    'nuevas_desde_inicio_dia': {'total': 5},
                  }
                : null,
          };
    return http.Response(
      jsonEncode(payload),
      200,
      headers: {'content-type': 'application/json'},
    );
  }),
);

void main() {
  testWidgets(
    'Human login requests first password change and clears password field',
    (tester) async {
      var change = false;
      final api = CgoApi(
        base: Uri.parse('https://fixture.invalid/api/v2/'),
        client: MockClient((request) async {
          expect(request.url.path, '/api/v2/auth/login');
          expect(jsonDecode(request.body), {
            'username': 'fixture',
            'password': 'synthetic-password',
          });
          return http.Response(
            jsonEncode({
              'access_token': 'synthetic-token',
              'must_change_password': true,
            }),
            200,
          );
        }),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: LoginPage(
            api: api,
            onLogin: (value) async {
              change = value;
            },
            onDevice: (_, _) async {
              fail('Unexpected device flow');
            },
          ),
        ),
      );
      await tester.enterText(find.byType(TextField).at(0), 'fixture');
      await tester.enterText(
        find.byType(TextField).at(1),
        'synthetic-password',
      );
      await tester.tap(find.text('Ingresar'));
      await tester.pumpAndSettle();
      expect(change, isTrue);
      expect(api.token, 'synthetic-token');
      expect(
        tester.widget<TextField>(find.byType(TextField).at(1)).controller!.text,
        isEmpty,
      );
    },
  );
  testWidgets('Viewer shows aggregates without peer reports at mobile width', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(390, 844));
    final paths = <String>[];
    await tester.pumpWidget(
      MaterialApp(
        home: Dashboard(
          api: fixtureApi(paths),
          profile: const {
            'role': 'viewer',
            'units': ['autos'],
            'agent_id': 1,
          },
          onLogout: () async {},
          onTheme: () {},
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('42'), findsOneWidget);
    expect(find.text('Reportes'), findsNothing);
    expect(find.text('Mis resultados'), findsOneWidget);
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
    await tester.binding.setSurfaceSize(null);
  });
  testWidgets(
    'TV uses only device aggregate endpoint and hides individual navigation',
    (tester) async {
      final paths = <String>[];
      await tester.pumpWidget(
        MaterialApp(
          home: Dashboard(
            api: fixtureApi(paths),
            profile: const {},
            tvToken: 'synthetic-device',
            onLogout: () async {},
            onTheme: () {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(paths, [
        '/api/v2/tv/units/autos/preferences',
        '/api/v2/tv/units/autos/operational',
        '/api/v2/tv/units/autos/operational/trend',
      ]);
      expect(find.text('Mis resultados'), findsNothing);
      expect(find.text('Reportes'), findsNothing);
      expect(find.text('42'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    },
  );
  testWidgets('Missing data remains unavailable rather than zero', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Dashboard(
          api: fixtureApi([], available: false),
          profile: const {
            'role': 'admin',
            'units': ['autos'],
          },
          onLogout: () async {},
          onTheme: () {},
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Sin datos verificados'), findsOneWidget);
    expect(find.text('0'), findsNothing);
    expect(find.text('—'), findsNWidgets(4));
    await tester.pumpWidget(const SizedBox());
  });
  test(
    'API sends credential only in header and strips raw error bodies',
    () async {
      final api = CgoApi(
        base: Uri.parse('https://fixture.invalid/api/v2/'),
        client: MockClient((request) async {
          expect(request.headers['Authorization'], 'Bearer synthetic');
          expect(request.url.toString(), isNot(contains('synthetic')));
          return http.Response('raw-secret-error', 500);
        }),
      )..token = 'synthetic';
      await expectLater(
        api.call('GET', 'auth/me'),
        throwsA(
          isA<ApiError>().having(
            (e) => e.message,
            'safe message',
            isNot(contains('raw-secret')),
          ),
        ),
      );
    },
  );
}
