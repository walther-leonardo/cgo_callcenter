import 'dart:convert';

import 'package:http/http.dart' as http;

class ApiError implements Exception {
  final int status;
  final String message;
  const ApiError(this.status, this.message);
  @override
  String toString() => message;
}

class CgoApi {
  final http.Client client;
  final Uri base;
  String? token;
  CgoApi({http.Client? client, Uri? base})
    : client = client ?? http.Client(),
      base =
          base ??
          Uri.base.resolve(
            const String.fromEnvironment(
              'CGO_API_BASE',
              defaultValue: '/api/v2/',
            ),
          );

  Future<Map<String, dynamic>> call(
    String method,
    String path, {
    Map<String, dynamic>? data,
    String? credential,
  }) async {
    final request = http.Request(method, base.resolve(path));
    request.headers['Content-Type'] = 'application/json';
    final auth = credential ?? token;
    if (auth != null) request.headers['Authorization'] = 'Bearer $auth';
    if (data != null) request.body = jsonEncode(data);
    final response = await client
        .send(request)
        .then(http.Response.fromStream)
        .timeout(const Duration(seconds: 15));
    if (response.statusCode >= 400) {
      var message = 'No fue posible completar la solicitud.';
      try {
        final error = jsonDecode(response.body);
        if (error['detail'] is String) message = error['detail'] as String;
      } catch (_) {
        /* Never echo raw transport responses or credentials. */
      }
      throw ApiError(response.statusCode, message);
    }
    if (response.body.isEmpty) return {};
    return Map<String, dynamic>.from(jsonDecode(response.body) as Map);
  }
}
