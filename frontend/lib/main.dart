import 'dart:async';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'settings_page.dart';
import 'targets_page.dart';
import 'notifications_page.dart';
import 'commission_admin_page.dart';
import 'cloudtalk_page.dart';
import 'maintenance_page.dart';
import 'masters_page.dart';
import 'push_browser.dart';
import 'effectiveness_page.dart';
import 'users_page.dart';
import 'web_actions.dart';

void main() => runApp(const CgoApp());
DateTime limaNow() => DateTime.now().toUtc().subtract(const Duration(hours: 5));
String isoDay(DateTime day) =>
    '${day.year}-${day.month.toString().padLeft(2, '0')}-${day.day.toString().padLeft(2, '0')}';
String money(dynamic cents) => cents == null
    ? 'Pendiente de configuración o revisión'
    : 'S/ ${(cents / 100).toStringAsFixed(2)}';
String freshnessLabel(dynamic state) =>
    const {
      'actualizado': 'Actualizado',
      'desactualizado': 'Desactualizado',
      'sin_datos': 'Sin datos',
      'fuera_de_horario': 'Fuera de horario',
    }[state] ??
    'Sin datos';

class CgoApp extends StatefulWidget {
  final CgoApi? api;
  const CgoApp({super.key, this.api});
  @override
  State<CgoApp> createState() => _CgoAppState();
}

class _CgoAppState extends State<CgoApp> {
  late final CgoApi api = widget.api ?? CgoApi();
  final preferences = SharedPreferencesAsync();
  bool dark = false, firstChange = false;
  Map<String, dynamic>? profile;
  String? tvToken;
  String tvUnit = 'autos';
  @override
  void initState() {
    super.initState();
    unawaited(restore());
  }

  Future<void> restore() async {
    final theme = await preferences.getBool('dark') ?? false;
    final token = await preferences.getString('tv_token');
    final unit = await preferences.getString('tv_unit') ?? 'autos';
    if (mounted) {
      setState(() {
        dark = theme;
        tvToken = token;
        tvUnit = unit;
      });
    }
  }

  Future<void> signOut() async {
    if (api.token != null) {
      try {
        final endpoint = await currentPushEndpoint();
        if (endpoint.isNotEmpty) {
          await api.call(
            'DELETE',
            'push-subscriptions',
            data: {'endpoint': endpoint},
          );
        }
        await disablePush();
      } catch (_) {
        /* Logout still revokes the human session if the host is offline. */
      } finally {
        try {
          await disablePush();
        } catch (_) {}
      }
      try {
        await api.call('POST', 'auth/logout');
      } catch (_) {}
    }
    api.token = null;
    await preferences.remove('tv_token');
    if (mounted) {
      setState(() {
        profile = null;
        firstChange = false;
        tvToken = null;
      });
    }
  }

  Future<void> signedIn(bool change) async {
    final me = await api.call('GET', 'auth/me');
    if (mounted) {
      setState(() {
        profile = me;
        firstChange = change;
      });
    }
  }

  void toggleTheme() {
    setState(() => dark = !dark);
    unawaited(preferences.setBool('dark', dark));
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'CGO · PanaAutos',
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xffbb202c)),
      useMaterial3: true,
    ),
    darkTheme: ThemeData(
      colorScheme: ColorScheme.fromSeed(
        seedColor: const Color(0xffbb202c),
        brightness: Brightness.dark,
      ),
      useMaterial3: true,
    ),
    themeMode: dark ? ThemeMode.dark : ThemeMode.light,
    home: tvToken != null
        ? Dashboard(
            api: api,
            profile: const {},
            tvToken: tvToken,
            initialUnit: tvUnit,
            onLogout: signOut,
            onTheme: toggleTheme,
          )
        : profile == null
        ? LoginPage(
            api: api,
            onLogin: signedIn,
            onDevice: (token, unit) async {
              // Human credentials are never persisted; device credential permits aggregate reads only.
              await preferences.setString('tv_token', token);
              await preferences.setString('tv_unit', unit);
              if (mounted) {
                setState(() {
                  tvToken = token;
                  tvUnit = unit;
                });
              }
            },
          )
        : firstChange
        ? PasswordPage(api: api, onChanged: signOut)
        : Dashboard(
            api: api,
            profile: profile!,
            onLogout: signOut,
            onTheme: toggleTheme,
          ),
  );
}

