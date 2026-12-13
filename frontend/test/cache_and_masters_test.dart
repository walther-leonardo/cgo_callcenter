import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:cgo_v2_frontend/api.dart';
import 'package:cgo_v2_frontend/cloudtalk_page.dart';
import 'package:cgo_v2_frontend/masters_page.dart';

void main() {
  testWidgets(
    'Viewer CloudTalk keeps peer rows hidden and checks versions before refetch',
    (tester) async {
      var reads = 0;
      final api = CgoApi(
        base: Uri.parse('https://fixture.invalid/api/v2/'),
        client: MockClient((request) async {
          Map<String, dynamic> data;
          if (request.url.path.endsWith('/preferences')) {
            data = {
              'polling': {'cloudtalk': 60},
            };
          } else if (request.url.path.endsWith('/version')) {
            data = {
              'version': '1',
              'state': 'actualizado',
              'observed_at': '2026-12-13T15:00:00Z',
              'freshness': 'actualizado',
            };
          } else {
            reads++;
            expect(request.url.path.endsWith('/agents'), isFalse);
            data = {
              'summary': {
                'entrantes_atendidas': 1,
                'salientes_realizadas': 2,
                'salientes_conectadas': 1,
                'salientes_no_conectadas': 1,
                'duracion_segundos': 90,
              },
              'columns': ['agente'],
              'rows': [
                ['Private peer'],
              ],
              'attribution_complete': true,
            };
          }
          return http.Response(jsonEncode(data), 200);
        }),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: CloudTalkPage(api: api, unit: 'autos', management: false),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(reads, 1);
      expect(find.text('Private peer'), findsNothing);
      await tester.pump(const Duration(seconds: 60));
      await tester.pumpAndSettle();
      expect(reads, 1);
      await tester.pumpWidget(const SizedBox());
    },
  );

  testWidgets(
    'Master lookup creates no records until explicit agent form submission',
    (tester) async {
      final writes = <Map<String, dynamic>>[];
      final api = CgoApi(
        base: Uri.parse('https://fixture.invalid/api/v2/'),
        client: MockClient((request) async {
          if (request.method == 'POST') {
            writes.add(
              Map<String, dynamic>.from(jsonDecode(request.body) as Map),
            );
            return http.Response('{"id":1}', 201);
          }
          return http.Response(
            '{"agents":[],"workshops":[],"mappings":[]}',
            200,
          );
        }),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: MastersPage(
              api: api,
              unit: 'autos',
              manageableUnits: const ['autos'],
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(writes, isEmpty);
      await tester.tap(find.text('Agentes e historial'));
      await tester.pumpAndSettle();
      Finder field(String label) => find.byWidgetPredicate(
        (w) => w is TextField && w.decoration?.labelText == label,
      );
      await tester.enterText(
        field('Nombre del nuevo agente'),
        'Synthetic agent',
      );
      await tester.enterText(
        field('Inicio de asignación (AAAA-MM-DD; vacío = hoy en Lima)'),
        '2026-01-01',
      );
      await tester.ensureVisible(find.text('Crear agente con ID permanente'));
      await tester.tap(find.text('Crear agente con ID permanente'));
      await tester.pumpAndSettle();
      expect(writes, [
        {
          'display_name': 'Synthetic agent',
          'primary_unit': 'autos',
          'authorized_units': ['autos'],
          'effective_from': '2026-01-01',
        },
      ]);
    },
  );
}
