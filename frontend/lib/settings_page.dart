import 'package:flutter/material.dart';

import 'api.dart';

class SettingsPage extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final bool superadmin;
  const SettingsPage({
    super.key,
    required this.api,
    required this.unit,
    required this.superadmin,
  });
  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  final fields = <String, TextEditingController>{};
  final reason = TextEditingController();
  String message = '';
  bool busy = true;
  bool historyEnabled = false;
  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void didUpdateWidget(covariant SettingsPage old) {
    super.didUpdateWidget(old);
    if (old.unit != widget.unit) {
      for (final field in fields.values) {
        field.dispose();
      }
      fields.clear();
      busy = true;
      load();
    }
  }

  @override
  void dispose() {
    for (final field in fields.values) {
      field.dispose();
    }
    reason.dispose();
    super.dispose();
  }

  Future<void> load() async {
    final unit = widget.unit;
    try {
      final result = await widget.api.call('GET', 'units/$unit/settings');
      if (!mounted || unit != widget.unit) return;
      final polling = result['polling']['value'] as Map;
      final retention = result['retention']['value'] as Map;
      final schedule = result['appointment_schedule']['value'] as Map;
      final cloud = result['cloudtalk_schedule']?['value'] as Map? ?? schedule;
      final history = result['historical_schedule']?['value'] as Map? ?? {};
      historyEnabled = history['enabled'] == true;
      fields['history_start'] = TextEditingController(
        text: '${history['start_date'] ?? '2026-01-01'}',
      );
      fields['history_times'] = TextEditingController(
        text: ((history['current_times'] as List?) ?? ['12:00', '19:00']).join(
          ', ',
        ),
      );
      fields['history_previous'] = TextEditingController(
        text: '${history['previous_time'] ?? '03:00'}',
      );
      for (final key in ['operational', 'cloudtalk', 'tv', 'effectiveness']) {
        fields[key] = TextEditingController(text: '${polling[key]}');
      }
      fields['days'] = TextEditingController(
        text: '${retention['operational_days']}',
      );
      for (final day in ['weekdays', 'saturday']) {
        for (final key in ['start', 'intensive', 'end']) {
          fields['$day.$key'] = TextEditingController(
            text: '${schedule[day][key]}',
          );
        }
      }
      for (final key in ['normal_minutes', 'intensive_minutes']) {
        fields[key] = TextEditingController(text: '${schedule[key]}');
        fields['cloud.$key'] = TextEditingController(text: '${cloud[key]}');
      }
      for (final day in ['weekdays', 'saturday']) {
        for (final key in ['start', 'intensive', 'end']) {
          fields['cloud.$day.$key'] = TextEditingController(
            text: '${cloud[day][key]}',
          );
        }
      }
      setState(() {
        busy = false;
        message = '';
      });
    } catch (_) {
      if (mounted) {
        setState(() {
          busy = false;
          message = 'No se pudo cargar la configuración.';
        });
      }
    }
  }

  Future<void> save(String name) async {
    if (reason.text.trim().isEmpty) {
      setState(() => message = 'Indique el motivo del cambio.');
      return;
    }
    try {
      Map<String, dynamic> value;
      if (name == 'polling') {
        value = {
          for (final key in ['operational', 'cloudtalk', 'tv', 'effectiveness'])
            key: int.parse(fields[key]!.text),
        };
      } else if (name == 'retention') {
        value = {'operational_days': int.parse(fields['days']!.text)};
      } else if (name == 'historical_schedule') {
        value = {
          'enabled': historyEnabled,
          'start_date': fields['history_start']!.text.trim(),
          'current_times': fields['history_times']!.text
              .split(',')
              .map((v) => v.trim())
              .toList(),
          'previous_time': fields['history_previous']!.text.trim(),
        };
      } else {
        final prefix = name == 'cloudtalk_schedule' ? 'cloud.' : '';
        value = {
          'timezone': 'America/Lima',
          'sunday_enabled': false,
          for (final day in ['weekdays', 'saturday'])
            day: {
              for (final key in ['start', 'intensive', 'end'])
                key: fields['$prefix$day.$key']!.text,
            },
          for (final key in ['normal_minutes', 'intensive_minutes'])
            key: int.parse(fields['$prefix$key']!.text),
        };
      }
      await widget.api.call(
        'PUT',
        'units/${widget.unit}/settings/$name',
        data: {'value': value, 'reason': reason.text.trim()},
      );
      if (mounted) {
        setState(() => message = 'Configuración guardada y registrada.');
      }
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError
              ? e.message
              : 'Revise los valores ingresados.',
        );
      }
    }
  }

  Widget field(String key, String label) => SizedBox(
    width: 240,
    child: TextField(
      controller: fields[key],
      decoration: InputDecoration(labelText: label),
    ),
  );
  @override
  Widget build(BuildContext context) => busy
      ? const Center(child: CircularProgressIndicator())
      : ListView(
          padding: const EdgeInsets.all(24),
          children: [
            const Text(
              'Configuración de la unidad',
              style: TextStyle(fontSize: 26),
            ),
            if (fields.isEmpty)
              Text(message)
            else ...[
              TextField(
                controller: reason,
                decoration: const InputDecoration(
                  labelText: 'Motivo del cambio (obligatorio)',
                ),
              ),
              const SizedBox(height: 24),
              const Text('Actualización de pantalla · segundos'),
              Wrap(
                spacing: 16,
                runSpacing: 12,
                children: [
                  field('operational', 'Operación'),
                  field('cloudtalk', 'CloudTalk'),
                  field('tv', 'Pantalla TV'),
                  field('effectiveness', 'Efectividad y comisiones'),
                ],
              ),
              Align(
                alignment: Alignment.centerLeft,
                child: FilledButton(
                  onPressed: () => save('polling'),
                  child: const Text('Guardar frecuencias'),
                ),
              ),
              const SizedBox(height: 24),
              field('days', 'Retención operativa · días'),
              Align(
                alignment: Alignment.centerLeft,
                child: FilledButton(
                  onPressed: () => save('retention'),
                  child: const Text('Guardar retención'),
                ),
              ),
              if (widget.superadmin) ...[
                const SizedBox(height: 24),
                const Text('Conciliación histórica · hora de Lima'),
                SwitchListTile(
                  title: const Text('Habilitar conciliación de esta unidad'),
                  value: historyEnabled,
                  onChanged: (value) => setState(() => historyEnabled = value),
                ),
                const Text(
                  'Requiere fuentes y sedes verificadas. Inicializa por mes; los períodos antiguos se revisan a pedido.',
                ),
                Wrap(
                  spacing: 16,
                  children: [
                    field('history_start', 'Inicio (AAAA-MM-01)'),
                    field(
                      'history_times',
                      'Mes actual · HH:MM separados por coma',
                    ),
                    field('history_previous', 'Mes anterior · HH:MM'),
                  ],
                ),
                Align(
                  alignment: Alignment.centerLeft,
                  child: FilledButton(
                    onPressed: () => save('historical_schedule'),
                    child: const Text('Guardar conciliación'),
                  ),
                ),
                const SizedBox(height: 24),
                const Text('Recolección de citas · hora de Lima'),
                for (final day in ['weekdays', 'saturday']) ...[
                  Text(day == 'weekdays' ? 'Lunes a viernes' : 'Sábado'),
                  Wrap(
                    spacing: 16,
                    children: [
                      field('$day.start', 'Inicio (HH:MM)'),
                      field('$day.intensive', 'Inicio intensivo (HH:MM)'),
                      field('$day.end', 'Fin (HH:MM)'),
                    ],
                  ),
                ],
                Wrap(
                  spacing: 16,
                  children: [
                    field('normal_minutes', 'Intervalo normal · min'),
                    field('intensive_minutes', 'Intervalo intensivo · min'),
                  ],
                ),
                Align(
                  alignment: Alignment.centerLeft,
                  child: FilledButton(
                    onPressed: () => save('appointment_schedule'),
                    child: const Text('Guardar horario'),
                  ),
                ),
                const SizedBox(height: 24),
                const Text('Recolección CloudTalk · horario independiente'),
                for (final day in ['weekdays', 'saturday']) ...[
                  Text(day == 'weekdays' ? 'Lunes a viernes' : 'Sábado'),
                  Wrap(
                    spacing: 16,
                    children: [
                      field('cloud.$day.start', 'Inicio (HH:MM)'),
                      field('cloud.$day.intensive', 'Inicio intensivo (HH:MM)'),
                      field('cloud.$day.end', 'Fin (HH:MM)'),
                    ],
                  ),
                ],
                Wrap(
                  spacing: 16,
                  children: [
                    field('cloud.normal_minutes', 'Intervalo normal · min'),
                    field(
                      'cloud.intensive_minutes',
                      'Intervalo intensivo · min',
                    ),
                  ],
                ),
                Align(
                  alignment: Alignment.centerLeft,
                  child: FilledButton(
                    onPressed: () => save('cloudtalk_schedule'),
                    child: const Text('Guardar horario CloudTalk'),
                  ),
                ),
              ],
              const SizedBox(height: 16),
              Text(message),
            ],
          ],
        );
}
