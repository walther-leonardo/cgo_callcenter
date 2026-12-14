import 'package:flutter/material.dart';

import 'api.dart';

class CapacityForm extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final List<dynamic> workshops;
  const CapacityForm({
    super.key,
    required this.api,
    required this.unit,
    required this.workshops,
  });
  @override
  State<CapacityForm> createState() => _CapacityFormState();
}

class _CapacityFormState extends State<CapacityForm> {
  final effective = TextEditingController(),
      weekday = TextEditingController(),
      saturday = TextEditingController(),
      day = TextEditingController(),
      cap = TextEditingController(),
      reason = TextEditingController();
  int? workshop;
  bool busy = false;
  String message = '';
  Map<String, dynamic>? suggestion;
  @override
  void dispose() {
    for (final c in [effective, weekday, saturday, day, cap, reason]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> action(Future<void> Function() task) async {
    setState(() {
      busy = true;
      message = '';
    });
    try {
      await task();
    } catch (error) {
      if (mounted) {
        setState(
          () => message = error is ApiError
              ? error.message
              : 'Revise fechas y capacidades enteras.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  int? optional(TextEditingController c) =>
      c.text.trim().isEmpty ? null : int.parse(c.text);
  Future<void> save(bool normal) => action(() async {
    if (workshop == null) throw const ApiError(422, 'Seleccione un taller.');
    await widget.api.call(
      'POST',
      'workshops/$workshop/${normal ? 'capacity' : 'date-caps'}',
      data: normal
          ? {
              'effective_from': effective.text,
              'weekday_capacity': optional(weekday),
              'saturday_capacity': optional(saturday),
              'reason': reason.text,
            }
          : {
              'on_date': day.text,
              'capacity': optional(cap),
              'reason': reason.text,
            },
    );
    if (mounted) {
      setState(
        () => message = 'Capacidad versionada. No se redujo ninguna meta ni se modificó el sistema de reservas.',
      );
    }
  });
  Future<void> inspect() => action(() async {
    final data = await widget.api.call(
      'GET',
      'units/${widget.unit}/capacity-suggestion?date=${day.text}',
    );
    if (mounted) setState(() => suggestion = data);
  });
  Widget field(TextEditingController c, String label) => TextField(
    controller: c,
    decoration: InputDecoration(labelText: label),
  );
  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      const Divider(height: 32),
      Text(
        'Capacidades y topes',
        style: Theme.of(context).textTheme.titleLarge,
      ),
      const Text(
        'Sin definir no equivale a cero. Los topes son totales por taller y día. La reducción de meta se aprueba aparte en Metas.',
      ),
      DropdownButtonFormField<int>(
        initialValue: workshop,
        decoration: const InputDecoration(labelText: 'Taller para capacidad'),
        items: widget.workshops
            .map(
              (w) => DropdownMenuItem<int>(
                value: w['id'] as int,
                child: Text('${w['display_name']}'),
              ),
            )
            .toList(),
        onChanged: (value) => setState(() => workshop = value),
      ),
      field(reason, 'Motivo obligatorio de capacidad o tope'),
      field(effective, 'Capacidad normal vigente desde (AAAA-MM-DD)'),
      field(weekday, 'Capacidad normal lunes a viernes (vacío = sin definir)'),
      field(saturday, 'Capacidad normal sábado (vacío = sin definir)'),
      FilledButton(
        onPressed: busy ? null : () => save(true),
        child: const Text('Guardar versión de capacidad normal'),
      ),
      field(day, 'Fecha de tope o consulta (AAAA-MM-DD)'),
      field(cap, 'Tope de citas del taller (0 = cierre; vacío = quitar tope)'),
      Wrap(
        spacing: 12,
        runSpacing: 12,
        children: [
          FilledButton(
            onPressed: busy ? null : () => save(false),
            child: const Text('Guardar tope de esta fecha'),
          ),
          OutlinedButton(
            onPressed: busy ? null : inspect,
            child: const Text('Consultar pérdida de capacidad de unidad'),
          ),
        ],
      ),
      if (suggestion != null) ...[
        for (final row in suggestion!['workshops'] as List)
          Text(
            '${row['name']} · normal ${row['normal'] ?? 'sin definir'} · restringida ${row['restricted'] ?? 'sin definir'}',
          ),
        Text(
          suggestion!['suggested_fraction_exact'] == null
              ? 'Se requiere reducción manual: no hay referencia completa y válida.'
              : 'Fracción sugerida: ${(suggestion!['suggested_fraction_exact'] as List).join('/')} · pendiente de aprobación en Metas.',
        ),
      ],
      if (busy) const LinearProgressIndicator(),
      if (message.isNotEmpty) Text(message),
    ],
  );
}
