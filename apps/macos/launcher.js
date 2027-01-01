(() => {
  const send = (method, ...args) => window.webkit.messageHandlers.studio.postMessage({method, args});
  const methods = [
    'State', 'Start', 'Stop', 'Workspace', 'WorkPreferences', 'ManagePairCodes', 'OpenBrowserUsers',
    'OpenLocalWorkbench', 'OpenBeam', 'NetworkAddresses', 'SetNetwork', 'ExternalDomains',
    'WorkbenchSource', 'SaveWorkbenchSource', 'ForgetWorkbenchSource', 'CopySavedPairCode', 'OpenLANWorkbench',
  ];
  window.go = {main: {Launcher: Object.fromEntries(methods.map(name => [name, (...args) => send(name, ...args)]))}};
  document.addEventListener('DOMContentLoaded', () => {
    for (const id of ['networkBtn', 'domainsBtn']) document.getElementById(id).hidden = false;
  });
  const callbacks = [];
  window.runtime = {
    manualCodexCheck: true,
    EventsOn: (name, callback) => { if (name === 'launcher:state') callbacks.push(callback); },
    ClipboardGetText: () => send('ClipboardGetText'),
    ClipboardSetText: value => send('ClipboardSetText', value),
    WindowMinimise: () => send('WindowMinimise'),
    Quit: () => send('Quit'),
  };
  window.studioState = state => callbacks.forEach(callback => callback(state));
})();
