import 'package:flutter/material.dart';

import 'api.dart';

class ReductionsHistory extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final int? agentId;
  const ReductionsHistory({
    super.key,
    required this.api,
    required this.unit,
    this.agentId,
  });
  @override
  State<ReductionsHistory> createState() => _ReductionsHistoryState();
}

class _ReductionsHistoryState extends State<ReductionsHistory> {
  late final Future<Map<String, dynamic>> data = widget.api.call(
    'GET',
    'units/${widget.unit}/reductions${widget.agentId == null ? '' : '?agent_id=${widget.agentId}'}',
  );
  @override
  Widget build(BuildContext context) => FutureBuilder<Map<String, dynamic>>(
    future: data,
    builder: (context, snapshot) {
      if (snapshot.hasError) {
        return const Text('No se pudo consultar el historial de reducciones.');
      }
      if (!snapshot.hasData) return const LinearProgressIndicator();
      final rows = snapshot.data!['reductions'] as List;
      final replaced = rows
          .map((r) => r['supersedes_id'])
          .where((id) => id != null)
          .toSet();
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Divider(height: 32),
          Text(
            'Historial de reducciones',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          if (rows.isEmpty)
            const Text('Sin reducciones registradas para la selección.'),
          for (final row in rows)
            ExpansionTile(
              title: Text(
                'Versión ${row['id']} · ${replaced.contains(row['id']) ? 'Reemplazada' : 'Vigente'} · ${(row['fraction_exact'] as List).join('/')}',
              ),
              subtitle: Text(
                '${row['from_date']} → ${row['to_date']} · ${row['agent_id'] == null ? 'Toda la unidad' : 'Agente ${row['agent_id']}'}\n${row['reason']}',
              ),
              children: [
                if (row['capacity_basis'] is List)
                  for (final day in row['capacity_basis'] as List)
                    Padding(
                      padding: const EdgeInsets.all(8),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Referencia conservada de ${day['date']} · sugerencia ${day['suggested_fraction_exact'] == null ? 'manual' : (day['suggested_fraction_exact'] as List).join('/')}',
                          ),
                          for (final workshop in day['workshops'] as List)
                            Text(
                              '${workshop['name']}: normal ${workshop['normal'] ?? 'sin definir'}, restringida ${workshop['restricted'] ?? 'sin definir'}',
                            ),
                        ],
                      ),
                    ),
              ],
            ),
        ],
      );
    },
  );
}
