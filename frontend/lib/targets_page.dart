import 'package:flutter/material.dart';

import 'api.dart';
import 'reductions_form.dart';
import 'reductions_history.dart';

class TargetsPage extends StatefulWidget {
  final CgoApi api;
  final String unit;
  const TargetsPage({super.key, required this.api, required this.unit});
  @override
  State<TargetsPage> createState() => _TargetsPageState();
}

class _TargetsPageState extends State<TargetsPage> {
  final month = TextEditingController(
    text: DateTime.now()
        .toUtc()
        .subtract(const Duration(hours: 5))
        .toIso8601String()
        .substring(0, 7),
  );
  final amount = TextEditingController(), reason = TextEditingController();
  List<dynamic> agents = [];
  int? agent;
  String message = '';
  int revision = 0;
  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void didUpdateWidget(covariant TargetsPage old) {
    super.didUpdateWidget(old);
    if (old.unit != widget.unit) {
      agents = [];
      agent = null;
      load();
    }
  }

  @override
  void dispose() {
    month.dispose();
    amount.dispose();
    reason.dispose();
    super.dispose();
  }

  Future<void> load() async {
    final unit = widget.unit;
    try {
      final data = await widget.api.call('GET', 'units/$unit/agents');
      if (mounted && unit == widget.unit) {
        setState(() => agents = data['agents'] as List);
      }
    } catch (_) {
      if (mounted) {
        setState(() => message = 'No se pudo cargar el maestro de agentes.');
      }
    }
  }

  Future<void> save() async {
    if (agent == null || reason.text.trim().isEmpty) {
      setState(() => message = 'Seleccione agente e indique un motivo.');
      return;
    }
    try {
      await widget.api.call(
        'POST',
        'units/${widget.unit}/agents/$agent/targets',
        data: {
          'month': month.text,
          'amount': amount.text,
          'reason': reason.text,
        },
      );
      if (mounted) {
        setState(
          () => message = 'Versión de meta guardada. Las reducciones aprobadas se conservan.',
        );
      }
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError ? e.message : 'No se pudo guardar.',
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(24),
    children: [
      const Text('Metas mensuales', style: TextStyle(fontSize: 26)),
      DropdownButtonFormField<int>(
        initialValue: agent,
        decoration: const InputDecoration(labelText: 'Agente'),
        items: agents
            .map(
              (a) => DropdownMenuItem<int>(
                value: a['id'] as int,
                child: Text(a['display_name'] as String),
              ),
            )
            .toList(),
        onChanged: (value) => setState(() => agent = value),
      ),
      if (agents.isEmpty)
        const Text(
          'Registre los agentes autorizados antes de configurar metas.',
        ),
      TextField(
        controller: month,
        decoration: const InputDecoration(labelText: 'Mes (AAAA-MM)'),
      ),
      TextField(
        controller: amount,
        decoration: const InputDecoration(
          labelText: 'Meta mensual de citas efectivas',
        ),
      ),
      TextField(
        controller: reason,
        decoration: const InputDecoration(labelText: 'Motivo de la versión'),
      ),
      const SizedBox(height: 16),
      Align(
        alignment: Alignment.centerLeft,
        child: FilledButton(
          onPressed: save,
          child: const Text('Guardar versión de meta'),
        ),
      ),
      Text(message),
      ReductionsForm(
        key: ValueKey(widget.unit),
        api: widget.api,
        unit: widget.unit,
        agentId: agent,
        onSaved: () => setState(() => revision++),
      ),
      ReductionsHistory(
        key: ValueKey('${widget.unit}:$agent:$revision'),
        api: widget.api,
        unit: widget.unit,
        agentId: agent,
      ),
    ],
  );
}
