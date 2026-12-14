import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:cgo_v2_frontend/api.dart';
import 'package:cgo_v2_frontend/effectiveness_page.dart';
import 'package:cgo_v2_frontend/notification_rules_form.dart';
import 'package:cgo_v2_frontend/users_page.dart';
import 'package:cgo_v2_frontend/web_actions.dart';

void main() {
  test('CSV export preserves accents, commas and numeric differences without executable cells', () {
    final csv = csvText(
      ['Agente', 'Diferencia'],
      [
        ['José, "fixture"', -123],
        ['=1+1', 0],
      ],
    );
    expect(csv, contains('"José, ""fixture""","-123"'));
    expect(csv, contains('"\'=1+1","0"'));
    expect(csv.startsWith('\uFEFF'), isTrue);
  });
  testWidgets(
    'Viewer scorecards poll versions without peer reads, writes or unchanged table fetches',
    (tester) async {
      var reports = 0, versions = 0;
      final api = CgoApi(
        base: Uri.parse('https://fixture.invalid/api/v2/'),
        client: MockClient((request) async {
          expect(request.method, 'GET');
          Map<String, dynamic> data;
          if (request.url.path.endsWith('/preferences')) {
            data = {
              'polling': {'effectiveness': 300},
            };
          } else if (request.url.path.endsWith('/results/version')) {
            expect(request.url.path, contains('/agents/1/'));
            data = {'version': 'same'};
          } else if (request.url.path.endsWith('/commission')) {
            expect(request.url.path, contains('/agents/1/'));
            data = {'calculation': {}, 'calculation_fresh': false};
          } else if (request.url.path.endsWith('/version')) {
            versions++;
            expect(request.url.queryParameters['agent_id'], '1');
            data = {'version': 'same'};
          } else {
            expect(request.url.path.endsWith('/scorecards'), isTrue);
            reports++;
            data = {
              'monthly': {
                'columns': ['enero'],
                'rows': [
                  ['cita efectiva', 1],
                ],
              },
              'daily': {
                'columns': ['01-jue'],
                'rows': [
                  ['cita efectiva', 1],
                ],
              },
              'services': ['Preventivo'],
              'detail': [],
              'cumulative': [],
              'coverage': {},
              'target_pending': true,
              'filtered_target_pending': false,
            };
          }
          return http.Response(jsonEncode(data), 200);
        }),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: EffectivenessPage(
              api: api,
              unit: 'autos',
              management: false,
              ownAgent: 1,
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(reports, 1);
      expect(find.text('Reconocer'), findsNothing);
      expect(find.text('General'), findsNothing);
      await tester.pump(const Duration(seconds: 300));
      await tester.pumpAndSettle();
      expect(versions, 2);
      expect(reports, 1);
      await tester.pumpWidget(const SizedBox());
    },
  );

  testWidgets(
    'Notification reads and draft changes cannot enable delivery before explicit save',
    (tester) async {
      final writes = <Map>[];
      final api = CgoApi(
        base: Uri.parse('https://fixture.invalid/api/v2/'),
        client: MockClient((request) async {
          if (request.method == 'PUT') {
            writes.add(jsonDecode(request.body) as Map);
            return http.Response('', 204);
          }
          return http.Response(
            jsonEncode({
              'recipients': [
                {
                  'id': 2,
                  'username': 'Synthetic',
                  'role': 'viewer',
                  'opted_in_devices': 0,
                },
              ],
              'rules': [],
            }),
            200,
          );
        }),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: NotificationRulesForm(
                api: api,
                unit: 'autos',
                superadmin: false,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(writes, isEmpty);
      await tester.tap(find.byType(DropdownButton<int>));
      await tester.pumpAndSettle();
      await tester.tap(
        find.text('Synthetic · 0 dispositivos autorizados').last,
      );
      await tester.pumpAndSettle();
      expect(
        tester.widget<SwitchListTile>(find.byType(SwitchListTile)).value,
        isFalse,
      );
      await tester.tap(find.byType(SwitchListTile));
      await tester.pumpAndSettle();
      expect(writes, isEmpty);
      await tester.ensureVisible(find.text('Guardar regla explícitamente'));
      await tester.tap(find.text('Guardar regla explícitamente'));
      await tester.pumpAndSettle();
      expect(writes.single['enabled'], isTrue);
      expect(writes.single['weekday_times'], ['12:00', '19:05']);
      expect(writes.single['event'], 'operational_summary');
    },
  );

  testWidgets(
    'User creation requires explicit action and clears temporary password after success',
    (tester) async {
      final writes = <Map>[];
      final api = CgoApi(
        base: Uri.parse('https://fixture.invalid/api/v2/'),
        client: MockClient((request) async {
          if (request.method == 'POST') {
            writes.add(jsonDecode(request.body) as Map);
            return http.Response('{"id":2}', 201);
          }
          return http.Response(
            jsonEncode(
              request.url.path.endsWith('/agents')
                  ? {
                      'agents': [
                        {'id': 1, 'display_name': 'Synthetic Agent'},
                      ],
                    }
                  : {'users': []},
            ),
            200,
          );
        }),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: UsersPage(
              api: api,
              units: const ['autos'],
              superadmin: false,
              currentUser: 99,
              onSessionRevoked: () async {},
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(writes, isEmpty);
      await tester.enterText(find.byType(TextField).first, 'synthetic.viewer');
      await tester.tap(find.text('Sin agente vinculado'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Synthetic Agent').last);
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byType(TextField).last,
        'Synthetic-temporary-2026',
      );
      await tester.ensureVisible(
        find.widgetWithText(FilledButton, 'Crear usuario'),
      );
      await tester.tap(find.widgetWithText(FilledButton, 'Crear usuario'));
      await tester.pumpAndSettle();
      expect(writes.single['agent_id'], 1);
      expect(writes.single['role'], 'viewer');
      expect(writes.single['units'], ['autos']);
      expect(
        tester.widget<TextField>(find.byType(TextField).last).controller!.text,
        isEmpty,
      );
    },
  );
}
