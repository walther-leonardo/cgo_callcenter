import 'package:flutter/material.dart';

import 'api.dart';
import 'capacity_form.dart';

class MastersPage extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final List<String> manageableUnits;
  const MastersPage({
    super.key,
    required this.api,
    required this.unit,
    required this.manageableUnits,
  });
  @override
  State<MastersPage> createState() => _MastersPageState();
}

class _MastersPageState extends State<MastersPage> {
  final name = TextEditingController(),
      initial = TextEditingController(),
      workshopName = TextEditingController(),
      external = TextEditingController(),
      from = TextEditingController(),
      until = TextEditingController(),
      reason = TextEditingController(),
      assignmentDate = TextEditingController(),
      endDate = TextEditingController();
  List<dynamic> agents = [], workshops = [], mappings = [];
  String message = '', source = 'tidb', entity = 'agent';
  int? entityId, assignmentAgent, endId;
  bool secondary = false, busy = false;
  @override
  void initState() {
    super.initState();
    refresh();
  }

  @override
  void dispose() {
    for (final c in [
      name,
      initial,
      workshopName,
      external,
      from,
      until,
      reason,
      assignmentDate,
      endDate,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> read() async {
    final data = await widget.api.call('GET', 'units/${widget.unit}/masters');
    if (mounted) {
      setState(() {
        agents = data['agents'] as List;
        workshops = data['workshops'] as List;
        mappings = data['mappings'] as List;
      });
    }
  }

  Future<void> action(Future<void> Function() task) async {
    setState(() {
      busy = true;
      message = '';
    });
    try {
      await task();
      await read();
      if (mounted) {
        setState(
          () => message =
              'Cambio registrado con identidad e historial conservados.',
        );
      }
    } catch (error) {
      if (mounted) {
        setState(
          () => message = error is ApiError
              ? error.message
              : 'Revise los datos ingresados.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> refresh() => action(() async {});
  Future<void> createAgent() => action(() async {
    await widget.api.call(
      'POST',
      'agents',
      data: {
        'display_name': name.text,
        'primary_unit': widget.unit,
        'authorized_units': secondary ? widget.manageableUnits : [widget.unit],
        'effective_from': initial.text.isEmpty ? null : initial.text,
      },
    );
    name.clear();
    initial.clear();
  });
  Future<void> createWorkshop() => action(() async {
    await widget.api.call(
      'POST',
      'workshops',
      data: {'unit': widget.unit, 'display_name': workshopName.text},
    );
    workshopName.clear();
  });
  Future<void> createMapping() => action(() async {
    if (entityId == null) {
      throw const ApiError(422, 'Seleccione una identidad interna.');
    }
    await widget.api.call(
      'POST',
      'mappings',
      data: {
        'source': source,
        'external_id': external.text,
        'agent_id': entity == 'agent' ? entityId : null,
        'workshop_id': entity == 'workshop' ? entityId : null,
        'effective_from': from.text,
        'effective_to': until.text.isEmpty ? null : until.text,
        'reason': reason.text,
      },
    );
    external.clear();
  });
  Future<void> assign() => action(() async {
    if (assignmentAgent == null) {
      throw const ApiError(422, 'Seleccione agente para la asignación.');
    }
    await widget.api.call(
      'POST',
      'agents/$assignmentAgent/assignments',
      data: {
        'unit': widget.unit,
        'effective_from': assignmentDate.text,
        'reason': reason.text,
      },
    );
  });
  Future<void> closeMapping() => action(() async {
    if (endId == null) {
      throw const ApiError(422, 'Seleccione el mapeo que desea cerrar.');
    }
    await widget.api.call(
      'PUT',
      'mappings/$endId/end',
      data: {'effective_to': endDate.text, 'reason': reason.text},
    );
  });
  Widget field(TextEditingController c, String label) => TextField(
    controller: c,
    decoration: InputDecoration(labelText: label),
  );
  Widget section(String title, List<Widget> children) => ExpansionTile(
    title: Text(title),
    children: [
      Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: children,
        ),
      ),
    ],
  );
  Widget button(String label, Future<void> Function() call) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 12),
    child: FilledButton(onPressed: busy ? null : call, child: Text(label)),
  );
  @override
  Widget build(BuildContext context) {
    final entities = entity == 'agent' ? agents : workshops;
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text(
          'Maestros · ${widget.unit}',
          style: Theme.of(context).textTheme.headlineSmall,
        ),
        const Text(
          'Configure identificadores externos de forma manual y exacta. Las fechas de vigencia conservan la atribución histórica. No se infieren nombres ni se copia configuración de V1.',
        ),
        button('Consultar maestros', refresh),
        field(reason, 'Motivo obligatorio para cambios de asignación o mapeo'),
        section('Agentes e historial', [
          for (final agent in agents)
            ListTile(
              title: Text('${agent['display_name']} · ID ${agent['id']}'),
              subtitle: Text(
                'Unidades autorizadas: ${(agent['authorized_units'] as List).join(', ')}\n${(agent['assignments'] as List).map((a) => '${a['effective_from']} → ${a['unit']} · ${a['reason']}').join('\n')}',
              ),
            ),
          field(name, 'Nombre del nuevo agente'),
          field(
            initial,
            'Inicio de asignación (AAAA-MM-DD; vacío = hoy en Lima)',
          ),
          if (widget.manageableUnits.length > 1)
            CheckboxListTile(
              value: secondary,
              onChanged: (value) => setState(() => secondary = value!),
              title: const Text('Autorizar actividad en ambas unidades'),
            ),
          button('Crear agente con ID permanente', createAgent),
          DropdownButtonFormField<int>(
            initialValue: assignmentAgent,
            decoration: const InputDecoration(
              labelText: 'Agente para cambio permanente',
            ),
            items: agents
                .map(
                  (a) => DropdownMenuItem<int>(
                    value: a['id'] as int,
                    child: Text('${a['display_name']}'),
                  ),
                )
                .toList(),
            onChanged: (id) => setState(() => assignmentAgent = id),
          ),
          field(
            assignmentDate,
            'Nueva asignación primaria a esta unidad desde (AAAA-MM-DD)',
          ),
          button('Registrar cambio permanente de unidad', assign),
          const Text(
            'El apoyo temporal se registra como reducción autorizada de la meta primaria; no como cambio permanente.',
          ),
        ]),
        section('Talleres', [
          for (final workshop in workshops)
            ListTile(
              title: Text('${workshop['display_name']} · ID ${workshop['id']}'),
            ),
          field(workshopName, 'Nombre del nuevo taller'),
          button('Crear taller en esta unidad', createWorkshop),
          CapacityForm(
            api: widget.api,
            unit: widget.unit,
            workshops: workshops,
          ),
        ]),
        section('Identificadores externos y vigencias', [
          for (final mapping in mappings)
            ListTile(
              title: Text(
                'ID ${mapping['id']} · ${mapping['source']} · ${mapping['external_id']}',
              ),
              subtitle: Text(
                '${mapping['agent_id'] != null ? 'Agente ${mapping['agent_id']}' : 'Taller ${mapping['workshop_id']}'} · ${mapping['effective_from']} → ${mapping['effective_to'] ?? 'vigente'}\n${mapping['reason']}',
              ),
            ),
          DropdownButtonFormField<String>(
            initialValue: source,
            decoration: const InputDecoration(labelText: 'Fuente'),
            items: [
              'tidb',
              'databricks',
              'clearmechanic',
              'cloudtalk',
            ].map((s) => DropdownMenuItem(value: s, child: Text(s))).toList(),
            onChanged: (value) => setState(() => source = value!),
          ),
          DropdownButtonFormField<String>(
            initialValue: entity,
            decoration: const InputDecoration(
              labelText: 'Tipo de identidad interna',
            ),
            items: const [
              DropdownMenuItem(value: 'agent', child: Text('Agente')),
              DropdownMenuItem(value: 'workshop', child: Text('Taller')),
            ],
            onChanged: (value) => setState(() {
              entity = value!;
              entityId = null;
            }),
          ),
          DropdownButtonFormField<int>(
            key: ValueKey(entity),
            initialValue: entityId,
            decoration: const InputDecoration(labelText: 'Identidad interna'),
            items: entities
                .map(
                  (e) => DropdownMenuItem<int>(
                    value: e['id'] as int,
                    child: Text('${e['display_name']} · ${e['id']}'),
                  ),
                )
                .toList(),
            onChanged: (value) => setState(() => entityId = value),
          ),
          field(
            external,
            'Identificador externo exacto (CloudTalk sin ID: name:etiqueta exacta)',
          ),
          field(from, 'Vigente desde (AAAA-MM-DD)'),
          field(until, 'Fin exclusivo opcional (AAAA-MM-DD)'),
          button('Registrar mapeo manual', createMapping),
          DropdownButtonFormField<int>(
            initialValue: endId,
            decoration: const InputDecoration(
              labelText: 'Mapeo existente para cerrar o acortar',
            ),
            items: mappings
                .map(
                  (m) => DropdownMenuItem<int>(
                    value: m['id'] as int,
                    child: Text(
                      '${m['id']} · ${m['source']} · ${m['external_id']}',
                    ),
                  ),
                )
                .toList(),
            onChanged: (id) => setState(() => endId = id),
          ),
          field(endDate, 'Nueva fecha de fin exclusiva (AAAA-MM-DD)'),
          button('Cerrar vigencia conservando historial', closeMapping),
        ]),
        if (busy) const LinearProgressIndicator(),
        if (message.isNotEmpty) Text(message),
      ],
    );
  }
}
