import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:cgo_v2_frontend/api.dart';
import 'package:cgo_v2_frontend/commission_admin_page.dart';

void main() {
  testWidgets(
    'Policy reads and simulation cannot activate or close a commission',
    (tester) async {
      tester.view.physicalSize = const Size(1200, 3200);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final writes = <String>[];
      final api = CgoApi(
        base: Uri.parse('https://fixture.invalid/api/v2/'),
        client: MockClient((request) async {
          if (request.method != 'GET') writes.add(request.url.path);
          final data = request.url.path.endsWith('/agents')
              ? {'agents': []}
              : request.url.path.endsWith('/commission-policies')
              ? {
                  'versions': [],
                  'service_catalog': ['Preventivo'],
                  'legacy_expression': 'base_incentive',
                }
              : request.url.path.endsWith('/commission-adjustments')
              ? {'adjustments': []}
              : request.url.path.endsWith('/commission-simulation')
              ? {'amount_cents': 10000, 'simulation': true}
              : {'version': 1};
          return http.Response(jsonEncode(data), 200);
        }),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: CommissionAdminPage(api: api, unit: 'autos'),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(writes, isEmpty);
      Finder field(String label) => find.byWidgetPredicate(
        (widget) =>
            widget is TextField && widget.decoration?.labelText == label,
      );
      await tester.enterText(
        field('Mes de política o cierre (AAAA-MM; desde 2026-11)'),
        '2026-11',
      );
      await tester.tap(find.text('Consultar versiones y catálogo'));
      await tester.pumpAndSettle();
      expect(writes, isEmpty);
      await tester.tap(find.text('Usar lógica heredada en el editor'));
      await tester.enterText(field('Incentivo base (S/)'), '100');
      await tester.enterText(
        field('Resultado simulado de citas efectivas'),
        '50',
      );
      await tester.enterText(
        field('Meta ajustada simulada (sin redondear)'),
        '100',
      );
      await tester.tap(find.text('Simular'));
      await tester.pumpAndSettle();
      expect(writes, ['/api/v2/units/autos/commission-simulation']);
      expect(find.textContaining('Solo simulación: S/ 100.00'), findsOneWidget);
      await tester.tap(find.text('Preventivo'));
      await tester.enterText(
        field('Motivo obligatorio para nueva política'),
        'Synthetic explicit policy',
      );
      await tester.tap(find.text('Guardar versión activa de política'));
      await tester.pumpAndSettle();
      expect(writes.last, '/api/v2/units/autos/commission-policies');
      expect(writes.where((path) => path.endsWith('/close')), isEmpty);
    },
  );
}
