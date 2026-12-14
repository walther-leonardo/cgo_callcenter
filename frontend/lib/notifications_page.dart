import 'dart:convert';

import 'package:flutter/material.dart';

import 'api.dart';
import 'push_browser.dart';
import 'notification_rules_form.dart';

class NotificationsPage extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final bool management, superadmin;
  const NotificationsPage({
    super.key,
    required this.api,
    required this.unit,
    this.management = false,
    this.superadmin = false,
  });
  @override
  State<NotificationsPage> createState() => _NotificationsPageState();
}

class _NotificationsPageState extends State<NotificationsPage> {
  bool busy = false;
  String message = '';
  Future<void> change(bool enabled) async {
    setState(() {
      busy = true;
      message = '';
    });
    final requestedUnit = widget.unit;
    try {
      if (enabled) {
        if (!await requestPushPermission()) {
          throw const ApiError(
            422,
            'Permita notificaciones en un navegador compatible con HTTPS. En iPhone/iPad, abra la PWA instalada.',
          );
        }
        final key = await widget.api.call('GET', 'push/public-key');
        if (key['available'] != true) {
          throw const ApiError(
            422,
            'Web Push pendiente de configuración por Superadmin.',
          );
        }
        final subscription =
            jsonDecode(await subscribePush(key['public_key'] as String)) as Map;
        await widget.api.call(
          'POST',
          'units/$requestedUnit/push-subscriptions',
          data: {
            'endpoint': subscription['endpoint'],
            'p256dh': subscription['keys']['p256dh'],
            'auth': subscription['keys']['auth'],
          },
        );
      } else {
        final endpoint = await currentPushEndpoint();
        try {
          if (endpoint.isNotEmpty) {
            await widget.api.call(
              'DELETE',
              'push-subscriptions',
              data: {'endpoint': endpoint},
            );
          }
        } finally {
          await disablePush();
        }
      }
      if (mounted) {
        setState(
          () => message = enabled
              ? 'Dispositivo habilitado para $requestedUnit. Un administrador configura los eventos y horarios.'
              : 'Notificaciones desactivadas en este dispositivo para todas las unidades.',
        );
      }
    } catch (error) {
      if (mounted) {
        setState(
          () => message = error is ApiError
              ? error.message
              : 'No se pudo actualizar el permiso del navegador.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(24),
    children: [
      Text(
        'Notificaciones · ${widget.unit}',
        style: Theme.of(context).textTheme.headlineSmall,
      ),
      const Text(
        'Resúmenes operativos agregados. No incluyen datos individuales ni comisiones. La autorización del navegador y la activación del evento son independientes.',
      ),
      const SizedBox(height: 16),
      Wrap(
        spacing: 12,
        runSpacing: 12,
        children: [
          FilledButton(
            onPressed: busy ? null : () => change(true),
            child: const Text('Habilitar este dispositivo'),
          ),
          OutlinedButton(
            onPressed: busy ? null : () => change(false),
            child: const Text('Desactivar en este dispositivo'),
          ),
        ],
      ),
      if (busy) const LinearProgressIndicator(),
      if (message.isNotEmpty)
        Padding(padding: const EdgeInsets.only(top: 16), child: Text(message)),
      if (widget.management)
        NotificationRulesForm(
          key: ValueKey(widget.unit),
          api: widget.api,
          unit: widget.unit,
          superadmin: widget.superadmin,
        ),
    ],
  );
}
