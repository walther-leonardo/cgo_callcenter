import 'package:flutter/material.dart';

import 'api.dart';

class MaintenancePage extends StatefulWidget {
  final CgoApi api;
  final String unit;
  const MaintenancePage({super.key, required this.api, required this.unit});
  @override
  State<MaintenancePage> createState() => _MaintenancePageState();
}

class _MaintenancePageState extends State<MaintenancePage> {
  final backupDays = TextEditingController(),
      retries = TextEditingController(),
      delay = TextEditingController(),
      reason = TextEditingController(),
      label = TextEditingController(),
      lifetime = TextEditingController(text: '90');
  List<dynamic> jobs = [], alerts = [], sources = [], devices = [];
  String message = '', credential = '';
  bool busy = false;
  @override
  void initState() {
    super.initState();
    load();
  }

  @override
  void dispose() {
    for (final c in [backupDays, retries, delay, reason, label, lifetime]) {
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
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError
              ? e.message
              : 'No se pudo completar la solicitud.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> load() => action(() async {
    final data = await Future.wait([
      widget.api.call('GET', 'shared-settings/backup'),
      widget.api.call('GET', 'units/${widget.unit}/settings'),
      widget.api.call('GET', 'units/${widget.unit}/jobs'),
      widget.api.call('GET', 'units/${widget.unit}/integration-alerts'),
      widget.api.call('GET', 'units/${widget.unit}/integrations'),
      widget.api.call('GET', 'tv/devices'),
    ]);
    if (mounted) {
      setState(() {
        backupDays.text = '${data[0]['value']['retention_days']}';
        retries.text = '${data[1]['recovery']['value']['retries']}';
        delay.text = '${data[1]['recovery']['value']['delay_seconds']}';
        jobs = data[2]['jobs'] as List;
        alerts = data[3]['alerts'] as List;
        sources = data[4]['sources'] as List;
        devices = data[5]['devices'] as List;
      });
    }
  });
  Future<void> save(bool backup) => action(() async {
    await widget.api.call(
      'PUT',
      backup
          ? 'shared-settings/backup'
          : 'units/${widget.unit}/settings/recovery',
      data: {
        'value': backup
            ? {'retention_days': int.parse(backupDays.text)}
            : {
                'retries': int.parse(retries.text),
                'delay_seconds': int.parse(delay.text),
              },
        'reason': reason.text,
      },
    );
    if (mounted) {
      setState(
        () => message = 'Configuración auditada. Se aplica en la próxima ejecución programada.',
      );
    }
  });
  Future<void> provision() => action(() async {
    final data = await widget.api.call(
      'POST',
      'tv/devices',
      data: {
        'label': label.text,
        'unit': widget.unit,
        'lifetime_days': int.parse(lifetime.text),
      },
    );
    if (mounted) {
      setState(() {
        credential = data['device_token'] as String;
        message =
            'Credencial de TV para ${widget.unit}, mostrada una sola vez. Ingrésela en el dispositivo; vence ${data['expires_at']}.';
      });
    }
  });
  Future<void> revoke(int id) => action(() async {
    await widget.api.call('DELETE', 'tv/devices/$id');
    final data = await widget.api.call('GET', 'tv/devices');
    if (mounted) {
      setState(() {
        devices = data['devices'] as List;
        message = 'Credencial revocada.';
        credential = '';
      });
    }
  });
  Widget field(TextEditingController c, String label) => TextField(
    controller: c,
    decoration: InputDecoration(labelText: label),
  );
  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(24),
    children: [
      Text(
        'Integraciones y mantenimiento · ${widget.unit}',
        style: Theme.of(context).textTheme.headlineSmall,
      ),
      const Text(
        'Monitoreo de solo lectura. La ejecución y recuperación manual de procesos se realizan en el equipo anfitrión.',
      ),
      Align(
        alignment: Alignment.centerLeft,
        child: OutlinedButton(
          onPressed: busy ? null : load,
          child: const Text('Consultar estado y configuración'),
        ),
      ),
      for (final source in sources)
        ListTile(
          title: Text('${source['source']} · ${source['state']}'),
          subtitle: Text(
            'Último éxito: ${source['last_success_at'] ?? 'Sin datos'} · Último intento: ${source['last_attempt_at'] ?? '—'}\nDiagnóstico: ${source['error_code'] ?? '—'}',
          ),
        ),
      for (final job in jobs)
        ListTile(
          title: Text('${job['source']} · ${job['state']}'),
          subtitle: Text(
            'Éxito: ${job['last_success_at'] ?? '—'} · Próxima: ${job['next_scheduled_at'] ?? '—'}\nReintentos: ${job['retries']} · ${job['error_code'] ?? 'Sin error'}',
          ),
        ),
      for (final alert in alerts)
        ListTile(
          leading: Icon(
            alert['resolved_at'] == null
                ? Icons.warning_amber
                : Icons.check_circle_outline,
          ),
          title: Text('${alert['source']} · ${alert['error_code']}'),
          subtitle: Text(
            'Detectado: ${alert['occurred_at']} · Resuelto: ${alert['resolved_at'] ?? 'Pendiente'}',
          ),
        ),
      const Divider(height: 40),
      field(reason, 'Motivo obligatorio para cambios'),
      field(backupDays, 'Retención de copias locales de las tres bases · días'),
      Align(
        alignment: Alignment.centerLeft,
        child: FilledButton(
          onPressed: busy ? null : () => save(true),
          child: const Text('Guardar retención de copias'),
        ),
      ),
      field(retries, 'Reintentos después del primer fallo recuperable'),
      field(delay, 'Espera entre reintentos · segundos'),
      Align(
        alignment: Alignment.centerLeft,
        child: FilledButton(
          onPressed: busy ? null : () => save(false),
          child: const Text('Guardar recuperación de esta unidad'),
        ),
      ),
      const Divider(height: 40),
      Text('Dispositivos TV', style: Theme.of(context).textTheme.titleLarge),
      field(label, 'Nombre del dispositivo'),
      field(lifetime, 'Vigencia · días'),
      Align(
        alignment: Alignment.centerLeft,
        child: FilledButton(
          onPressed: busy ? null : provision,
          child: const Text('Autorizar TV para esta unidad'),
        ),
      ),
      if (credential.isNotEmpty) SelectableText(credential),
      for (final device in devices)
        ListTile(
          title: Text('${device['label']} · ${device['unit']}'),
          subtitle: Text(
            device['revoked_at'] == null
                ? 'Vence: ${device['expires_at']}'
                : 'Revocado',
          ),
          trailing: device['revoked_at'] == null
              ? TextButton(
                  onPressed: busy ? null : () => revoke(device['id'] as int),
                  child: const Text('Revocar'),
                )
              : null,
        ),
      if (busy) const LinearProgressIndicator(),
      if (message.isNotEmpty) Text(message),
    ],
  );
}
