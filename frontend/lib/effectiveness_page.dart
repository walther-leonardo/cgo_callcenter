import 'dart:async';

import 'package:flutter/material.dart';

import 'api.dart';
import 'web_actions.dart';

class EffectivenessPage extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final bool management;
  final int? ownAgent;
  const EffectivenessPage({
    super.key,
    required this.api,
    required this.unit,
    required this.management,
    this.ownAgent,
  });
  @override
  State<EffectivenessPage> createState() => _EffectivenessPageState();
}

class _EffectivenessPageState extends State<EffectivenessPage> {
  final period = TextEditingController(
    text: DateTime.now()
        .toUtc()
        .subtract(const Duration(hours: 5))
        .toIso8601String()
        .substring(0, 7),
  );
  Map<String, dynamic>? report, alerts, commission;
  List<dynamic> agents = [];
  int? agent;
  String group = 'TODOS', message = '', version = '', loadedScope = '';
  Set<String>? services;
  bool busy = false, onlyReview = false;
  Timer? timer;
  @override
  void initState() {
    super.initState();
    agent = widget.management ? null : widget.ownAgent;
    unawaited(initialize());
  }

  @override
  void dispose() {
    timer?.cancel();
    period.dispose();
    super.dispose();
  }

  Future<void> initialize() async {
    if (widget.management) {
      try {
        final data = await widget.api.call(
          'GET',
          'units/${widget.unit}/agents',
        );
        if (mounted) setState(() => agents = data['agents'] as List);
      } catch (_) {
        if (mounted) {
          setState(() => message = 'No se pudo cargar el maestro de agentes.');
        }
      }
    }
    await load(force: true);
  }

