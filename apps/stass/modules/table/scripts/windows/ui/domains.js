function setupExternalDomains(api, desktop, notify) {
  const get = id => document.getElementById(id);
  const dialog = get('domainsDlg');
  const form = get('domainForm');
  const list = get('domainsList');
  const status = get('domainsStatus');
  let snapshot;
  let domains = [];
  let editing = -1;
  let busy = false;

  const send = async request => JSON.parse(await api.ExternalDomains(JSON.stringify(request)));

  function changed() {
    return JSON.stringify(domains) !== JSON.stringify(snapshot.domains);
  }

  function action(label, handler, description) {
    const button = document.createElement('button');
    button.className = 'link';
    button.type = 'button';
    button.textContent = label;
    button.setAttribute('aria-label', label + ' ' + description);
    button.onclick = handler;
    return button;
  }

  function render() {
    list.replaceChildren();
    if (!domains.length) {
      const item = document.createElement('li');
      item.textContent = '暂无外部域名';
      list.append(item);
    }
    domains.forEach((entry, index) => {
      const item = document.createElement('li');
      const title = document.createElement('strong');
      const address = document.createElement('span');
      const controls = document.createElement('div');
      title.textContent = entry.alias || 'HTTPS 工作台';
      address.textContent = entry.origin + '/STASS/';
      controls.className = 'domain-actions';
      const available = snapshot.domains.some(saved => saved.origin === entry.origin);
      if (available) {
        controls.append(
          action('打开', () => desktop.BrowserOpenURL(address.textContent), entry.origin),
          action('复制', async () => {
            try {
              if (!await desktop.ClipboardSetText(address.textContent)) throw new Error('无法复制地址');
              status.textContent = '已复制工作台地址';
            } catch (error) { status.textContent = String(error?.message || error); }
          }, entry.origin),
        );
      }
      controls.append(
        action('编辑', () => edit(index), entry.origin),
        action('删除', () => {
          domains.splice(index, 1);
          finishEdit();
          status.textContent = '应用更改后将移除此域名';
          get('addDomain').focus();
        }, entry.origin),
      );
      for (const button of controls.children) button.disabled = busy;
      item.append(title, address, controls);
      list.append(item);
    });
    get('saveDomains').disabled = busy || !changed() || !form.hidden;
    get('closeDomains').disabled = busy;
    get('addDomain').disabled = busy || domains.length >= 32;
  }

  function edit(index) {
    editing = index;
    get('domainOrigin').value = domains[index]?.origin ?? '';
    get('domainAlias').value = domains[index]?.alias ?? '';
    form.hidden = false;
    status.textContent = '';
    render();
    get('domainOrigin').focus();
  }

  function finishEdit() {
    form.hidden = true;
    form.reset();
    editing = -1;
    render();
  }

  get('domainsBtn').onclick = async () => {
    if (busy || dialog.open) return;
    busy = true;
    try {
      snapshot = await send({action: 'list'});
      domains = snapshot.domains.slice();
      status.textContent = '';
      finishEdit();
      dialog.showModal();
    } catch (error) { notify(String(error?.message || error)); }
    finally {
      busy = false;
      if (dialog.open) render();
    }
  };
  get('addDomain').onclick = () => edit(-1);
  get('cancelDomain').onclick = () => { finishEdit(); get('addDomain').focus(); };
  get('closeDomains').onclick = () => dialog.close();
  dialog.addEventListener('cancel', event => { if (busy) event.preventDefault(); });
  form.onsubmit = event => {
    event.preventDefault();
    try {
      const raw = get('domainOrigin').value.trim();
      const origin = raw.includes('://') ? raw : 'https://' + raw;
      const parsed = new URL(origin);
      if (parsed.protocol !== 'https:' || parsed.username || parsed.password ||
          !parsed.hostname.includes('.') || parsed.pathname !== '/' ||
          origin.includes('?') || origin.includes('#')) {
        throw new Error('请输入完整的 HTTPS 域名，可带端口');
      }
      const alias = get('domainAlias').value.trim().toLowerCase();
      if (alias && !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(alias)) {
        throw new Error('短名称只能使用字母、数字和内部连字符');
      }
      if (domains.some((entry, index) => index !== editing &&
          (entry.origin === parsed.origin || (alias && entry.alias === alias)))) {
        throw new Error('HTTPS 地址和短名称不能重复');
      }
      const entry = {origin: parsed.origin, alias};
      if (editing < 0) domains.push(entry);
      else domains[editing] = entry;
      finishEdit();
      status.textContent = '应用更改后生效';
      get('saveDomains').focus();
    } catch (error) { status.textContent = String(error?.message || error); }
  };
  get('saveDomains').onclick = async () => {
    busy = true;
    status.textContent = '正在保存…';
    render();
    try {
      snapshot = await send({action: 'save', generation: snapshot.generation, domains});
      domains = snapshot.domains.slice();
      status.textContent = '域名配置已生效';
    } catch (error) { status.textContent = String(error?.message || error); }
    finally { busy = false; render(); }
  };
}
