import 'package:flutter/material.dart';

import 'api.dart';

class ReductionsForm extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final int? agentId;
  final VoidCallback? onSaved;
  const ReductionsForm({
    super.key,
    required this.api,
    required this.unit,
    this.agentId,
    this.onSaved,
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
  Map<String, dynamic>? suggestion;
  String? capacityVersion;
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
    final full = kind == 'unit_closure' || kind == 'holiday';
    final all = full || kind == 'workshop_capacity';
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
          'fraction': full ? '1' : fraction.text,
          'kind': kind,
          'reason': reason.text,
          'supersedes_id': supersedes.text.isEmpty
              ? null
              : int.tryParse(supersedes.text),
          'use_capacity_suggestion': capacityVersion != null,
          'capacity_version': capacityVersion,
        },
      );
      if (mounted) {
        setState(
          () => message =
              'Reducción aprobada, versión ${result['version']}. Se aplica la mayor superposición; no se redistribuye la meta.',
        );
        widget.onSaved?.call();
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

  Future<void> inspectCapacity() async {
    setState(() {
      busy = true;
      message = '';
      capacityVersion = null;
    });
    try {
      final data = await widget.api.call(
        'GET',
        'units/${widget.unit}/capacity-suggestion?date=${start.text}',
      );
      if (mounted) setState(() => suggestion = data);
    } catch (error) {
      if (mounted) {
        setState(
          () => message = error is ApiError
              ? error.message
              : 'No se pudo consultar la capacidad.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  void acceptCapacity() {
    final pair = suggestion?['suggested_fraction_exact'] as List?;
    if (pair == null) return;
    setState(() {
      start.text = suggestion!['date'] as String;
      end.text = start.text;
      fraction.text = pair.join('/');
      capacityVersion = suggestion!['version'] as String;
    });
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
        'Cierre, feriado y capacidad afectan a toda la unidad. Los demás motivos afectan al agente seleccionado. No registre ausencias no autorizadas.',
      ),
      DropdownButtonFormField<String>(
        initialValue: kind,
        items: kinds.entries
            .map((e) => DropdownMenuItem(value: e.key, child: Text(e.value)))
            .toList(),
        onChanged: (value) => setState(() {
          kind = value!;
          capacityVersion = null;
          suggestion = null;
        }),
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
          onChanged: (_) {
            if ([start, end, fraction].contains(field.$1)) {
              setState(() => capacityVersion = null);
            }
          },
        ),
      if (kind == 'workshop_capacity') ...[
        OutlinedButton(
          onPressed: busy ? null : inspectCapacity,
          child: const Text('Consultar sugerencia para fecha Desde'),
        ),
        if (suggestion != null)
          Text(
            suggestion!['suggested_fraction_exact'] == null
                ? 'Referencia incompleta: indique una fracción manual con motivo.'
                : 'Sugerencia exacta: ${(suggestion!['suggested_fraction_exact'] as List).join('/')}',
          ),
        if (suggestion?['suggested_fraction_exact'] != null)
          OutlinedButton(
            onPressed: busy ? null : acceptCapacity,
            child: const Text('Usar sugerencia exacta solo para ese día'),
          ),
        if (capacityVersion != null)
          const Text(
            'Se comprobará que la capacidad no haya cambiado antes de aprobar.',
          ),
      ],
      const SizedBox(height: 16),
      FilledButton(
        onPressed: busy ? null : save,
        child: const Text('Registrar reducción aprobada'),
      ),
      if (message.isNotEmpty) Text(message),
    ],
  );
}
