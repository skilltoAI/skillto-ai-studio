window.addEventListener('DOMContentLoaded', () => {
  const api = window.go?.main?.Launcher;
  if (!api?.Workspace) {
    $('pick').hidden = true;
    document.querySelector('.dock .state').hidden = false;
    if (api?.OpenWorkbench) $('open').onclick = command(() => api.OpenWorkbench());
    return;
  }
  const [
    pick,
    veil,
    addPanel,
    sharePanel,
    formTitle,
    del,
    alias,
    ip,
    port,
    code,
    paste,
    pairBtn,
    secret,
    renew,
    revoke,
    all,
    dateRow,
    dateBtn,
    dateLabel,
    calendar,
    prevMonth,
    nextMonth,
    monthLabel,
    days,
  ] =
    'pick veil addPanel sharePanel formTitle del alias ip port code paste pairBtn secret renew revoke all dateRow dateBtn dateLabel calendar prevMonth nextMonth monthLabel days'
      .split(' ')
      .map($);
  const paths = {
    x: 'M5 5L19 19M19 5L5 19',
    plus: 'M12 4V20M4 12H20',
    down: 'M6 9L12 15L18 9',
    check: 'M4 12L10 18L20 6',
    copy: 'M8 8H20V21H8ZM4 16V3H15',
    eye: 'M2 12Q12 -3 22 12Q12 27 2 12ZM9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0',
    paste: 'M8 5H4V21H20V5H16M8 3H16V7H8ZM8 12H16M8 16H14',
    refresh: 'M20 10A8 8 0 1 0 19 16M20 4V10H14',
  };
  const icon = (k) =>
    '<svg viewBox="0 0 24 24" style="stroke-width:1.7"><path d="' +
    paths[k] +
    '"/></svg>';
  document
    .querySelectorAll('[data-i]')
    .forEach((e) => e.insertAdjacentHTML('afterbegin', icon(e.dataset.i)));

  let items = [],
    current = 0,
    index = -1,
    busy = false;
  const say = toast;
  veil.querySelector('[data-i=eye]').onclick = () => {
    code.type = code.type === 'password' ? 'text' : 'password';
  };
  function home() {
    veil.hidden = true;
    pick.className = '';
    code.value = secret.textContent = '';
    closeCal();
  }
  async function call(action, params = {}) {
    if (busy) throw Error('请等待上次操作完成');
    busy = true;
    try {
      return JSON.parse(
        await api.Workspace(JSON.stringify({ action, ...params })),
      );
    } finally {
      busy = false;
    }
  }
  const link = $('codexLink'), hint = $('codexHint');
  let sequence = 0;
  async function inspectHost(connect = false) {
    const id = ++sequence;
    link.disabled = true;
    link.textContent = '正在检查 Codex MCP…';
    hint.textContent = '';
    try {
      const action = connect ? 'codex-connect' : 'codex-check';
      const result = JSON.parse(await api.Workspace(JSON.stringify({action})));
      if (id !== sequence) return;
      link.dataset.missing = String(result.status === 'missing');
      link.textContent = result.status === 'missing' ? '连接 Codex MCP' : '重新检查 Codex MCP';
      hint.textContent = result.message;
      if (connect || result.status !== 'ready') say(result.message + (result.status === 'missing' ? '，请在工作台菜单点击连接' : ''));
    } catch {
      if (id !== sequence) return;
      link.textContent = '重新检查 Codex MCP';
      link.dataset.missing = 'false';
      hint.textContent = '检查未完成，请重试';
    } finally {
      if (id === sequence) link.disabled = false;
    }
  }
  link.onclick = () => inspectHost(link.dataset.missing === 'true');
  function apply(data) {
    items = [{ alias: data.machineName ? data.machineName + ' · 本机' : '本机', url: data.base || data.local, key: '' }, ...data.items].map(
      (x) => {
        const u = new URL(x.url);
        return [
          x.alias,
          u.hostname,
          u.port || 80,
          x.key,
          !x.key && !state.running,
          false,
          x.snv,
        ];
      },
    );
    current = items.findIndex((x) => x[3] === data.active);
    render();
    if (!window.runtime.manualCodexCheck) inspectHost();
    $('open').disabled = items.length === 1 && !state.running;
  }
  function info(i) {
    let a = items[i];
    return (
      '<i class="dot ' +
      (a[4] ? 'off' : '') +
      '"></i><div class="info"><strong></strong><small></small></div>'
    );
  }
  function fill(e, i) {
    let a = items[i];
    e.querySelector('strong').textContent = a[0];
    e.querySelector('small').textContent = a[1] + ':' + a[2];
  }
  function render() {
    pick.innerHTML = info(current) + '<span class="mount-count"></span>' + icon('down');
    fill(pick, current);
    pick.querySelector('.mount-count').textContent = '已挂载 ' + items.filter(x => x[6]).length + ' 台';
    pick.setAttribute('aria-haspopup', 'dialog');
  }
  function edit(i) {
    home();
    index = i;
    del.textContent = '删除连接';
    veil.hidden = addPanel.hidden = false;
    sharePanel.hidden = true;
    formTitle.textContent = i < 0 ? '添加工作台' : '编辑工作台';
    del.hidden = i < 0 || i === current;
    let a = items[i] || ['', '', 8080, ''];
    alias.value = a[0];
    ip.value = a[1];
    port.value = a[2];
    code.type = 'password';
    code.required = i < 0;
    code.placeholder =
      i < 0 ? '输入对方分享的配对码' : '地址不变时留空沿用已保存的码';
  }

  del.onclick = command(async () => {
    if (del.textContent !== '确认删除') {
      del.textContent = '确认删除';
      return;
    }
    apply(await call('delete', { key: items[index][3] }));
    home();
  });
  addPanel.onsubmit = (e) => {
    e.preventDefault();
    command(async () => {
      say('正在验证工作台…');
      apply(
        await call('add', {
          alias: alias.value,
          ip: ip.value.trim(),
          port: port.value,
          code: code.value,
          key: items[index]?.[3] || '',
        }),
      );
      home();
      say('已保存并连接');
    })();
  };
  function dateValue(d) {
    return [
      d.getFullYear(),
      String(d.getMonth() + 1).padStart(2, '0'),
      String(d.getDate()).padStart(2, '0'),
    ].join('-');
  }
  async function sharing(action, d = endDay) {
    const result = await call(action, { date: dateValue(d) });
    const u = new URL(result.url),
      fields = sharePanel.querySelectorAll('.box b');
    fields[0].textContent = u.hostname;
    fields[1].textContent = u.port || 80;
    secret.textContent = result.disabled ? '已停用' : result.code;
    all.disabled =
      revoke.disabled =
      dateBtn.disabled =
      secret.nextElementSibling.disabled =
        !!result.disabled;
    if (result.expiresAt) selectDay(new Date(result.expiresAt * 1000 - 1));
  }
  pairBtn.onclick = command(async () => {
    home();
    addPanel.hidden = true;
    await sharing('share', shift(today, 1));
    veil.hidden = sharePanel.hidden = false;
  });
  renew.onclick = command(async () => {
    await sharing('renew', endDay < today ? shift(today, 1) : endDay);
    say('已生成新配对码');
  });
  revoke.onclick = command(async () => {
    await sharing('stop');
    say('已停用本机分享');
  });
  async function copyText(s) {
    if (!(await window.runtime.ClipboardSetText(s))) throw Error('复制失败');
    say('已复制');
  }
  sharePanel
    .querySelectorAll('.box button')
    .forEach(
      (b) =>
        (b.onclick = command(() =>
          copyText(b.previousElementSibling.textContent),
        )),
    );
  all.onclick = command(() =>
    copyText(
      Array.from(
        sharePanel.querySelectorAll('.box .between'),
        (e) =>
          e.firstElementChild.textContent +
          '：' +
          e.querySelector('b').textContent,
      ).join('\n'),
    ),
  );
  paste.onclick = command(async () => {
    let s = await window.runtime.ClipboardGetText();
    let m = s?.match(
      /IP\s*地址[：:]\s*([\d.]+)\s*端口[：:]\s*(\d+)\s*配对码[：:]\s*(\S+)/,
    );
    if (!m) return say('未识别到分享信息');
    ip.value = m[1];
    port.value = m[2];
    code.value = m[3];
  });
  const chooser = $('workspaceChooser'), choices = $('workspaceChoices'), status = $('chooseStatus');
  const close = chooser.querySelector('.heading button');
  close.onclick = () => chooser.close();
  chooser.oncancel = (event) => { if (busy) event.preventDefault(); };
  chooser.addEventListener('close', () => pick.classList.remove('active'));
  chooser.querySelector('.add').onclick = () => { chooser.close(); edit(-1); };
  function choose(open) {
    return command(async () => {
      home();
      apply(await call('list'));
      if (open && items.length === 1) return call('open', {key: ''});
      chooser.classList.toggle('from-picker', !open);
      $('chooseTitle').textContent = open ? '打开工作台' : '选择工作台';
      choices.replaceChildren();
      status.textContent = '';
      const snapshot = items;
      const mounted = snapshot.filter(a => a[6]);
      function summary() {
        const total = mounted.length, online = mounted.filter(a => a[7] === 'online').length;
        $('mountSummary').textContent = '已挂载 ' + total + ' 台 · ' + (total ?
          online + ' 在线 · ' + mounted.filter(a => a[7] === 'offline').length + ' 离线' : '独立使用');
      }
      summary();
      items.forEach((item, i) => {
        const line = document.createElement('div');
        line.className = 'choice-line';
        const row = document.createElement('button');
        row.type = 'button';
        row.className = 'entry' + (i === current ? ' chosen' : '');
        row.setAttribute('aria-pressed', String(i === current));
        row.innerHTML = info(i) + '<span class="muted"></span>';
        fill(row, i);
        if (item[6]) row.querySelector('small').textContent = '映射端口 ' + item[2] + ' · 服务 ' + item[6].port;
        const action = i === current ? '✓ 当前' : open ? '打开' : '选择';
        row.disabled = i !== 0 || !state.running;
        row.lastChild.textContent = i ? '检测中' : row.disabled ? '已停止' : action;
        if (i) {
          api.Workspace(JSON.stringify({action:'probe', key:item[3]})).then(raw =>
            JSON.parse(raw).status).catch(() => 'offline').then(value => {
              if (snapshot !== items) return;
              item[7] = value === 'online' ? value : 'offline';
              row.disabled = value !== 'online';
              row.querySelector('.dot').classList.toggle('off', row.disabled);
              row.lastChild.textContent = row.disabled ? (value === 'legacy' ? '需更新' : '离线') : action;
              if (i === current) pick.querySelector('.dot').classList.toggle('off', row.disabled);
              summary();
            });
        }
        row.onclick = async () => {
          if (busy || row.disabled) return;
          status.textContent = '正在验证工作台…';
          close.disabled = true;
          try {
            const key = item[3];
            if (key !== items[current][3]) apply(await call('select', {key}));
            if (open) await call('open', {key});
            chooser.close();
          } catch (err) {
            status.textContent = String(err?.message || err);
          } finally {
            close.disabled = false;
          }
        };
        line.append(row);
        if (i && !item[6]) {
          const manage = document.createElement('button');
          manage.className = 'ico';
          manage.title = '编辑或删除';
          manage.textContent = '···';
          manage.onclick = () => { chooser.close(); edit(i); };
          line.append(manage);
        }
        choices.append(line);
      });
      chooser.showModal();
      (choices.querySelector('.chosen:enabled') || choices.querySelector('button:enabled') || close).focus();
    });
  }
  pick.onclick = choose(false);
  $('open').onclick = choose(true);
  veil
    .querySelectorAll('[data-i=x],.actions button.btn:not(.primary)')
    .forEach((b) => (b.onclick = home));
  document.addEventListener('click', (e) => {
    if (e.target === veil) home();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') home();
  });

  const today = new Date();
  today.setHours(0, 0, 0, 0);
  function shift(d, n) {
    let x = new Date(d);
    x.setDate(x.getDate() + n);
    return x;
  }
  let endDay = shift(today, 1),
    monthDate;
  const lastDay = shift(today, 359);
  function closeCal() {
    calendar.hidden = true;
    dateBtn.setAttribute('aria-expanded', 'false');
  }
  function selectDay(d) {
    endDay = d;
    dateLabel.textContent =
      d.getFullYear() + '年' + (d.getMonth() + 1) + '月' + d.getDate() + '日';
    closeCal();
  }
  function showMonth(d) {
    monthDate = new Date(d.getFullYear(), d.getMonth(), 1);
    const y = monthDate.getFullYear(),
      m = monthDate.getMonth();
    monthLabel.textContent = y + '年 ' + (m + 1) + '月';
    prevMonth.disabled = monthDate <= today;
    nextMonth.disabled = new Date(y, m + 1, 1) > lastDay;
    days.innerHTML = Array.from(
      '一二三四五六日',
      (c) => '<span>' + c + '</span>',
    ).join('');
    for (let i = 1; i <= new Date(y, m + 1, 0).getDate(); i++) {
      let day = new Date(y, m, i),
        b = document.createElement('button');
      b.textContent = i;
      b.disabled = day < today || day > lastDay;
      if (i === 1) b.style.gridColumn = ((day.getDay() + 6) % 7) + 1;
      if (+day === +today) b.classList.add('today');
      if (+day === +endDay) b.classList.add('selected');
      b.onclick = command(() => sharing('date', day));
      days.append(b);
    }
  }
  prevMonth.onclick = () =>
    showMonth(new Date(monthDate.getFullYear(), monthDate.getMonth() - 1, 1));
  nextMonth.onclick = () =>
    showMonth(new Date(monthDate.getFullYear(), monthDate.getMonth() + 1, 1));
  dateBtn.onclick = () => {
    if (!calendar.hidden) return closeCal();
    showMonth(endDay);
    calendar.hidden = false;
    dateBtn.setAttribute('aria-expanded', 'true');
  };
  selectDay(endDay);
  document.addEventListener(
    'click',
    (e) => {
      if (!dateRow.contains(e.target)) closeCal();
    },
    true,
  );
  document.addEventListener(
    'keydown',
    (e) => {
      if (e.key === 'Escape' && !calendar.hidden) {
        e.stopImmediatePropagation();
        closeCal();
        dateBtn.focus();
      }
    },
    true,
  );

  let last = '';
  function refresh() {
    const key = [state.running, state.lanUrl, state.url].join('|');
    if (last === key || busy || chooser.open) return;
    last = key;
    command(async () => {
      try {
        apply(await call('list'));
      } catch (err) {
        last = '';
        throw err;
      }
    })();
  }
  window.runtime.EventsOn('launcher:state', () => {
    refresh();
    if (items.length > 1) $('open').disabled = false;
  });
  refresh();
  window.addEventListener('workspace-ready', refresh);
  window.addEventListener('focus', () => {
    if (veil.hidden && !chooser.open) { last = ''; refresh(); }
  });
});
