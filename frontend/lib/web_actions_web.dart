import 'dart:js_interop';

@JS('cgoDownloadCsv')
external void _download(JSString filename, JSString content);
@JS('cgoToggleFullscreen')
external JSPromise<JSAny?> _fullscreen();
void downloadCsv(String filename, String content) =>
    _download(filename.toJS, content.toJS);
Future<void> toggleFullscreen() async {
  await _fullscreen().toDart;
}
