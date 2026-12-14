import 'package:flutter/material.dart';

import 'api.dart';

class NotificationRulesForm extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final bool superadmin;
  final int deviceRevision;
  const NotificationRulesForm({
    super.key,
    required this.api,
    required this.unit,
    required this.superadmin,
    this.deviceRevision = 0,
  });
  @override
  State<NotificationRulesForm> createState() => _NotificationRulesFormState();
}

class _NotificationRulesFormState extends State<NotificationRulesForm> {
  final weekdays = TextEditingController(text: '12:00, 19:05'),
      saturday = TextEditingController(text: '13:05');
  List<dynamic> recipients = [], rules = [];
  int? recipient;
  String event = 'operational_summary', message = '';
  bool enabled = false, busy = false;
  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void dispose() {
    weekdays.dispose();
    saturday.dispose();
    super.dispose();
  }

  @override
  void didUpdateWidget(covariant NotificationRulesForm old) {
    super.didUpdateWidget(old);
    if (old.deviceRevision != widget.deviceRevision) {
      load();
    }
  }

  Future<void> load() async {
    try {
      final data = await widget.api.call(
        'GET',
        'units/${widget.unit}/notification-rules',
      );
      if (mounted) {
        setState(() {
          recipients = data['recipients'] as List;
          rules = data['rules'] as List;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError
              ? e.message
              : 'No se pudo cargar la configuración.',
        );
      }
    }
  }

  void select() {
    final matches = rules.where(
      (r) => r['user_id'] == recipient && r['event'] == event,
    );
    final rule = matches.isEmpty ? null : matches.first;
    enabled = rule?['enabled'] == true;
    weekdays.text = ((rule?['weekday_times'] as List?) ?? ['12:00', '19:05'])
        .join(', ');
    saturday.text = ((rule?['saturday_times'] as List?) ?? ['13:05']).join(
      ', ',
    );
  }

  Future<void> save() async {
    if (recipient == null || busy) return;
    setState(() => busy = true);
    try {
      List<String> times(TextEditingController text) => text.text.trim().isEmpty
          ? []
          : text.text.split(',').map((v) => v.trim()).toList();
      await widget.api.call(
        'PUT',
        'units/${widget.unit}/notification-rules',
        data: {
          'user_id': recipient,
          'event': event,
          'enabled': enabled,
          'weekday_times': times(weekdays),
          'saturday_times': times(saturday),
        },
      );
      await load();
      if (mounted) {
        setState(
          () => message = 'Regla guardada. Solo reciben dispositivos con autorización propia vigente.',
        );
      }
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError
              ? e.message
              : 'No se pudo guardar la regla.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final technical =
        widget.superadmin &&
        recipients.any(
          (r) => r['id'] == recipient && r['role'] == 'superadmin',
        );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Divider(height: 40),
        Text(
          'Destinatarios y horarios',
          style: Theme.of(context).textTheme.titleLarge,
        ),
        DropdownButton<int>(
          value: recipient,
          isExpanded: true,
          hint: const Text('Seleccione destinatario'),
          items: [
            for (final user in recipients)
              DropdownMenuItem(
                value: user['id'] as int,
                child: Text(
                  '${user['username']} · ${user['opted_in_devices']} dispositivos autorizados',
                ),
              ),
          ],
          onChanged: busy
              ? null
              : (value) => setState(() {
                  recipient = value;
                  event = 'operational_summary';
                  select();
                }),
        ),
        DropdownButton<String>(
          value: event,
          items: [
            const DropdownMenuItem(
              value: 'operational_summary',
              child: Text('Resumen operativo agregado'),
            ),
            if (technical)
              const DropdownMenuItem(
                value: 'technical_alert',
                child: Text('Avisos técnicos · Superadmin'),
              ),
          ],
          onChanged: busy
              ? null
              : (value) {
                  if (value != null) {
                    setState(() {
                      event = value;
                      select();
                    });
                  }
                },
        ),
        SwitchListTile(
          title: const Text('Evento habilitado para el destinatario'),
          value: enabled,
          onChanged: busy || recipient == null
              ? null
              : (value) => setState(() => enabled = value),
        ),
        if (event == 'operational_summary') ...[
          TextField(
            controller: weekdays,
            decoration: const InputDecoration(
              labelText: 'Lunes a viernes · HH:MM separados por coma',
            ),
          ),
          TextField(
            controller: saturday,
            decoration: const InputDecoration(
              labelText: 'Sábado · HH:MM separados por coma',
            ),
          ),
          const Text(
            'Sin domingos ni feriados no laborables configurados. Sin datos individuales, comisiones ni mensajes personalizados.',
          ),
        ] else
          const Text(
            'Solo avisos técnicos breves. No incluye datos financieros ni individuales.',
          ),
        FilledButton(
          onPressed: busy || recipient == null ? null : save,
          child: const Text('Guardar regla explícitamente'),
        ),
        if (busy) const LinearProgressIndicator(),
        Text(message),
      ],
    );
  }
}
