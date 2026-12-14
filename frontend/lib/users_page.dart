import 'package:flutter/material.dart';

import 'api.dart';

class UsersPage extends StatefulWidget {
  final CgoApi api;
  final List<String> units;
  final bool superadmin;
  final int currentUser;
  final Future<void> Function() onSessionRevoked;
  const UsersPage({
    super.key,
    required this.api,
    required this.units,
    required this.superadmin,
    required this.currentUser,
    required this.onSessionRevoked,
  });
  @override
  State<UsersPage> createState() => _UsersPageState();
}

class _UsersPageState extends State<UsersPage> {
  final username = TextEditingController(),
      password = TextEditingController(),
      reason = TextEditingController();
  List<dynamic> users = [], agents = [];
  Set<String> units = {};
  int? selected, agent;
  String role = 'viewer', message = '';
  bool active = true, busy = false;
  @override
  void initState() {
    super.initState();
    units = {widget.units.first};
    load();
  }

  @override
  void dispose() {
    username.dispose();
    password.dispose();
    reason.dispose();
    super.dispose();
  }

  Future<void> load() async {
    try {
      final result = await widget.api.call('GET', 'users');
      final found = <int, dynamic>{};
      for (final unit in widget.units) {
        final data = await widget.api.call('GET', 'units/$unit/agents');
        for (final a in data['agents'] as List) {
          found[a['id'] as int] = a;
        }
      }
      if (mounted) {
        setState(() {
          users = result['users'] as List;
          agents = found.values.toList();
        });
      }
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError
              ? e.message
              : 'No se pudieron cargar los usuarios.',
        );
      }
    }
  }

  void choose(int? id) {
    final user = id == null ? null : users.firstWhere((row) => row['id'] == id);
    setState(() {
      selected = id;
      username.text = user?['username'] ?? '';
      password.clear();
      reason.clear();
      role = user?['role'] ?? 'viewer';
      agent = user?['agent_id'] as int?;
      active = user?['active'] ?? true;
      units = user == null
          ? {widget.units.first}
          : Set<String>.from(user['units'] as List);
      message = '';
    });
  }

  Future<void> save({bool reset = false}) async {
    if (busy) return;
    setState(() => busy = true);
    try {
      if (reset) {
        if (selected == null) {
          throw const ApiError(422, 'Seleccione un usuario.');
        }
        await widget.api.call(
          'POST',
          'users/$selected/reset-password',
          data: {'password': password.text},
        );
      } else if (selected == null) {
        await widget.api.call(
          'POST',
          'users',
          data: {
            'username': username.text.trim(),
            'password': password.text,
            'role': role,
            'units': units.toList(),
            'agent_id': agent,
          },
        );
      } else {
        await widget.api.call(
          'PUT',
          'users/$selected/access',
          data: {
            'role': role,
            'units': units.toList(),
            'agent_id': agent,
            'active': active,
            'reason': reason.text.trim(),
          },
        );
      }
      password.clear();
      if (selected == widget.currentUser) {
        await widget.onSessionRevoked();
        return;
      }
      await load();
      if (mounted) {
        setState(
          () => message = reset
              ? 'Contraseña temporal cambiada; ingreso y cambio obligatorio requeridos.'
              : 'Usuario guardado. Los cambios de acceso revocan sus sesiones anteriores.',
        );
      }
    } catch (e) {
      if (mounted) {
        setState(
          () => message = e is ApiError
              ? e.message
              : 'No se pudo guardar el usuario.',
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
        'Administración de usuarios',
        style: Theme.of(context).textTheme.headlineSmall,
      ),
      DropdownButton<int>(
        value: selected ?? 0,
        isExpanded: true,
        items: [
          const DropdownMenuItem(value: 0, child: Text('Crear usuario')),
          for (final user in users)
            DropdownMenuItem(
              value: user['id'] as int,
              child: Text(
                '${user['username']} · ${user['role']} · ${user['active'] == true ? 'Activo' : 'Inactivo'}',
              ),
            ),
        ],
        onChanged: busy ? null : (id) => choose(id == 0 ? null : id),
      ),
      TextField(
        controller: username,
        enabled: selected == null && !busy,
        decoration: const InputDecoration(labelText: 'Usuario'),
      ),
      DropdownButton<String>(
        value: role,
        items: [
          for (final value
              in widget.superadmin
                  ? ['superadmin', 'admin', 'supervisor', 'viewer']
                  : ['supervisor', 'viewer'])
            DropdownMenuItem(value: value, child: Text(value)),
        ],
        onChanged: busy
            ? null
            : (value) {
                if (value != null) setState(() => role = value);
              },
      ),
      Wrap(
        children: [
          for (final unit in widget.units)
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Checkbox(
                  value: units.contains(unit),
                  onChanged: busy
                      ? null
                      : (enabled) => setState(() {
                          if (enabled == true) {
                            units.add(unit);
                          } else {
                            units.remove(unit);
                          }
                        }),
                ),
                Text(unit),
              ],
            ),
        ],
      ),
      DropdownButton<int>(
        value: agent ?? 0,
        isExpanded: true,
        items: [
          const DropdownMenuItem(value: 0, child: Text('Sin agente vinculado')),
          if (agent != null && !agents.any((a) => a['id'] == agent))
            DropdownMenuItem(
              value: agent,
              child: Text('Agente histórico $agent'),
            ),
          for (final a in agents)
            DropdownMenuItem(
              value: a['id'] as int,
              child: Text('${a['display_name']}'),
            ),
        ],
        onChanged: busy
            ? null
            : (value) => setState(() => agent = value == 0 ? null : value),
      ),
      const Text(
        'Viewer requiere un agente autorizado. El servidor valida unidades y permisos.',
      ),
      if (selected != null)
        SwitchListTile(
          title: const Text('Usuario activo'),
          value: active,
          onChanged: busy ? null : (value) => setState(() => active = value),
        ),
      if (selected != null)
        TextField(
          controller: reason,
          maxLength: 500,
          decoration: const InputDecoration(
            labelText: 'Motivo del cambio de acceso',
          ),
        ),
      TextField(
        controller: password,
        obscureText: true,
        enableSuggestions: false,
        autocorrect: false,
        maxLength: 256,
        decoration: const InputDecoration(
          labelText: 'Contraseña temporal (12–256 caracteres)',
        ),
      ),
      Wrap(
        spacing: 12,
        children: [
          FilledButton(
            onPressed: busy ? null : () => save(),
            child: Text(selected == null ? 'Crear usuario' : 'Guardar acceso'),
          ),
          if (selected != null)
            OutlinedButton(
              onPressed: busy ? null : () => save(reset: true),
              child: const Text('Restablecer contraseña temporal'),
            ),
        ],
      ),
      if (busy) const LinearProgressIndicator(),
      Text(message),
    ],
  );
}
