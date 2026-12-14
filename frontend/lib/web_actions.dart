export 'web_actions_stub.dart'
    if (dart.library.js_interop) 'web_actions_web.dart';

String csvText(List<dynamic> columns, List<dynamic> rows) {
  String cell(dynamic value) {
    var text = value is List ? value.join(' · ') : value?.toString() ?? '';
    if (value is! num && RegExp(r'^[=+@\-\t\r]').hasMatch(text)) {
      text = "'$text";
    }
    return '"${text.replaceAll('"', '""')}"';
  }

  return '\uFEFF${[columns, ...rows.map((row) => row as List)].map((row) => row.map(cell).join(',')).join('\r\n')}\r\n';
}
