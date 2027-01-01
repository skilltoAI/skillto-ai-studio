window.addEventListener('DOMContentLoaded', () => {
  const api = window.go?.main?.Launcher;
  if (!api) return;
  const [
    pick,
    menu,
    local,
    saved,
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
    'pick menu local saved veil addPanel sharePanel formTitle del alias ip port code paste pairBtn secret renew revoke all dateRow dateBtn dateLabel calendar prevMonth nextMonth monthLabel days'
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
    menu.hidden = veil.hidden = true;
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
    items = [{ alias: '本机', url: data.local, key: '' }, ...data.items].map(
      (x) => {
        const u = new URL(x.url);
        return [
          x.alias,
          u.hostname,
          u.port || 80,
          x.key,
          !x.key && !state.running,
        ];
      },
    );
    current = items.findIndex((x) => x[3] === data.active);
    render();
    if (!window.runtime.manualCodexCheck) inspectHost();
    $('open').disabled = !current && !state.running;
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
    pick.innerHTML = info(current) + icon('down');
    fill(pick, current);
    local.innerHTML = saved.innerHTML = '';
    items.forEach((a, i) => {
      let e = document.createElement('div');
      e.className = 'entry ' + (i === current ? 'chosen' : '');
      e.innerHTML =
        info(i) +
        '<span class="muted"></span>' +
        (i === current ? icon('check') : '') +
        (i ? '<button class="ico" title="编辑或删除">···</button>' : '');
      fill(e, i);
      e.onclick = command(async () => {
        if (i === current) return home();
        say('正在验证工作台…');
        apply(await call('select', { key: a[3] }));
        home();
        say('已切换至' + a[0] + ' · 正在检查 Codex MCP');
      });
      if (i)
        e.lastChild.onclick = (ev) => {
          ev.stopPropagation();
          edit(i);
        };
      (i ? saved : local).append(e);
    });
  }

  pick.onclick = () => {
    menu.hidden = !menu.hidden;
    pick.classList.toggle('active', !menu.hidden);
    if (!menu.hidden) probe();
  };
  menu.querySelector('.add').onclick = () => edit(-1);
  async function probe() {
    const snapshot = items;
    for (const item of snapshot.slice(1)) {
      if (menu.hidden || snapshot !== items) return;
      try {
        const result = JSON.parse(
          await api.Workspace(
            JSON.stringify({ action: 'probe', key: item[3] }),
          ),
        );
        if (snapshot !== items || menu.hidden) return;
        item[4] = result.status === 'offline';
        item[5] = result.status === 'legacy';
        const row = saved.children[snapshot.indexOf(item) - 1];
        row.querySelector('.dot').classList.toggle('off', item[4] || item[5]);
        row.querySelector('.muted').textContent = item[4]
          ? '离线'
          : item[5]
            ? '需更新'
            : '';
        if (item === items[current])
          pick
            .querySelector('.dot')
            .classList.toggle('off', item[4] || item[5]);
      } catch {
        return;
      }
    }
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
  $('open').onclick = command(() => call('open'));
  veil
    .querySelectorAll('[data-i=x],.actions button.btn:not(.primary)')
    .forEach((b) => (b.onclick = home));
  document.addEventListener('click', (e) => {
    if (
      e.target === veil ||
      (!menu.hidden &&
        !menu.contains(e.target) &&
        !pick.contains(e.target) &&
        veil.hidden)
    )
      home();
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
    if (last === key || busy) return;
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
    if (current) $('open').disabled = false;
  });
  refresh();
  window.addEventListener('workspace-ready', refresh);
});
