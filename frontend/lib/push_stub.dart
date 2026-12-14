Future<bool> requestPushPermission() async => false;
Future<String> subscribePush(String key) async =>
    throw UnsupportedError('Navegador requerido');
Future<String> currentPushEndpoint() async => '';
Future<void> disablePush() async {}
Future<void> testLocalPush() async =>
    throw UnsupportedError('Navegador requerido');
Future<String> pushStatus() async =>
    throw UnsupportedError('Navegador requerido');
