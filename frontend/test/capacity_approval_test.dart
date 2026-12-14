import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:cgo_v2_frontend/api.dart';
import 'package:cgo_v2_frontend/reductions_form.dart';

void main() {
  testWidgets(
    'Capacity suggestions remain read-only until an explicit exact unit approval',
    (tester) async {
      tester.view.physicalSize = const Size(1200, 2200);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final writes = <Map<String, dynamic>>[];
      final api = CgoApi(
        base: Uri.parse('https://fixture.invalid/api/v2/'),
        client: MockClient((request) async {
          if (request.method == 'GET') {
            return http.Response(
              jsonEncode({
                'date': '2026-11-02',
                'suggested_fraction_exact': [1, 3],
                'suggested_fraction': '0.3333333333',
                'version': 'fixture-v1',
              }),
              200,
            );
          }
          writes.add(
            Map<String, dynamic>.from(jsonDecode(request.body) as Map),
          );
          return http.Response('{"version":1}', 201);
        }),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: ReductionsForm(api: api, unit: 'autos', agentId: 99),
            ),
          ),
        ),
      );
      await tester.tap(find.byType(DropdownButtonFormField<String>));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Reducción de capacidad aprobada').last);
      await tester.pumpAndSettle();
      Finder field(String label) => find.byWidgetPredicate(
        (w) => w is TextField && w.decoration?.labelText == label,
      );
      await tester.enterText(field('Desde (AAAA-MM-DD)'), '2026-11-02');
      await tester.enterText(
        field('Motivo obligatorio'),
        'Synthetic explicit approval',
      );
      await tester.tap(find.text('Consultar sugerencia para fecha Desde'));
      await tester.pumpAndSettle();
      expect(writes, isEmpty);
      await tester.tap(find.text('Usar sugerencia exacta solo para ese día'));
      await tester.pumpAndSettle();
      expect(writes, isEmpty);
      await tester.tap(find.text('Registrar reducción aprobada'));
      await tester.pumpAndSettle();
      expect(writes.single['fraction'], '1/3');
      expect(writes.single['agent_id'], isNull);
      expect(writes.single['use_capacity_suggestion'], isTrue);
      expect(writes.single['capacity_version'], 'fixture-v1');
      expect(writes.single['from_date'], writes.single['to_date']);
    },
  );
}
