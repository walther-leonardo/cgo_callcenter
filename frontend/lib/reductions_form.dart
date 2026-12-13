import 'package:flutter/material.dart';

import 'api.dart';

class ReductionsForm extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final int? agentId;
  const ReductionsForm({
    super.key,
    required this.api,
    required this.unit,
    this.agentId,
  });
  @override
  State<ReductionsForm> createState() => _ReductionsFormState();
}

class _ReductionsFormState extends State<ReductionsForm> {
  final start = TextEditingController(),
      end = TextEditingController(),
      fraction = TextEditingController(),
      reason = TextEditingController(),
      supersedes = TextEditingController();
  String kind = 'authorized_leave', message = '';
  bool busy = false;
  static const kinds = {
    'authorized_leave': 'Permiso autorizado',
    'vacation': 'Vacaciones',
    'medical_leave': 'Descanso médico',
    'support': 'Apoyo operativo',
    'unit_closure': 'Cierre total de unidad',
    'holiday': 'Feriado no laborable',
    'workshop_capacity': 'Reducción de capacidad aprobada',
  };
  @override
  void dispose() {
    for (final controller in [start, end, fraction, reason, supersedes]) {
      controller.dispose();
    }
    super.dispose();
  }

  Future<void> save() async {
    if (supersedes.text.isNotEmpty && int.tryParse(supersedes.text) == null) {
      setState(() => message = 'ID anterior inválido.');
      return;
    }
    final all = kind == 'unit_closure' || kind == 'holiday';
    if ((!all && widget.agentId == null) || reason.text.trim().isEmpty) {
      setState(() => message = 'Seleccione agente e indique el motivo.');
      return;
    }
    setState(() {
      busy = true;
      message = '';
    });
    try {
      final result = await widget.api.call(
        'POST',
        'units/${widget.unit}/reductions',
        data: {
          'agent_id': all ? null : widget.agentId,
          'from_date': start.text,
          'to_date': end.text,
          'fraction': all ? '1' : fraction.text,
          'kind': kind,
          'reason': reason.text,
          'supersedes_id': supersedes.text.isEmpty
              ? null
              : int.tryParse(supersedes.text),
        },
      );
      if (mounted) {
        setState(
          () => message =
              'Reducción aprobada, versión ${result['version']}. Se aplica la mayor superposición; no se redistribuye la meta.',
        );
      }
    } catch (error) {
      if (mounted) {
        setState(
          () => message = error is ApiError
              ? error.message
              : 'No se pudo guardar.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      const Divider(height: 40),
      Text(
        'Reducciones aprobadas',
        style: Theme.of(context).textTheme.titleLarge,
      ),
      const Text(
        'El cierre o feriado afecta a toda la unidad. Los demás motivos afectan al agente seleccionado. No registre ausencias no autorizadas.',
      ),
      DropdownButtonFormField<String>(
        initialValue: kind,
        items: kinds.entries
            .map((e) => DropdownMenuItem(value: e.key, child: Text(e.value)))
            .toList(),
        onChanged: (value) => setState(() => kind = value!),
      ),
      for (final field in [
        (start, 'Desde (AAAA-MM-DD)'),
        (end, 'Hasta inclusive (AAAA-MM-DD)'),
        (fraction, 'Fracción aprobada de 0 a 1; 0.5 = 50%'),
        (reason, 'Motivo obligatorio'),
        (supersedes, 'ID anterior a reemplazar, solo para correcciones'),
      ])
        TextField(
          controller: field.$1,
          decoration: InputDecoration(labelText: field.$2),
        ),
      const SizedBox(height: 16),
      FilledButton(
        onPressed: busy ? null : save,
        child: const Text('Registrar reducción aprobada'),
      ),
      if (message.isNotEmpty) Text(message),
    ],
  );
}