  Future<void> load({bool force = false}) async {
    if (busy) return;
    final selected = period.text;
    if (!RegExp(r'^\d{4}-(0[1-9]|1[0-2])$').hasMatch(selected)) {
      setState(() => message = 'Indique el mes como AAAA-MM.');
      return;
    }
    final scope = '${widget.unit}:$selected:$agent';
    setState(() {
      busy = true;
      if (loadedScope != scope) {
        report = null;
        commission = null;
        version = '';
      }
    });
    final year = selected.substring(0, 4),
        month = int.parse(selected.substring(5)),
        selectedAgent = agent;
    final suffix = selectedAgent == null ? '' : '&agent_id=$selectedAgent';
    try {
      final prefs = await widget.api.call(
        'GET',
        'units/${widget.unit}/preferences',
      );
      final seconds =
          (prefs['polling'] as Map?)?['effectiveness'] as int? ?? 300;
      timer?.cancel();
      timer = Timer.periodic(Duration(seconds: seconds), (_) => load());
      final stamp = await widget.api.call(
        'GET',
        'units/${widget.unit}/effectiveness/version?year=$year$suffix',
      );
      final moneyVersion =
          selectedAgent != null && selected.compareTo('2026-11') >= 0
          ? await widget.api.call(
              'GET',
              'units/${widget.unit}/agents/$selectedAgent/results/version?month=$selected',
            )
          : null;
      final combined = '${stamp['version']}:${moneyVersion?['version']}';
      if (!force && version == combined && report != null) return;
      final filter = services == null
          ? ''
          : '&services=${Uri.encodeComponent(services!.join(','))}';
      final data = await widget.api.call(
        'GET',
        'units/${widget.unit}/effectiveness/scorecards?year=$year&month=$month&group=$group$suffix$filter',
      );
      final review = widget.management
          ? await widget.api.call(
              'GET',
              'units/${widget.unit}/effectiveness/alerts',
            )
          : null;
      final money = moneyVersion != null
          ? await widget.api.call(
              'GET',
              'units/${widget.unit}/agents/$selectedAgent/commission?month=$selected',
            )
          : null;
      if (mounted && selected == period.text && selectedAgent == agent) {
        setState(() {
          report = data;
          alerts = review;
          commission = money;
          loadedScope = scope;
          version = combined;
          message = '';
        });
      }
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError
              ? e.message
              : 'No se pudo actualizar. Se conserva la última lectura válida.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<String?> reasonDialog(String title) async {
    final text = TextEditingController();
    final result = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: TextField(
          controller: text,
          maxLength: 500,
          decoration: const InputDecoration(labelText: 'Motivo obligatorio'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () {
              if (text.text.trim().isNotEmpty) {
                Navigator.pop(context, text.text.trim());
              }
            },
            child: const Text('Confirmar revisión'),
          ),
        ],
      ),
    );
    text.dispose();
    return result;
  }

  Future<void> acknowledge(Map alert) async {
    final reason = await reasonDialog('Reconocer cambio histórico');
    if (reason == null) return;
    try {
      await widget.api.call(
        'POST',
        'units/${widget.unit}/effectiveness/alerts/${alert['id']}/acknowledge',
        data: {'reason': reason},
      );
      await load(force: true);
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError
              ? e.message
              : 'No se pudo registrar la revisión.',
        );
      }
    }
  }

  Future<void> review(Map appointment) async {
    try {
      final data = await widget.api.call(
        'GET',
        'units/${widget.unit}/effectiveness/candidates?appointment_id=${Uri.encodeComponent('${appointment['id_cita']}')}',
      );
      if (!mounted) return;
      final rows = data['candidates'] as List;
      String? selected;
      final selection = await showDialog<String>(
        context: context,
        builder: (context) => StatefulBuilder(
          builder: (context, update) => AlertDialog(
            title: Text('Revisar cita ${appointment['appointment_number']}'),
            content: SizedBox(
              width: 850,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Creación: ${data['appointment']['creation_date'] ?? data['appointment']['fecha_creacion_lima'] ?? 'Desconocida'} · hora ${data['appointment']['creation_time_known'] == false ? 'desconocida' : 'según fuente'}',
                    ),
                    if (rows.isEmpty)
                      const Text(
                        'Sin candidatas elegibles en el contexto verificado.',
                      ),
                    if (rows.isNotEmpty) ...[
                      matrix({
                        'columns': [
                          'Presencia',
                          'Visita',
                          'Nivel',
                          'Diferencia',
                          'Agente',
                        ],
                        'rows': [
                          for (final row in rows)
                            [
                              '${row['presencia_id']}',
                              '${row['fecha_visita']}',
                              '${row['nivel']}',
                              '${row['diferencia_dias']}',
                              '${row['agente']}',
                            ],
                        ],
                      }, firstColumn: false),
                      DropdownButton<String>(
                        isExpanded: true,
                        value: selected,
                        hint: const Text(
                          'Seleccionar presencia explícitamente',
                        ),
                        items: [
                          for (final row in rows)
                            DropdownMenuItem(
                              value: '${row['presencia_id']}',
                              child: Text(
                                '${row['presencia_id']} · ${row['nivel']}',
                              ),
                            ),
                        ],
                        onChanged: (value) => update(() => selected = value),
                      ),
                    ],
                    const Text(
                      'La decisión conserva la ventana y el matching uno a uno. No aprueba comisiones.',
                    ),
                  ],
                ),
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('Cancelar'),
              ),
              FilledButton(
                onPressed: selected == null
                    ? null
                    : () => Navigator.pop(context, selected),
                child: const Text('Continuar con esta candidata'),
              ),
            ],
          ),
        ),
      );
      if (selection == null) return;
      final reason = await reasonDialog('Motivo de corrección manual');
      if (reason == null) return;
      await widget.api.call(
        'POST',
        'units/${widget.unit}/matching-overrides',
        data: {
          'appointment_id': '${appointment['id_cita']}',
          'presence_id': selection,
          'reason': reason,
        },
      );
      await load(force: true);
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError
              ? e.message
              : 'No se pudo revisar el contexto.',
        );
      }
    }
  }

  Widget matrix(Map value, {bool firstColumn = true}) => SingleChildScrollView(
    scrollDirection: Axis.horizontal,
    child: DataTable(
      columns: [
        if (firstColumn) const DataColumn(label: Text('Indicador')),
        for (final label in value['columns'] as List)
          DataColumn(label: Text('$label')),
      ],
      rows: [
        for (final row in value['rows'] as List)
          DataRow(
            cells: [
              for (final cell in row as List)
                DataCell(Text(cell == null ? '—' : '$cell')),
            ],
          ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) {
    final data = report;
    final year = period.text.length >= 4 ? period.text.substring(0, 4) : '';
    final detail = (data?['detail'] as List? ?? [])
        .where((row) => !onlyReview || row['requiere_revision_manual'] == true)
        .toList();
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        Text(
          'Efectividad · ${widget.unit}',
          style: Theme.of(context).textTheme.headlineSmall,
        ),
        Wrap(
          spacing: 16,
          runSpacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            SizedBox(
              width: 170,
              child: TextField(
                controller: period,
                enabled: !busy,
                decoration: const InputDecoration(labelText: 'Mes (AAAA-MM)'),
                onSubmitted: (_) => load(force: true),
              ),
            ),
            if (widget.management)
              DropdownButton<int>(
                value: agent ?? 0,
                items: [
                  const DropdownMenuItem(value: 0, child: Text('General')),
                  for (final value in agents)
                    DropdownMenuItem(
                      value: value['id'] as int,
                      child: Text('${value['display_name']}'),
                    ),
                ],
                onChanged: busy
                    ? null
                    : (value) {
                        setState(() => agent = value == 0 ? null : value);
                        load(force: true);
                      },
              ),
            DropdownButton<String>(
              value: group,
              items: [
                for (final value in ['TODOS', 'PREVENTIVO', 'NO_PREVENTIVO'])
                  DropdownMenuItem(value: value, child: Text(value)),
              ],
              onChanged: busy
                  ? null
                  : (value) {
                      if (value != null) {
                        setState(() => group = value);
                        load(force: true);
                      }
                    },
            ),
            OutlinedButton(
              onPressed: busy ? null : () => load(force: true),
              child: const Text('Consultar caché'),
            ),
          ],
        ),
        if (busy) const LinearProgressIndicator(),
        if (message.isNotEmpty) Text(message),
        if (data != null) ...[
          Wrap(
            spacing: 8,
            children: [
              for (final value in data['services'] as List)
                FilterChip(
                  label: Text('$value'),
                  selected: services == null || services!.contains(value),
                  onSelected: busy
                      ? null
                      : (enabled) {
                          setState(() {
                            services ??= Set<String>.from(
                              data['services'] as List,
                            );
                            if (enabled) {
                              services!.add('$value');
                            } else {
                              services!.remove(value);
                            }
                          });
                          load(force: true);
                        },
                ),
            ],
          ),
          if (data['target_pending'] == true)
            const Text(
              'Meta pendiente de parámetros históricos aprobados para el agente o equipo seleccionado.',
            ),
          Text(
            'Meta mensual original: ${data['original_target'] ?? 'Pendiente'} · ajustada: ${data['adjusted_target'] ?? 'Pendiente'}',
          ),
          const Text(
            'La meta es general; los filtros de servicio cambian la visualización y no distribuyen la meta por servicio.',
          ),
          if (agent != null && commission != null) ...[
            Text(
              'Comisión del agente seleccionado · ${period.text}',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            Text(
              'Provisional: ${commissionMoney(commission!['provisional_cents'])} · aprobada: ${commissionMoney(commission!['approved_total_cents'])}',
            ),
            Text(
              'Citas elegibles: ${commission!['calculation']?['result'] ?? 'Pendiente'} · cumplimiento: ${commission!['calculation']?['achievement_pct'] ?? 'Pendiente'} %',
            ),
            if (commission!['calculation_state'] == 'pending_superadmin_review')
              const Text(
                'Meta ajustada cero: revisión de Superadmin pendiente.',
              ),
            if (commission!['calculation_fresh'] == false)
              const Text(
                'Cálculo pendiente de conciliación; se conserva cualquier monto previamente aprobado.',
              ),
          ],
          const Text(
            '— indica período no verificado o valor pendiente. Las lecturas no ejecutan recolección ni recalculan comisiones.',
          ),
          Text(
            'Mensual · $year',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          matrix(data['monthly'] as Map),
          Text(
            'Diario · ${period.text}',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          Text(
            'Última conciliación: ${data['observed_at'] ?? 'Sin fuente verificada'}',
          ),
          matrix(data['daily'] as Map),
          if ((data['cumulative'] as List).isNotEmpty) ...[
            const Text('Citas efectivas acumuladas · mes seleccionado'),
            SizedBox(
              height: 170,
              child: CustomPaint(
                painter: CountTrendPainter([
                  for (final point in data['cumulative'] as List)
                    (point['effective'] as num).toDouble(),
                ], Theme.of(context).colorScheme.primary),
              ),
            ),
          ],
          if (widget.management && alerts != null) ...[
            for (final stale in alerts!['stale_periods'] as List)
              Text(
                'Reconciliación pendiente: ${stale['start']} a ${stale['end']} · fuente modificada',
              ),
            ExpansionTile(
              title: Text(
                'Cambios después de maduración (${(alerts!['changes'] as List).length})',
              ),
              children: [
                for (final alert in alerts!['changes'] as List)
                  ListTile(
                    title: Text(
                      'Cita ${alert['appointment_id']} · ${alert['observed_at']}',
                    ),
                    subtitle: Text(
                      'Antes: ${changeLabel(alert['before'])}\nAhora: ${changeLabel(alert['after'])}\nReconocer conserva conflictos y decisiones financieras independientes.',
                    ),
                    trailing: TextButton(
                      onPressed: () => acknowledge(alert as Map),
                      child: const Text('Reconocer'),
                    ),
                  ),
              ],
            ),
          ],
          SwitchListTile(
            title: const Text('Mostrar solo citas con revisión pendiente'),
            value: onlyReview,
            onChanged: (value) => setState(() => onlyReview = value),
          ),
          Text('Detalle anual · ${detail.length} citas'),
          if (widget.management && detail.isNotEmpty)
            Align(
              alignment: Alignment.centerLeft,
              child: OutlinedButton(
                onPressed: () {
                  try {
                    downloadCsv(
                      'cgo-${widget.unit}-efectividad-$year.csv',
                      csvText(_detailColumns, [
                        for (final row in detail)
                          [for (final column in _detailColumns) row[column]],
                      ]),
                    );
                  } catch (_) {
                    setState(
                      () => message =
                          'La descarga requiere un navegador web compatible.',
                    );
                  }
                },
                child: const Text('Descargar detalle filtrado CSV'),
              ),
            ),
          if (detail.isNotEmpty)
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: PaginatedDataTable(
                columns: [
                  if (widget.management)
                    const DataColumn(label: Text('Revisión')),
                  for (final label in _detailColumns)
                    DataColumn(label: Text(label)),
                ],
                rowsPerPage: 10,
                source: _DetailRows(detail, widget.management ? review : null),
              ),
            ),
        ],
      ],
    );
  }
}

String commissionMoney(dynamic cents) =>
    cents is num ? 'S/ ${(cents / 100).toStringAsFixed(2)}' : 'Pendiente';

String changeLabel(dynamic row) => row == null
    ? 'Sin registro'
    : '${row['fecha_cita']} · ${row['persona_creditada']} · ${row['motivos']} · ${row['resultado_efectividad']}';

const _detailColumns = [
  'fecha_cita',
  'hora_cita',
  'appointment_number',
  'placa_normalizada',
  'motivos',
  'grupo_servicio',
  'agente',
  'persona_creditada',
  'resultado_efectividad',
  'fecha_visita',
  'confirmacion_presencia',
  'numeros_cotizacion',
  'numeros_orden',
];

class _DetailRows extends DataTableSource {
  final List<dynamic> rows;
  final Future<void> Function(Map)? review;
  _DetailRows(this.rows, this.review);
  @override
  DataRow? getRow(int index) {
    if (index >= rows.length) return null;
    final row = rows[index] as Map;
    return DataRow.byIndex(
      index: index,
      cells: [
        if (review != null)
          DataCell(
            TextButton(
              onPressed: () => review!(row),
              child: Text(
                row['requiere_revision_manual'] == true
                    ? 'Revisar pendiente'
                    : 'Revisar',
              ),
            ),
          ),
        for (final column in _detailColumns)
          DataCell(Text('${row[column] ?? '—'}')),
      ],
    );
  }

  @override
  bool get isRowCountApproximate => false;
  @override
  int get rowCount => rows.length;
  @override
  int get selectedRowCount => 0;
}

class CountTrendPainter extends CustomPainter {
  final List<double> values;
  final Color color;
  final String label;
  CountTrendPainter(this.values, this.color, {this.label = 'efectivas'});
  @override
  void paint(Canvas canvas, Size size) {
    if (values.isEmpty) return;
    final max = values.reduce((a, b) => a > b ? a : b);
    final path = Path();
    for (var i = 0; i < values.length; i++) {
      final x =
          16 +
          (size.width - 32) * i / (values.length > 1 ? values.length - 1 : 1);
      final y =
          size.height -
          24 -
          (size.height - 48) * values[i] / (max > 0 ? max : 1);
      if (i == 0) {
        path.moveTo(x, y);
      } else {
        path.lineTo(x, y);
      }
    }
    canvas.drawPath(
      path,
      Paint()
        ..color = color
        ..style = PaintingStyle.stroke
        ..strokeWidth = 3,
    );
    final text = TextPainter(
      text: TextSpan(
        text: '${values.last.toInt()} $label',
        style: TextStyle(color: color),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    text.paint(canvas, const Offset(16, 0));
  }

  @override
  bool shouldRepaint(covariant CountTrendPainter old) =>
      old.values != values || old.color != color;
}
