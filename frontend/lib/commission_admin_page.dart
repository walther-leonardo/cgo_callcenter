import 'package:flutter/material.dart';

import 'api.dart';

class CommissionAdminPage extends StatefulWidget {
  final CgoApi api;
  final String unit;
  const CommissionAdminPage({super.key, required this.api, required this.unit});
  @override
  State<CommissionAdminPage> createState() => _CommissionAdminPageState();
}

class _CommissionAdminPageState extends State<CommissionAdminPage> {
  final month = TextEditingController(),
      expression = TextEditingController(),
      base = TextEditingController(),
      reason = TextEditingController(),
      result = TextEditingController(),
      target = TextEditingController(),
      decisionReason = TextEditingController();
  List<dynamic> agents = [], versions = [], adjustments = [], catalog = [];
  final Set<String> services = {};
  int? agent;
  String message = '', legacy = '';
  bool busy = false;
  @override
  void initState() {
    super.initState();
    loadAgents();
  }

  @override
  void dispose() {
    for (final c in [
      month,
      expression,
      base,
      reason,
      result,
      target,
      decisionReason,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> loadAgents() async {
    try {
      final data = await widget.api.call('GET', 'units/${widget.unit}/agents');
      if (mounted) setState(() => agents = data['agents'] as List);
    } catch (_) {
      if (mounted) {
        setState(() => message = 'No se pudo cargar el maestro de agentes.');
      }
    }
  }

  Future<void> action(Future<void> Function() work) async {
    setState(() {
      busy = true;
      message = '';
    });
    try {
      await work();
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError
              ? e.message
              : 'No se pudo completar la solicitud.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> read() => action(() async {
    final data = await widget.api.call(
      'GET',
      'units/${widget.unit}/commission-policies?month=${month.text}',
    );
    final register = await widget.api.call(
      'GET',
      'units/${widget.unit}/commission-adjustments',
    );
    if (mounted) {
      setState(() {
        versions = data['versions'] as List;
        catalog = data['service_catalog'] as List;
        legacy = data['legacy_expression'] as String;
        adjustments = register['adjustments'] as List;
      });
    }
  });
  Future<void> simulate() => action(() async {
    final data = await widget.api.call(
      'POST',
      'units/${widget.unit}/commission-simulation',
      data: {
        'expression': expression.text,
        'result': result.text,
        'target': target.text,
        'base_incentive': base.text,
        'rounding': 'half_even',
      },
    );
    if (mounted) {
      setState(
        () => message =
            'Solo simulación: S/ ${(data['amount_cents'] / 100).toStringAsFixed(2)}. No se activó ni cerró ninguna comisión.',
      );
    }
  });
  Future<void> savePolicy() => action(() async {
    final data = await widget.api.call(
      'POST',
      'units/${widget.unit}/commission-policies',
      data: {
        'month': month.text,
        'expression': expression.text,
        'base_incentive': base.text,
        'rounding': 'half_even',
        'eligible_services': services.toList(),
        'reason': reason.text,
      },
    );
    if (mounted) {
      setState(
        () => message =
            'Política versionada: ${data['version']}. La conciliación usa los resultados reales disponibles.',
      );
    }
  });
  Future<void> close() => action(() async {
    if (agent == null) {
      throw const ApiError(422, 'Seleccione el agente para el cierre.');
    }
    await widget.api.call(
      'POST',
      'units/${widget.unit}/agents/$agent/commission/close',
      data: {'month': month.text},
    );
    if (mounted) {
      setState(
        () => message = 'Importe conciliado cerrado y preservado. Este registro no representa un pago.',
      );
    }
  });
  Future<void> decide(int id, bool approve) => action(() async {
    await widget.api.call(
      'POST',
      'units/${widget.unit}/commission-adjustments/$id/decision',
      data: {'approve': approve, 'reason': decisionReason.text},
    );
    final register = await widget.api.call(
      'GET',
      'units/${widget.unit}/commission-adjustments',
    );
    if (mounted) {
      setState(() {
        adjustments = register['adjustments'] as List;
        message = 'Decisión registrada con su motivo.';
      });
    }
  });
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(24),
    children: [
      Text(
        'Políticas y cierres · ${widget.unit}',
        style: Theme.of(context).textTheme.headlineSmall,
      ),
      const Text(
        'Superadmin. Configure parámetros históricos explícitos; no se deducen de valores actuales. Redondeo monetario: mitad al par.',
      ),
      TextField(
        controller: month,
        decoration: const InputDecoration(
          labelText: 'Mes de política o cierre (AAAA-MM; desde 2026-11)',
        ),
      ),
      Align(
        alignment: Alignment.centerLeft,
        child: OutlinedButton(
          onPressed: busy ? null : read,
          child: const Text('Consultar versiones y catálogo'),
        ),
      ),
      for (final version in versions)
        ListTile(
          title: Text(
            'Versión ${version['id']} · base S/ ${version['base_incentive']}',
          ),
          subtitle: Text(
            '${version['expression']}\nServicios: ${version['eligible_services']}\nMotivo: ${version['reason']}',
          ),
        ),
      TextField(
        controller: expression,
        maxLines: 4,
        decoration: const InputDecoration(
          labelText: 'Expresión matemática restringida',
        ),
      ),
      Align(
        alignment: Alignment.centerLeft,
        child: TextButton(
          onPressed: legacy.isEmpty
              ? null
              : () => setState(() => expression.text = legacy),
          child: const Text('Usar lógica heredada en el editor'),
        ),
      ),
      TextField(
        controller: base,
        decoration: const InputDecoration(labelText: 'Incentivo base (S/)'),
      ),
      Wrap(
        spacing: 8,
        children: catalog
            .map(
              (s) => FilterChip(
                label: Text('$s'),
                selected: services.contains(s),
                onSelected: (yes) => setState(() {
                  if (yes) {
                    services.add('$s');
                  } else {
                    services.remove(s);
                  }
                }),
              ),
            )
            .toList(),
      ),
      TextField(
        controller: reason,
        decoration: const InputDecoration(
          labelText: 'Motivo obligatorio para nueva política',
        ),
      ),
      const Divider(),
      const Text('Simulación sin persistencia ni activación'),
      TextField(
        controller: result,
        decoration: const InputDecoration(
          labelText: 'Resultado simulado de citas efectivas',
        ),
      ),
      TextField(
        controller: target,
        decoration: const InputDecoration(
          labelText: 'Meta ajustada simulada (sin redondear)',
        ),
      ),
      Wrap(
        spacing: 12,
        runSpacing: 12,
        children: [
          OutlinedButton(
            onPressed: busy ? null : simulate,
            child: const Text('Simular'),
          ),
          FilledButton(
            onPressed: busy ? null : savePolicy,
            child: const Text('Guardar versión activa de política'),
          ),
        ],
      ),
      const Divider(height: 40),
      const Text(
        'Cierre manual del importe conciliado. Desde el día 8 del mes siguiente; la API comprueba todos los requisitos.',
      ),
      DropdownButtonFormField<int>(
        initialValue: agent,
        decoration: const InputDecoration(labelText: 'Agente para cierre'),
        items: agents
            .map(
              (a) => DropdownMenuItem<int>(
                value: a['id'] as int,
                child: Text('${a['display_name']}'),
              ),
            )
            .toList(),
        onChanged: (value) => setState(() => agent = value),
      ),
      Align(
        alignment: Alignment.centerLeft,
        child: FilledButton(
          onPressed: busy ? null : close,
          child: const Text('Cerrar importe conciliado del mes'),
        ),
      ),
      const Divider(height: 40),
      const Text('Registro de ajustes (solo Superadmin)'),
      TextField(
        controller: decisionReason,
        decoration: const InputDecoration(
          labelText: 'Motivo obligatorio para decisión',
        ),
      ),
      for (final item in adjustments)
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Ajuste ${item['id']} · cierre ${item['closing_id']} · ${item['status']} · diferencia S/ ${(item['difference_cents'] / 100).toStringAsFixed(2)}',
                ),
                Text(
                  'Recalculado S/ ${(item['recalculated_cents'] / 100).toStringAsFixed(2)} · ${item['reason']}',
                ),
                if (item['status'] == 'pending')
                  Wrap(
                    spacing: 12,
                    children: [
                      TextButton(
                        onPressed: busy
                            ? null
                            : () => decide(item['id'] as int, true),
                        child: const Text('Aprobar'),
                      ),
                      TextButton(
                        onPressed: busy
                            ? null
                            : () => decide(item['id'] as int, false),
                        child: const Text('Rechazar'),
                      ),
                    ],
                  ),
              ],
            ),
          ),
        ),
      if (busy) const LinearProgressIndicator(),
      if (message.isNotEmpty) Text(message),
    ],
  );
}
