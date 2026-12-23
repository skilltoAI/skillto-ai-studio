(() => {
  const valid = /^(?:STA[SP]P[A-Z0-9]{6}|STA[SP]R[A-Z0-9]{8})$/;
  const copyIcon = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.65" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></svg>';
  const markup = serial => valid.test(serial) ?
    '<span class="object-serial"><code>' + serial + '</code><button type="button" data-copy-serial="' + serial +
    '" title="复制编号" aria-label="复制编号 ' + serial + '">' + copyIcon + '</button></span>' : '';
  const paths = {'/STASS/about':'about','/STASS/features.html':'features','/STASS/breakdowns':'breakdowns',
    '/STASS/browser-users':'browser-users','/STASS/research':'research','/STASS/short-videos':'short-videos',
    '/STASS/workbench-install':'extension-install'};
  let message, timer, scheduled, activeKey, data, loading = false, focusedTarget;
  const lookup = (id, kind, location = {}) => data?.objects.find(item =>
    item.id === id && item.kind === kind && Object.entries(location).every(([key, value]) =>
      item.location?.[key] === value))?.serial;

  function announce(text, dialog) {
    if (!message) {
      message = document.createElement('div');
      message.className = 'object-serial-status';
      message.setAttribute('role', 'status');
      if (typeof message.showPopover === 'function') message.popover = 'manual';
    }
    const host = dialog?.open ? dialog : document.body;
    if (message.parentElement !== host) {
      if (message.matches(':popover-open')) message.hidePopover();
      host.append(message);
    }
    message.textContent = text;
    message.dataset.tone = text.startsWith('已复制') ? 'ok' : 'error';
    clearTimeout(timer);
    message.showPopover?.();
    timer = setTimeout(() => {
      if (message.matches(':popover-open')) message.hidePopover();
      message.textContent = '';
    }, 2600);
  }

  function place(element, serial, prepend = false) {
    if (!element) return;
    const existing = element.querySelector(':scope > .object-serial');
    if (existing?.querySelector('button')?.dataset.copySerial === serial) return;
    existing?.remove();
    if (valid.test(serial)) element.insertAdjacentHTML(prepend ? 'afterbegin' : 'beforeend', markup(serial));
  }

  function placeTitle(heading, serial) {
    if (!heading) return;
    const existing = heading.nextElementSibling?.matches('.object-serial-heading') ? heading.nextElementSibling : null;
    if (existing?.querySelector('button')?.dataset.copySerial === serial) return;
    existing?.remove();
    if (valid.test(serial)) {
      heading.insertAdjacentHTML('afterend', '<span class="object-serial-heading">' + markup(serial) + '</span>');
    }
  }

  function highlight(element, identity) {
    if (!element?.isConnected || focusedTarget === identity) return;
    focusedTarget = identity;
    element.classList.add('object-serial-target');
    element.tabIndex = -1;
    element.focus({preventScroll:true});
    element.scrollIntoView({block:'center', inline:'nearest'});
  }

  function render(url, module, library) {
    const query = url.searchParams;
    const section = query.get('section');
    const target = query.get('serialItem');
    if (module === 'assets') {
      const topic = query.get('assetTopic');
      const title = document.querySelector('#assetContent .asset-topic-content h1, #assetContent .asset-topic-content h2');
      const cloudSerial = document.querySelector('#assetContent [data-cloud-serial]')?.dataset.cloudSerial;
      placeTitle(title, lookup(query.get('stcompProject'), 'page') || cloudSerial || lookup(topic, 'topic') || (!topic || topic === 'all' ? data.pages[library] : null));
      for (const card of document.querySelectorAll('[data-asset], .motion-card[data-id], [data-serial-card]')) {
        const id = card.dataset.asset || card.dataset.id || card.dataset.serialCard;
        const serial = lookup(id, 'card');
        if (card.matches('tr')) {
          if (serial) place(card.cells[0], serial, true);
        } else {
          place(card.querySelector('.asset-card-title, h3, h2') || card, serial, true);
        }
        if (target === id) highlight(card, id);
      }
      return;
    }
    if (module === 'breakdowns') {
      const id = query.get('id');
      placeTitle(document.querySelector('#detail h2, #recordTitle, #title, main h1, h1'), lookup(id, 'page') || data.pages[module]);
      for (const card of document.querySelectorAll('[data-serial-card]')) place(card, lookup(card.dataset.serialCard, 'card'), true);
      return;
    }
    if (query.get('table') && (!section || section === 'tables')) return;
    const route = paths[url.pathname];
    const detail = section === 'reports' ? '.report-heading h2' :
      section === 'rewrites' ? '.rewrite-heading h2' : null;
    const heading = (detail && document.querySelector(detail)) ||
      document.querySelector(route ? 'main h1, h1' : '.workspace-section:not([hidden]) h1, #tableTitle, main h1');
    const tableGroup = query.get('project') || query.get('knowledgeBase');
    const serial = tableGroup && (!section || section === 'tables') ?
      lookup(tableGroup, 'page') : lookup(query.get('report') || query.get('manuscript'), 'page');
    placeTitle(heading, serial || data.pages[route || section || 'home']);
    if (module === 'rewrites') {
      const manuscriptId = query.get('manuscript');
      for (const card of document.querySelectorAll('[data-version-choice], [data-board-version]')) {
        const id = card.dataset.versionChoice || card.dataset.boardVersion;
        const tab = card.closest('[data-manuscript-pane]')?.dataset.manuscriptPane;
        const versionSerial = lookup(id, 'card', {manuscriptId, tab});
        const badge = card.nextElementSibling?.matches('.object-serial-heading');
        if (versionSerial || badge) placeTitle(card, versionSerial);
        if (target === id && !card.closest('[hidden]')) highlight(card, manuscriptId + '/' + tab + '/' + id);
      }
    }
    for (const card of document.querySelectorAll('[data-serial-card]')) {
      place(card, lookup(card.dataset.serialCard, 'card'), true);
      if (target === card.dataset.serialCard) highlight(card, target);
    }
  }

  function update() {
    scheduled = 0;
    const url = new URL(location.href);
    const library = url.searchParams.get('assetLibrary') || 'motion';
    const route = paths[url.pathname];
    const section = url.searchParams.get('section');
    const module = route || (section === 'motions' ? 'assets' : section) || 'tables';
    const key = module + ':' + library;
    if (activeKey !== key || !data) {
      activeKey = key;
      if (loading) return;
      loading = true;
      const params = new URLSearchParams({module, library});
      fetch('/STASS/api/v1/serial-view?' + params)
        .then(response => response.ok ? response.json() : null)
        .then(value => {
          if (activeKey === key && value) {
            data = value;
            render(url, module, library);
          }
        })
        .catch(() => {})
        .finally(() => {
          loading = false;
          if (activeKey !== key) { data = null; schedule(); }
        });
      return;
    }
    render(url, module, library);
  }

  function schedule() {
    if (!scheduled) scheduled = requestAnimationFrame(update);
  }

  document.addEventListener('click', async event => {
    const button = event.target.closest('[data-copy-serial]');
    if (!button) return;
    event.preventDefault();
    event.stopPropagation();
    const dialog = button.closest('dialog[open]');
    try {
      await navigator.clipboard.writeText(button.dataset.copySerial);
      announce('已复制 ' + button.dataset.copySerial, dialog);
    } catch (_error) {
      announce('复制失败，可选中编号手动复制。', dialog);
    }
  }, true);

  window.StudioSerial = {markup, place, placeTitle, highlight, announce, refresh() { data = null; schedule(); }};
  new MutationObserver(schedule).observe(document.body, {childList:true, subtree:true});
  window.addEventListener('workspace-section-change', schedule);
  window.addEventListener('popstate', schedule);
  schedule();
})();
