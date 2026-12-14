/* Local, user-initiated exports/fullscreen only. No network, storage or credentials. */
window.cgoDownloadCsv = (name, content) => {
  if (!/^cgo-[a-z0-9_.-]+\.csv$/.test(name)) throw new Error('Invalid local export name');
  const url = URL.createObjectURL(new Blob([content], {type: 'text/csv;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url; link.download = name;
  document.body.appendChild(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
window.cgoToggleFullscreen = async () => {
  if (document.fullscreenElement) await document.exitFullscreen();
  else if (document.documentElement.requestFullscreen) await document.documentElement.requestFullscreen();
  else throw new Error('Fullscreen unavailable');
};
