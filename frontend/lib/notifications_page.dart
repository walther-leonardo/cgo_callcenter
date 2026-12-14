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
  int deviceRevision = 0;
  String message = '';
  Future<void> localTest() async {
    setState(() => busy = true);
    try {
      await testLocalPush();
      if (mounted) {
        setState(
          () => message = 'Aviso local creado. Revise también el Centro de notificaciones de Windows. Esta prueba no comprueba la entrega por Internet.',
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => message = 'No se pudo crear el aviso local. Revise el permiso y habilite este dispositivo.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> inspectBrowser() async {
    setState(() => busy = true);
    try {
      final status = jsonDecode(await pushStatus()) as Map;
      final permission = switch (status['permission']) {
        'granted' => 'permitido',
        'denied' => 'bloqueado',
        'default' => 'sin decidir',
        _ => 'no compatible',
      };
      if (mounted) {
        setState(
          () => message =
              'Permiso: $permission · dispositivo registrado: ${status['subscribed'] == true ? 'Sí' : 'No'} · avisos activos en el navegador: ${status['displayed'] ?? 'desconocido'}. '
              'Si no aparecen, revise las notificaciones de Chrome y No molestar en Windows.',
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => message = 'No se pudo leer el estado local del navegador.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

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
        setState(() {
          deviceRevision++;
          message = enabled
              ? 'Dispositivo habilitado para $requestedUnit. Un administrador configura los eventos y horarios.'
              : 'Notificaciones desactivadas en este dispositivo para todas las unidades.';
        });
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
          OutlinedButton(
            onPressed: busy ? null : inspectBrowser,
            child: const Text('Consultar estado del navegador'),
          ),
          OutlinedButton(
            onPressed: busy ? null : localTest,
            child: const Text('Probar aviso local'),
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
          deviceRevision: deviceRevision,
        ),
    ],
  );
}
