import 'dart:async';

import 'package:flutter/material.dart';

import 'api.dart';
import 'web_actions.dart';

class CloudTalkPage extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final bool management;
  const CloudTalkPage({
    super.key,
    required this.api,
    required this.unit,
    required this.management,
  });
  @override
  State<CloudTalkPage> createState() => _CloudTalkPageState();
}

class _CloudTalkPageState extends State<CloudTalkPage> {
  String date = DateTime.now()
          .toUtc()
          .subtract(const Duration(hours: 5))
          .toIso8601String()
          .substring(0, 10),
      signature = '',
      error = '';
  Map<String, dynamic>? data;
  bool busy = false;
  Timer? timer;
  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void dispose() {
    timer?.cancel();
    super.dispose();
  }

  Future<void> load({bool force = false}) async {
    if (busy) return;
    final selected = date;
    busy = true;
    try {
      final prefs = await widget.api.call(
        'GET',
        'units/${widget.unit}/preferences',
      );
      if (!mounted) return;
      final seconds = (prefs['polling'] as Map?)?['cloudtalk'] as int? ?? 60;
      timer?.cancel();
      timer = Timer.periodic(Duration(seconds: seconds), (_) => load());
      final version = await widget.api.call(
        'GET',
        'units/${widget.unit}/cloudtalk/version?date=$selected',
      );
      final key =
          '${version['version']}:${version['state']}:${version['observed_at']}:${version['freshness']}';
      if (!force && key == signature && data != null) {
        if (mounted) setState(() => error = '');
        return;
      }
      final payload = await widget.api.call(
        'GET',
        'units/${widget.unit}/cloudtalk${widget.management ? '/agents' : ''}?date=$selected',
      );
      if (mounted && selected == date) {
        setState(() {
          data = payload;
          signature = key;
          error = '';
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => error =
              'No se pudo actualizar. Se conserva la última lectura válida.',
        );
      }
    } finally {
      busy = false;
      if (mounted && selected != date) unawaited(load(force: true));
    }
  }

  @override
  Widget build(BuildContext context) {
    final summary = data?['summary'] as Map?;
    final labels = {
      'entrantes_atendidas': 'Entrantes atendidas',
      'salientes_realizadas': 'Salientes realizadas',
      'salientes_conectadas': 'Salientes conectadas',
      'salientes_no_conectadas': 'Salientes no conectadas',
      'duracion_segundos': 'Duración conectada (segundos)',
    };
    final columns = data?['columns'] as List? ?? [],
        rows = data?['rows'] as List? ?? [];
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text(
          'CloudTalk · ${widget.unit}',
          style: Theme.of(context).textTheme.headlineSmall,
        ),
        Align(
          alignment: Alignment.centerLeft,
          child: OutlinedButton(
            onPressed: () async {
              final selected = await showDatePicker(
                context: context,
                initialDate: DateTime.parse(date),
                firstDate: DateTime(2026),
                lastDate: DateTime(2035),
              );
              if (selected != null) {
                setState(() {
                  date = selected.toIso8601String().substring(0, 10);
                  data = null;
                  signature = '';
                });
                await load(force: true);
              }
            },
            child: Text(date),
          ),
        ),
        Text('Última lectura válida: ${data?['observed_at'] ?? 'Sin datos'}'),
        Text('Estado de fuente: ${data?['state'] ?? 'Sin datos'}'),
        if (data?['attribution_complete'] == false)
          const Text(
            'Hay identificadores pendientes de revisión. La ausencia de atribución no equivale a cero llamadas.',
          ),
        if (error.isNotEmpty) Text(error),
        Wrap(
          spacing: 12,
          runSpacing: 12,
          children: labels.entries
              .map(
                (entry) => SizedBox(
                  width: 220,
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        children: [
                          Text(entry.value),
                          Text(
                            '${summary?[entry.key] ?? '—'}',
                            style: Theme.of(context).textTheme.headlineMedium,
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              )
              .toList(),
        ),
        if (widget.management && columns.isNotEmpty)
          Align(
            alignment: Alignment.centerLeft,
            child: OutlinedButton(
              onPressed: () {
                try {
                  downloadCsv(
                    'cgo-${widget.unit}-cloudtalk-$date.csv',
                    csvText(columns, rows),
                  );
                } catch (_) {
                  setState(
                    () => error =
                        'La descarga requiere un navegador web compatible.',
                  );
                }
              },
              child: const Text('Descargar tabla CSV'),
            ),
          ),
        if (widget.management && columns.isNotEmpty)
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: DataTable(
              columns: columns
                  .map(
                    (c) => DataColumn(
                      label: Text(
                        labels[c] ?? (c == 'agente' ? 'Agente' : '$c'),
                      ),
                    ),
                  )
                  .toList(),
              rows: rows
                  .map(
                    (r) => DataRow(
                      cells: (r as List)
                          .map((v) => DataCell(Text('$v')))
                          .toList(),
                    ),
                  )
                  .toList(),
            ),
          ),
      ],
    );
  }
}