class LoginPage extends StatefulWidget {
  final CgoApi api;
  final Future<void> Function(bool) onLogin;
  final Future<void> Function(String, String) onDevice;
  const LoginPage({
    super.key,
    required this.api,
    required this.onLogin,
    required this.onDevice,
  });
  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final username = TextEditingController(), password = TextEditingController();
  bool busy = false, device = false;
  String unit = 'autos', error = '';
  @override
  void dispose() {
    username.dispose();
    password.dispose();
    super.dispose();
  }

  Future<void> submit() async {
    setState(() {
      busy = true;
      error = '';
    });
    try {
      if (device) {
        await widget.api.call(
          'GET',
          'tv/units/$unit/status',
          credential: password.text,
        );
        await widget.onDevice(password.text, unit);
      } else {
        final result = await widget.api.call(
          'POST',
          'auth/login',
          data: {'username': username.text.trim(), 'password': password.text},
        );
        widget.api.token = result['access_token'] as String;
        await widget.onLogin(result['must_change_password'] == true);
      }
      password.clear();
    } catch (e) {
      if (mounted) {
        setState(
          () => error = e is ApiError
              ? e.message
              : 'No se pudo conectar. Vuelva a intentar.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: SizedBox(
          width: 420,
          child: Card(
            child: Padding(
              padding: const EdgeInsets.all(28),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Image.asset(
                    'assets/panaautos_honda.png',
                    height: 52,
                    fit: BoxFit.contain,
                  ),
                  const Text(
                    'PanaAutos · Honda',
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 12),
                  const Text(
                    'CGO',
                    style: TextStyle(fontSize: 38, fontWeight: FontWeight.bold),
                  ),
                  Text(
                    device
                        ? 'Pantalla de indicadores'
                        : 'Gestión del Call Center',
                  ),
                  const SizedBox(height: 28),
                  if (!device)
                    TextField(
                      controller: username,
                      decoration: const InputDecoration(labelText: 'Usuario'),
                      autofillHints: const [AutofillHints.username],
                    ),
                  if (device)
                    DropdownButtonFormField<String>(
                      initialValue: unit,
                      items: const [
                        DropdownMenuItem(value: 'autos', child: Text('Autos')),
                        DropdownMenuItem(value: 'motos', child: Text('Motos')),
                      ],
                      onChanged: (v) => setState(() => unit = v!),
                      decoration: const InputDecoration(labelText: 'Unidad'),
                    ),
                  TextField(
                    controller: password,
                    obscureText: true,
                    autocorrect: false,
                    enableSuggestions: false,
                    decoration: InputDecoration(
                      labelText: device
                          ? 'Credencial del dispositivo'
                          : 'Contraseña',
                    ),
                    onSubmitted: (_) => busy ? null : submit(),
                  ),
                  if (error.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 16),
                      child: Text(
                        error,
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.error,
                        ),
                      ),
                    ),
                  const SizedBox(height: 24),
                  FilledButton(
                    onPressed: busy ? null : submit,
                    child: Text(busy ? 'Ingresando…' : 'Ingresar'),
                  ),
                  TextButton(
                    onPressed: busy
                        ? null
                        : () {
                            setState(() {
                              device = !device;
                              error = '';
                            });
                            password.clear();
                          },
                    child: Text(
                      device ? 'Acceso de usuarios' : 'Acceso de pantalla TV',
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
}

class PasswordPage extends StatefulWidget {
  final CgoApi api;
  final Future<void> Function() onChanged;
  const PasswordPage({super.key, required this.api, required this.onChanged});
  @override
  State<PasswordPage> createState() => _PasswordPageState();
}

class _PasswordPageState extends State<PasswordPage> {
  final current = TextEditingController(),
      next = TextEditingController(),
      confirm = TextEditingController();
  String error = '';
  bool busy = false;
  @override
  void dispose() {
    current.dispose();
    next.dispose();
    confirm.dispose();
    super.dispose();
  }

  Future<void> save() async {
    if (next.text != confirm.text) {
      setState(() => error = 'Las contraseñas no coinciden.');
      return;
    }
    setState(() {
      busy = true;
      error = '';
    });
    try {
      await widget.api.call(
        'POST',
        'auth/password',
        data: {'current_password': current.text, 'new_password': next.text},
      );
      await widget.onChanged();
    } catch (e) {
      if (mounted) {
        setState(
          () => error = e is ApiError ? e.message : 'No se pudo guardar.',
        );
      }
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Cambiar contraseña')),
    body: Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: SizedBox(
          width: 420,
          child: Column(
            children: [
              const Text(
                'Debe cambiar su contraseña antes de continuar. Después deberá ingresar nuevamente.',
              ),
              for (final entry in [
                (current, 'Contraseña actual'),
                (next, 'Nueva contraseña (12 a 256 caracteres)'),
                (confirm, 'Confirmar nueva contraseña'),
              ])
                TextField(
                  controller: entry.$1,
                  obscureText: true,
                  decoration: InputDecoration(labelText: entry.$2),
                ),
              if (error.isNotEmpty) Text(error),
              const SizedBox(height: 24),
              FilledButton(
                onPressed: busy ? null : save,
                child: const Text('Guardar y volver a ingresar'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}

class Dashboard extends StatefulWidget {
  final CgoApi api;
  final Map<String, dynamic> profile;
  final String? tvToken;
  final String initialUnit;
  final Future<void> Function() onLogout;
  final VoidCallback onTheme;
  const Dashboard({
    super.key,
    required this.api,
    required this.profile,
    this.tvToken,
    this.initialUnit = 'autos',
    required this.onLogout,
    required this.onTheme,
  });
  @override
  State<Dashboard> createState() => _DashboardState();
}

class _DashboardState extends State<Dashboard> {
  late String unit;
  String page = 'Operación',
      error = '',
      date = isoDay(limaNow()),
      signature = '',
      reportKind = 'services',
      trendMetric = 'total';
  Map<String, dynamic>? operational, table, trend;
  bool loading = false;
  Timer? timer;
  int pollSeconds = 60;
  bool get tv => widget.tvToken != null;
  double? trendValue(Map point) {
    final bucket = trendMetric == 'total'
        ? point['nuevas_desde_inicio_dia']
        : point['agenda_buckets'];
    final value =
        (bucket as Map?)?[trendMetric == 'total' ? 'total' : trendMetric];
    return value is num ? value.toDouble() : null;
  }

  bool get canReports => !tv && widget.profile['role'] != 'viewer';
  List<String> get units => tv
      ? [widget.initialUnit]
      : widget.profile['role'] == 'superadmin'
      ? ['autos', 'motos']
      : List<String>.from(widget.profile['units'] as List);
  @override
  void initState() {
    super.initState();
    unit = units.isEmpty ? 'autos' : units.first;
    unawaited(refresh(force: true));
    timer = Timer.periodic(const Duration(seconds: 60), (_) {
      if (page == 'Operación') unawaited(refresh());
    });
  }

  @override
  void dispose() {
    timer?.cancel();
    super.dispose();
  }

  Future<void> refresh({bool force = false}) async {
    if (loading) return;
    final requestedUnit = unit,
        requestedPage = page,
        requestedDate = date,
        requestedKind = reportKind;
    setState(() => loading = true);
    try {
      Map<String, dynamic> data;
      if (page == 'Operación') {
        final prefs = await widget.api.call(
          'GET',
          tv ? 'tv/units/$unit/preferences' : 'units/$unit/preferences',
          credential: widget.tvToken,
        );
        final seconds =
            (prefs['polling'] as Map?)?[tv ? 'tv' : 'operational'] as int? ??
            60;
        if (seconds != pollSeconds) {
          pollSeconds = seconds;
          timer?.cancel();
          timer = Timer.periodic(Duration(seconds: seconds), (_) {
            if (page == 'Operación') unawaited(refresh());
          });
        }
      }
      if (page == 'Reportes') {
        data = await widget.api.call(
          'GET',
          'units/$unit/reports/$reportKind?date=$date',
        );
      } else if (tv) {
        data = await widget.api.call(
          'GET',
          'tv/units/$unit/operational',
          credential: widget.tvToken,
        );
      } else {
        final version = await widget.api.call(
          'GET',
          'units/$unit/operational/version',
        );
        final key =
            '${version['version']}:${version['state']}:${version['last_success_at']}:${version['freshness']}';
        if (!force && key == signature && operational != null) {
          if (mounted && requestedUnit == unit) setState(() => error = '');
          return;
        }
        data = await widget.api.call('GET', 'units/$unit/operational');
        signature = key;
      }
      Map<String, dynamic>? nextTrend;
      if (requestedPage == 'Operación') {
        try {
          nextTrend = await widget.api.call(
            'GET',
            tv
                ? 'tv/units/$unit/operational/trend'
                : 'units/$unit/operational/trend',
            credential: widget.tvToken,
          );
        } catch (_) {
          /* Aggregate indicators remain usable when trend is unavailable. */
        }
      }
      if (mounted &&
          requestedUnit == unit &&
          requestedPage == page &&
          requestedDate == date &&
          requestedKind == reportKind) {
        setState(() {
          if (page == 'Reportes') {
            table = data;
          } else {
            operational = data;
            if (nextTrend != null) trend = nextTrend;
          }
          error = '';
        });
      }
    } on ApiError catch (e) {
      if (e.status == 401) {
        await widget.onLogout();
      } else if (mounted) {
        setState(
          () => error = e.status == 404
              ? 'Sin resultados disponibles para esta vista.'
              : e.message,
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => error = 'Actualización pendiente. Se conservan los últimos datos válidos.',
        );
      }
    } finally {
      if (mounted) {
        setState(() => loading = false);
        if (['Operación', 'Reportes'].contains(page) &&
            (requestedUnit != unit ||
                requestedPage != page ||
                requestedDate != date ||
                requestedKind != reportKind)) {
          unawaited(refresh(force: true));
        }
      }
    }
  }

  void select(String value) {
    setState(() {
      page = value;
      error = '';
    });
    if (page == 'Operación' || page == 'Reportes') {
      unawaited(refresh(force: true));
    }
  }

  @override
  Widget build(BuildContext context) {
    final pages = [
      'Operación',
      if (canReports) 'Reportes',
      if (!tv &&
          [
            'superadmin',
            'admin',
            'supervisor',
          ].contains(widget.profile['role']))
        'Metas',
      if (!tv && ['superadmin', 'admin'].contains(widget.profile['role']))
        'Configuración',
      if (!tv && ['superadmin', 'admin'].contains(widget.profile['role']))
        'Maestros',
      if (!tv && widget.profile['agent_id'] != null) 'Mis resultados',
      if (!tv) 'Notificaciones',
      if (!tv) 'CloudTalk',
      if (!tv) 'Efectividad',
      if (!tv && ['superadmin', 'admin'].contains(widget.profile['role']))
        'Usuarios',
      if (!tv && widget.profile['role'] == 'superadmin') 'Comisiones',
      if (!tv && widget.profile['role'] == 'superadmin') 'Integraciones',
    ];
    return Scaffold(
      appBar: AppBar(
        title: Text(
          tv
              ? 'PanaAutos · ${unit == 'autos' ? 'Autos' : 'Motos'}'
              : 'CGO · PanaAutos / Honda',
        ),
        actions: [
          if (!tv)
            DropdownButton<String>(
              value: unit,
              items: units
                  .map(
                    (u) => DropdownMenuItem(
                      value: u,
                      child: Text(u == 'autos' ? 'Autos' : 'Motos'),
                    ),
                  )
                  .toList(),
              onChanged: (v) {
                if (v == null) return;
                setState(() {
                  unit = v;
                  operational = null;
                  table = null;
                  trend = null;
                  signature = '';
                });
                unawaited(refresh(force: true));
              },
            ),
          if (tv)
            IconButton(
              onPressed: () async {
                try {
                  await toggleFullscreen();
                } catch (_) {
                  if (mounted) {
                    setState(
                      () => error =
                          'Pantalla completa no disponible en este navegador.',
                    );
                  }
                }
              },
              icon: const Icon(Icons.fullscreen),
              tooltip: 'Pantalla completa',
            ),
          IconButton(
            onPressed: widget.onTheme,
            icon: const Icon(Icons.brightness_6),
            tooltip: 'Cambiar tema',
          ),
          IconButton(
            onPressed: widget.onLogout,
            icon: const Icon(Icons.logout),
            tooltip: 'Salir',
          ),
        ],
      ),
      body: Row(
        children: [
          if (!tv &&
              pages.length > 1 &&
              MediaQuery.sizeOf(context).width >= 800)
            NavigationRail(
              scrollable: true,
              selectedIndex: pages.indexOf(page),
              onDestinationSelected: (i) => select(pages[i]),
              labelType: NavigationRailLabelType.all,
              destinations: pages
                  .map(
                    (p) => NavigationRailDestination(
                      icon: Icon(
                        p == 'Reportes'
                            ? Icons.table_chart
                            : p == 'Mis resultados'
                            ? Icons.person
                            : Icons.dashboard,
                      ),
                      label: Text(p),
                    ),
                  )
                  .toList(),
            ),
          Expanded(
            child: Column(
              children: [
                if (!tv && MediaQuery.sizeOf(context).width < 800)
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: pages
                          .map(
                            (p) => Padding(
                              padding: const EdgeInsets.all(4),
                              child: ChoiceChip(
                                label: Text(p),
                                selected: page == p,
                                onSelected: (_) => select(p),
                              ),
                            ),
                          )
                          .toList(),
                    ),
                  ),
                if (loading) const LinearProgressIndicator(),
                if (error.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.all(12),
                    child: Text(
                      error,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ),
                Expanded(
                  child: page == 'Usuarios'
                      ? UsersPage(
                          api: widget.api,
                          units: units,
                          superadmin: widget.profile['role'] == 'superadmin',
                          currentUser: widget.profile['user_id'] as int,
                          onSessionRevoked: widget.onLogout,
                        )
                      : page == 'Efectividad'
                      ? EffectivenessPage(
                          key: ValueKey(unit),
                          api: widget.api,
                          unit: unit,
                          management: canReports,
                          ownAgent: widget.profile['agent_id'] as int?,
                        )
                      : page == 'Maestros'
                      ? MastersPage(
                          key: ValueKey(unit),
                          api: widget.api,
                          unit: unit,
                          manageableUnits: units,
                        )
                      : page == 'Integraciones'
                      ? MaintenancePage(
                          key: ValueKey(unit),
                          api: widget.api,
                          unit: unit,
                        )
                      : page == 'CloudTalk'
                      ? CloudTalkPage(
                          key: ValueKey(unit),
                          api: widget.api,
                          unit: unit,
                          management: canReports,
                        )
                      : page == 'Comisiones'
                      ? CommissionAdminPage(
                          key: ValueKey(unit),
                          api: widget.api,
                          unit: unit,
                        )
                      : page == 'Notificaciones'
                      ? NotificationsPage(
                          api: widget.api,
                          unit: unit,
                          management: [
                            'superadmin',
                            'admin',
                          ].contains(widget.profile['role']),
                          superadmin: widget.profile['role'] == 'superadmin',
                        )
                      : page == 'Mis resultados'
                      ? IndividualPage(
                          api: widget.api,
                          unit: unit,
                          agentId: widget.profile['agent_id'] as int,
                        )
                      : page == 'Metas'
                      ? TargetsPage(api: widget.api, unit: unit)
                      : page == 'Configuración'
                      ? SettingsPage(
                          api: widget.api,
                          unit: unit,
                          superadmin: widget.profile['role'] == 'superadmin',
                        )
                      : page == 'Reportes'
                      ? reports()
                      : operation(),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget operation() {
    final summary = operational?['summary'] as Map<String, dynamic>?;
    final buckets = summary?['agenda_buckets'] as Map<String, dynamic>?;
    final entries = [
      ('Agenda actual', summary?['agenda_actual']),
      ('Hoy', buckets?['HOY']),
      ('Mañana', buckets?['MANANA']),
      ('D+2 y siguientes', buckets?['PASADO_MANANA_O_MAS']),
    ];
    return SingleChildScrollView(
      padding: EdgeInsets.all(tv ? 40 : 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Seguimiento operativo',
            style: TextStyle(
              fontSize: tv ? 38 : 26,
              fontWeight: FontWeight.w600,
            ),
          ),
          if (operational?['coverage'] is Map)
            Text(
              'Cobertura: ${operational!['coverage']['from']} al ${operational!['coverage']['to_exclusive']} (fin exclusivo)',
            ),
          const SizedBox(height: 8),
          Text(
            'Última actualización válida: ${operational?['observed_at'] ?? 'Sin datos'}',
          ),
          Text(freshnessLabel(operational?['freshness'])),
          if (summary == null)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 32),
              child: Text(
                'Sin datos verificados. Los indicadores aparecerán después de una actualización válida.',
              ),
            ),
          const SizedBox(height: 24),
          LayoutBuilder(
            builder: (context, box) => Wrap(
              spacing: 16,
              runSpacing: 16,
              children: entries
                  .map(
                    (entry) => SizedBox(
                      width: box.maxWidth >= 700
                          ? (box.maxWidth - 48) / 4
                          : (box.maxWidth - 16) / 2,
                      child: Card(
                        child: Padding(
                          padding: const EdgeInsets.all(20),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(entry.$1),
                              const SizedBox(height: 14),
                              Text(
                                entry.$2?.toString() ?? '—',
                                style: TextStyle(
                                  fontSize: tv ? 54 : 36,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  )
                  .toList(),
            ),
          ),
          if (summary != null)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 24),
              child: Text(
                'Nuevas desde el inicio del día: ${(summary['nuevas_desde_inicio_dia'] as Map?)?['total'] ?? '—'}',
              ),
            ),
          if ((trend?['points'] as List? ?? []).isNotEmpty) ...[
            const Text('Evolución del día · cortes válidos'),
            Wrap(
              spacing: 8,
              children: [
                for (final choice in [
                  ('total', 'Nuevas'),
                  ('HOY', 'Hoy'),
                  ('MANANA', 'Mañana'),
                  ('PASADO_MANANA_O_MAS', 'D+2 y siguientes'),
                ])
                  ChoiceChip(
                    label: Text(choice.$2),
                    selected: trendMetric == choice.$1,
                    onSelected: (_) => setState(() => trendMetric = choice.$1),
                  ),
              ],
            ),
            SizedBox(
              height: tv ? 280 : 180,
              width: double.infinity,
              child: CustomPaint(
                painter: CountTrendPainter(
                  [
                    for (final point in trend!['points'] as List)
                      if (trendValue(point as Map) != null) trendValue(point)!,
                  ],
                  Theme.of(context).colorScheme.primary,
                  label: trendMetric == 'total' ? 'nuevas' : 'citas',
                ),
              ),
            ),
            Text(
              'Comparación al mismo corte: ${trend?['comparison']?['difference'] ?? 'Sin referencia comparable'} · día anterior válido ${trend?['previous_day'] ?? '—'}',
            ),
          ],
          if (operational?['state'] == 'error')
            const Text(
              'Desactualizado. Se conservan los últimos datos válidos.',
            ),
        ],
      ),
    );
  }

  Widget reports() => Column(
    children: [
      if ((table?['columns'] as List? ?? []).isNotEmpty)
        Align(
          alignment: Alignment.centerLeft,
          child: OutlinedButton(
            onPressed: () {
              try {
                downloadCsv(
                  'cgo-$unit-operacion-$date.csv',
                  csvText(table!['columns'] as List, table!['rows'] as List),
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
      Padding(
        padding: const EdgeInsets.all(16),
        child: Wrap(
          spacing: 12,
          children: [
            Text('Distribución de citas · $date'),
            DropdownButton<String>(
              value: reportKind,
              items: const [
                DropdownMenuItem(
                  value: 'services',
                  child: Text('Por servicio'),
                ),
                DropdownMenuItem(
                  value: 'channels',
                  child: Text('Por canal de agenda'),
                ),
              ],
              onChanged: (value) {
                if (value != null) {
                  setState(() {
                    reportKind = value;
                    table = null;
                  });
                  unawaited(refresh(force: true));
                }
              },
            ),
            OutlinedButton(
              onPressed: () async {
                final day = await showDatePicker(
                  context: context,
                  initialDate: DateTime.parse(date),
                  firstDate: DateTime(2026),
                  lastDate: DateTime(2035),
                );
                if (day != null) {
                  setState(() {
                    date = isoDay(day);
                    table = null;
                  });
                  await refresh(force: true);
                }
              },
              child: const Text('Fecha'),
            ),
          ],
        ),
      ),
      Expanded(child: FullTable(data: table)),
    ],
  );
}

class FullTable extends StatelessWidget {
  final Map<String, dynamic>? data;
  const FullTable({super.key, this.data});
  @override
  Widget build(BuildContext context) {
    final columns = data?['columns'] as List? ?? [],
        rows = data?['rows'] as List? ?? [];
    if (rows.isEmpty || columns.isEmpty) {
      return const Center(child: Text('Sin filas para la selección.'));
    }
    return SingleChildScrollView(
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(
          columns: columns
              .map(
                (c) =>
                    DataColumn(label: Text(c is List ? c.join(' / ') : '$c')),
              )
              .toList(),
          rows: rows
              .map(
                (r) => DataRow(
                  cells: (r as List)
                      .map((v) => DataCell(Text(v?.toString() ?? '—')))
                      .toList(),
                ),
              )
              .toList(),
        ),
      ),
    );
  }
}

class IndividualPage extends StatefulWidget {
  final CgoApi api;
  final String unit;
  final int agentId;
  const IndividualPage({
    super.key,
    required this.api,
    required this.unit,
    required this.agentId,
  });
  @override
  State<IndividualPage> createState() => _IndividualPageState();
}

class _IndividualPageState extends State<IndividualPage> {
  final month = TextEditingController(text: isoDay(limaNow()).substring(0, 7));
  String error = '';
  Map<String, dynamic>? target, commission;
  Timer? timer;
  String version = '';
  bool loading = false;
  @override
  void initState() {
    super.initState();
    unawaited(load());
  }

  @override
  void dispose() {
    timer?.cancel();
    month.dispose();
    super.dispose();
  }

  @override
  void didUpdateWidget(covariant IndividualPage old) {
    super.didUpdateWidget(old);
    if (old.unit != widget.unit) {
      target = null;
      commission = null;
      version = '';
      unawaited(load());
    }
  }

  Future<void> load() async {
    if (loading) return;
    loading = true;
    final unit = widget.unit, selected = month.text;
    try {
      final prefs = await widget.api.call('GET', 'units/$unit/preferences');
      if (!mounted) return;
      final seconds =
          (prefs['polling'] as Map?)?['effectiveness'] as int? ?? 300;
      timer?.cancel();
      timer = Timer.periodic(Duration(seconds: seconds), (_) => load());
      final current = await widget.api.call(
        'GET',
        'units/$unit/agents/${widget.agentId}/results/version?month=$selected',
      );
      final next = '$unit:$selected:${current['version']}';
      if (next == version && target != null && commission != null) {
        if (mounted) setState(() => error = '');
        return;
      }
      final results = await Future.wait([
        widget.api.call(
          'GET',
          'units/$unit/agents/${widget.agentId}/targets?month=$selected',
        ),
        widget.api.call(
          'GET',
          'units/$unit/agents/${widget.agentId}/commission?month=$selected',
        ),
      ]);
      if (mounted && unit == widget.unit && selected == month.text) {
        setState(() {
          target = results[0];
          commission = results[1];
          version = next;
          error = '';
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() => error = 'No se pudieron cargar los resultados.');
      }
    } finally {
      loading = false;
      if (mounted && (unit != widget.unit || selected != month.text)) {
        unawaited(load());
      }
    }
  }

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(24),
    children: [
      const Text('Mis resultados', style: TextStyle(fontSize: 26)),
      TextField(
        decoration: const InputDecoration(labelText: 'Mes (AAAA-MM)'),
        controller: month,
        onSubmitted: (_) => load(),
      ),
      if (error.isNotEmpty) Text(error),
      const SizedBox(height: 24),
      Text(
        'Meta ajustada: ${target?['adjusted_target'] ?? 'Pendiente de configuración'}',
      ),
      Text(
        'Meta original: ${target?['original_target'] ?? 'Pendiente de configuración'}',
      ),
      Text('Comisión provisional: ${money(commission?['provisional_cents'])}'),
      if (commission?['calculation_state'] == 'pending_superadmin_review')
        const Text(
          'Meta ajustada cero: cumplimiento y comisión pendientes de revisión por Superadmin.',
        ),
      if (commission?['calculation'] is Map) ...[
        Text(
          'Citas efectivas elegibles: ${commission!['calculation']['result'] ?? 'Sin resultado conciliado'}',
        ),
        Text(
          'Cumplimiento de meta: ${commission!['calculation']['achievement_pct'] ?? 'Pendiente'} %',
        ),
        Text(
          'Incentivo base: S/ ${commission!['calculation']['base_incentive'] ?? 'Pendiente'}',
        ),
        Text(
          'Factor de incentivo: ${commission!['calculation']['factor_incentive_pct'] ?? 'Pendiente o fórmula personalizada'} %',
        ),
        Text(
          'Siguiente umbral: ${commission!['calculation']['next_threshold_pct'] ?? '—'} % · Faltantes: ${commission!['calculation']['missing_next_threshold'] ?? '—'}',
        ),
      ],
      if (commission?['approved_total_cents'] != null)
        Text('Total aprobado: ${money(commission?['approved_total_cents'])}'),
    ],
  );
}
