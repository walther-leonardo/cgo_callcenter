import 'dart:js_interop';

@JS('cgoPushPermission')
external JSPromise<JSBoolean> _permission();
@JS('cgoPushSubscribe')
external JSPromise<JSString> _subscribe(JSString key);
@JS('cgoPushCurrent')
external JSPromise<JSString> _current();
@JS('cgoPushDisable')
external JSPromise<JSAny?> _disable();
@JS('cgoPushStatus')
external JSPromise<JSString> _status();
@JS('cgoPushLocalTest')
external JSPromise<JSAny?> _localTest();

Future<bool> requestPushPermission() async =>
    (await _permission().toDart).toDart;
Future<String> subscribePush(String key) async =>
    (await _subscribe(key.toJS).toDart).toDart;
Future<String> currentPushEndpoint() async => (await _current().toDart).toDart;
Future<String> pushStatus() async => (await _status().toDart).toDart;
Future<void> testLocalPush() async {
  await _localTest().toDart;
}

Future<void> disablePush() async {
  await _disable().toDart;
}
