const ALL_SLIDES = [
  { tab: "表格", title: "多媒体表格", img: "studio-media-table", path: "table", desc: "知识库、项目、表三级管理素材。图片与视频直接入表，评分和标签供 AI 检索。" },
  { tab: "标签", title: "字段与标签", img: "studio-tables", path: "table", desc: "字段筛选、显示字段、标签与人工评分，并记录每条数据的采集来源与整理规则。" },
  { tab: "Motion", title: "Motion 模版", img: "studio-motion-gallery", path: "motion", desc: "模版库支持语义搜索、评分与收藏，按画幅和运行次数筛选后直接套用。" },
  { tab: "视频制作", title: "视频制作", img: "studio-rewrite", path: "rewrite", desc: "对标稿件按版本迭代，查看原视频来源，迭代文案与分镜。" },
  { tab: "分镜", title: "Motion 分镜表", img: "studio-storyboard", path: "rewrite", desc: "每个镜头的口播文案、画面动效与评分，在同一张表里协同完成。" },
];
let SLIDES = ALL_SLIDES;
const $ = id => document.getElementById(id);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
const hero = document.querySelector('.hero');
const dialog = $('pairDlg');
const tabs = $('tabs');
let state = {phase: 'starting', running: false, url: ''};
let slide = 0;
let slideTimer;
let toastTimer;
let currentCode;
let requestingPair = false;

function toast(message) {
  $('toast').hidden = false;
  $('toast').textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 4400);
}

function command(action, reportError = toast) {
  return async () => {
    try { await action(); }
    catch (error) { reportError(String(error?.message || error)); }
  };
}

function render(next) {
  state = next;
  const busy = ['starting', 'stopping'].includes(next.phase);
  $('win').dataset.state = next.phase;
  $('status').textContent = {
    starting: '正在启动服务…', stopping: '正在关闭服务…',
    running: '服务正在运行', stopped: '服务已关闭', error: '操作未完成',
  }[next.phase];
  const seconds = Math.max(0, next.uptime || 0);
  const elapsed = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map(value => String(value).padStart(2, '0')).join(':');
  $('detail').textContent = next.error || (next.running
    ? [next.url, 'PID ' + next.pid, elapsed].join(' · ')
    : busy ? '请稍候' : '数据保留在本地，可随时重新启动');
  $('detail').title = $('detail').textContent;
  $('powerText').textContent = next.running ? '关闭本机服务' : '启动本机服务';
  $('power').classList.toggle('danger', next.running);
  $('power').classList.toggle('go', !next.running && !busy);
  $('power').disabled = busy;
  for (const id of ['open', 'users', 'pairBtn']) $(id).disabled = !next.running || busy;
  $('copy').disabled = !next.running;
  $('sourceLocal').disabled = !next.running || busy;
  $('networkBtn').textContent = next.networkMode === 'local' ? '仅限本机' : '局域网模式';
  const locked = next.running || busy;
  $('networkAddress').disabled = locked;
  $('saveNetwork').disabled = locked;
  $('copyLan').hidden = !next.running || !next.lanUrl;
  $('localWorkbench').hidden = !next.running || !next.lanUrl;
  $('networkUrl').textContent = next.lanUrl || '';
  $('networkHint').textContent = next.networkWarning || (next.running && next.networkMode === 'auto' && !next.lanUrl
    ? '未检测到局域网地址。连接 Wi-Fi 或网线后，请重新启动服务。'
    : locked
    ? '切换模式前，请先在主窗口关闭服务。局域网设备首次打开时需输入网页配对码。'
    : '自动模式在每次启动时选择已连接的网卡。保存后，点击主窗口的「启动服务」。');
  document.querySelector('.top-meta').textContent = next.version ? 'STUDIO · v' + next.version : 'STUDIO';
  $('frameUrl').textContent = next.url && SLIDES.length ? (next.url + SLIDES[slide].path).replace(/^https?:\/\//, '') : '';
  window.dispatchEvent(new Event('workspace-ready'));
  if (!next.running && dialog.open) dialog.close();
}

function scheduleSlide() {
  clearTimeout(slideTimer);
  const paused = document.hidden || !document.hasFocus() || reducedMotion.matches || dialog.open ||
      hero.matches(':hover') || hero.contains(document.activeElement);
  hero.classList.toggle('paused', paused);
  if (paused || SLIDES.length < 2) return;
  slideTimer = setTimeout(() => selectSlide(slide + 1), 5000);
}

function selectSlide(index, focus = false) {
  slide = (index + SLIDES.length) % SLIDES.length;
  const item = SLIDES[slide];
  $('slideNo').textContent = String(slide + 1).padStart(2, '0');
  $('slideTitle').textContent = item.title;
  $('slideDesc').textContent = item.desc;
  $('slideImg').src = 'assets/' + item.img + '.png';
  $('slideImg').alt = item.title + '界面截图';
  if (!reducedMotion.matches) {
    $('frame').getAnimations().forEach(animation => animation.cancel());
    $('frame').animate([{opacity: 0.3}, {opacity: 1}], {duration: 240});
  }
  $('frameUrl').textContent = state.url ? (state.url + item.path).replace(/^https?:\/\//, '') : '';
  [...tabs.children].forEach((button, i) => {
    button.setAttribute('aria-selected', String(i === slide));
    button.tabIndex = i === slide ? 0 : -1;
  });
  if (focus) tabs.children[slide].focus();
  scheduleSlide();
}

function buildTabs() {
  tabs.replaceChildren();
  for (const [index, item] of SLIDES.entries()) {
    const button = document.createElement('button');
    button.type = 'button';
    button.setAttribute('role', 'tab');
    button.textContent = item.tab;
    button.onclick = () => selectSlide(index);
    button.onkeydown = event => {
      const next = {ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: SLIDES.length - 1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      selectSlide(next, true);
    };
    tabs.append(button);
  }
}
buildTabs();
for (const event of ['mouseenter', 'mouseleave', 'focusin', 'focusout']) {
  hero.addEventListener(event, () => setTimeout(scheduleSlide, 0));
}
document.addEventListener('visibilitychange', scheduleSlide);
window.addEventListener('focus', scheduleSlide);
window.addEventListener('blur', scheduleSlide);
reducedMotion.addEventListener('change', scheduleSlide);
selectSlide(0);

window.addEventListener('DOMContentLoaded', () => {
  const api = window.go?.main?.Launcher;
  const desktop = window.runtime;
  if (!api || !desktop) {
    render({...state, phase: 'error', error: '无法连接启动器，请重启程序'});
    return;
  }
  desktop.EventsOn('launcher:state', render);
  command(async () => render(await api.State()))();
  $('minimize').onclick = desktop.WindowMinimise;
  $('closeWindow').onclick = desktop.Quit;
  $('power').onclick = command(() => state.running ? api.Stop() : api.Start());

  const network = $('networkDlg');
  $('networkBtn').onclick = command(async () => {
    const addresses = await api.NetworkAddresses();
    const select = $('networkAddress');
    select.replaceChildren(new Option('局域网 · 自动选择网卡（默认）', 'auto'), new Option('仅限本机', 'local'));
    for (const item of addresses) {
      select.add(new Option(item.adapter + ' · ' + item.address, item.address));
    }
    if (state.lanAddress && !addresses.some(item => item.address === state.lanAddress)) {
      select.add(new Option(state.lanAddress + '（网卡未连接）', state.lanAddress));
    }
    select.value = state.networkMode === 'manual' ? state.lanAddress : state.networkMode || 'auto';
    network.showModal();
  });
  setupExternalDomains(api, desktop, toast);
  const sources = $('sourcesDlg');
  async function refreshSource() {
    const result = await api.WorkbenchSource();
    $('sourceAddress').value = result.url || '';
    $('sourceCode').value = '';
    $('sourceCode').placeholder = result.hasCode ? '已保存，留空保留' : '可选';
    $('sourceCopy').disabled = !result.hasCode;
    $('sourceOpen').disabled = $('sourceForget').disabled = !result.url;
    $('sourceLocal').disabled = !state.running;
    $('sourceStatus').textContent = result.hasCode ? '已加密保存配对码，打开此来源时自动登录。' : '';
  }
  $('sourcesBtn').onclick = command(async () => {
    await refreshSource();
    if (!sources.open) sources.showModal();
  });
  const sourceCommand = action => command(action, message => { $('sourceStatus').textContent = message; });
  $('sourceSave').onclick = sourceCommand(async () => {
    await api.SaveWorkbenchSource($('sourceAddress').value, $('sourceCode').value);
    await refreshSource();
    $('sourceStatus').textContent = '已保存局域网工作台连接。';
  });
  $('sourceForget').onclick = sourceCommand(async () => {
    await api.ForgetWorkbenchSource();
    await refreshSource();
    $('sourceStatus').textContent = '已删除本机保存的连接。';
  });
  $('sourceCopy').onclick = sourceCommand(async () => {
    await api.CopySavedPairCode();
    $('sourceStatus').textContent = '已复制配对码，可在浏览器配对页粘贴。';
  });
  $('sourceOpen').onclick = sourceCommand(async () => {
    $('sourceStatus').textContent = '正在连接局域网工作台…';
    await api.OpenLANWorkbench();
    $('sourceStatus').textContent = '已在默认浏览器中打开局域网工作台。';
  });
  $('sourceLocal').onclick = sourceCommand(api.OpenLocalWorkbench);
  $('sourceClose').onclick = () => sources.close();
  sources.addEventListener('close', () => { $('sourceCode').value = ''; });
  $('networkClose').onclick = () => network.close();
  $('localWorkbench').onclick = command(api.OpenLocalWorkbench);
  $('saveNetwork').onclick = command(async () => {
    const value = $('networkAddress').value;
    const manual = value !== 'auto' && value !== 'local';
    await api.SetNetwork(manual ? 'manual' : value, manual ? value : '');
    network.close();
    toast('网络设置已保存');
  });
  $('copyLan').onclick = command(async () => {
    if (!await desktop.ClipboardSetText(state.lanUrl)) throw new Error('无法复制地址');
    toast('已复制局域网工作台地址');
  });
  const featureDlg = $('featureDlg');
  $('features').onclick = () => {
    featureDlg.querySelector('iframe').src = 'features.html';
    featureDlg.showModal();
  };
  async function refreshFeatures() {
    const info = JSON.parse(await api.WorkPreferences(JSON.stringify({action:'navigation'})));
    const map = {table:'tables',motion:'motions',rewrite:'rewrites'};
    SLIDES = ALL_SLIDES.filter(item => info.groups === null || info.views.includes(item.tab === '分镜' ? 'storyboard' : map[item.path]));
    const recording = info.groups === null || info.views.includes('beam') || info.groups.includes('edit');
    $('rec3d').hidden = !recording;
    hero.hidden = !SLIDES.length && !recording;
    buildTabs();
    if (SLIDES.length) selectSlide(0); else clearTimeout(slideTimer);
    $('users').hidden = info.groups !== null && !info.groups.includes('social');
  }
  command(refreshFeatures)();
  window.addEventListener('work-preferences', command(refreshFeatures));
  window.addEventListener('focus', command(refreshFeatures));
  $('users').onclick = command(api.OpenBrowserUsers);
  $('copy').onclick = command(async () => {
    if (!await desktop.ClipboardSetText(state.url)) throw new Error('无法复制地址');
    toast('已复制工作台地址');
  });
  $('rec3d').onclick = command(async () => {
    $('rec3d').disabled = true;
    try { await api.OpenBeam(); }
    catch (error) {
      if (!String(error).includes('BEAM_SETUP_REQUIRED')) throw error;
      const version = state.version;
      $('beamPrompt').value = '在 Codex、Claude Code 或 WorkBody 中打开 Skillto.ai Studio 项目目录。'
        + '请从 https://github.com/skilltoAI/skillto-ai-studio 获取对应当前工作台'
        + (version ? ' v' + version : '版本') + '的官方源码，按 apps/stass/README.md 构建并安装 Windows x64 完整版。'
        + '等后台任务完成并停止工作台，保留现有实例及数据。安装后验证「3D 录屏」。';
      $('beamSetup').showModal();
    }
    finally { setTimeout(() => { $('rec3d').disabled = false; }, 1500); }
  });
  $('copyBeamPrompt').onclick = command(async () => {
    if (!await desktop.ClipboardSetText($('beamPrompt').value)) throw new Error('无法复制提示词');
    $('beamSetup').close();
    toast('已复制安装提示词');
  });
  const pairCall = async payload => JSON.parse(await api.ManagePairCodes(JSON.stringify(payload)));
  const username = $('pairUsername');
  const amount = $('pairAmount');
  const unit = $('pairUnit');
  const origin = $('pairOrigin');
  function updatePairRules() {
    const rules = $('pairRules');
    if (!origin.value) {
      rules.textContent = '请先配置局域网或 HTTPS 访问地址。';
    } else if (origin.value.startsWith('http://')) {
      rules.textContent = '同一码可供多台设备配对，有效期从签发时计算，最长 12 个月。停用会使已配对的浏览器退出。';
    } else {
      rules.textContent = 'HTTPS 地址使用一次性配对码。所选有效期用于领取，配对后可访问 12 小时。';
    }
  }
  origin.onchange = updatePairRules;
  unit.onchange = () => { amount.max = unit.selectedOptions[0].dataset.max; };
  function pairDuration() {
    if (!amount.reportValidity()) throw new Error('请输入 1–' + amount.max + ' 的整数有效期');
    return {amount: Number(amount.value), unit: unit.value};
  }
  function pairDetails(entry) {
    const expiry = new Date((entry.expiresAt ?? (Date.now() / 1000 + entry.expiresIn)) * 1000).toLocaleString('zh-CN', {hour12: false});
    return [entry.username, entry.origin, entry.reusable ? '可重复配对' : '一次性',
      entry.active ? '已激活' : '已停用', '到期 ' + expiry]
      .filter(Boolean).join(' · ');
  }
  async function refreshPairs() {
    const result = await pairCall({action: 'list'});
    const previousOrigin = origin.value;
    origin.replaceChildren(...result.origins.map(url => new Option(url, url)));
    if (result.origins.includes(previousOrigin)) origin.value = previousOrigin;
    $('issuePair').disabled = !origin.value;
    updatePairRules();
    const entries = result.codes.map(entry => {
      const row = document.createElement('li');
      const address = document.createElement('span');
      address.textContent = pairDetails(entry) + ' · 编号 ' + entry.id.slice(-6);
      const toggle = document.createElement('button');
      toggle.className = 'btn';
      toggle.textContent = entry.active ? '停用' : '激活';
      toggle.onclick = command(async () => {
        await pairCall({action: 'update', id: entry.id, active: !entry.active});
        await refreshPairs();
      });
      const extend = document.createElement('button');
      extend.className = 'btn';
      extend.textContent = '更新有效期';
      extend.onclick = command(async () => {
        await pairCall({action: 'update', id: entry.id, active: entry.active, duration: pairDuration()});
        await refreshPairs();
      });
      row.append(address, toggle, extend);
      return row;
    });
    if (!entries.length && result.origins.length) {
      const empty = document.createElement('li');
      empty.textContent = '暂无配对码';
      entries.push(empty);
    }
    $('pairList').replaceChildren(...entries);
    const current = currentCode && result.codes.find(entry => entry.id === currentCode.id);
    if (!current) currentCode = undefined;
    $('pairSecret').hidden = !currentCode;
    $('copyPair').disabled = !current?.active;
    $('pairTime').textContent = current ? pairDetails(current) : '';
    dialog.querySelector('.code').textContent = currentCode?.code || '';
  }
  $('legacyPair').onclick = command(async () => {
    if (requestingPair || dialog.open) return;
    requestingPair = true;
    try {
      await refreshPairs();
      if (state.running) dialog.showModal();
      scheduleSlide();
    } finally {
      requestingPair = false;
    }
  });
  $('issuePair').onclick = command(async () => {
    username.value = username.value.trim();
    if (!username.reportValidity()) return;
    currentCode = await pairCall({action: 'issue', origin: origin.value, username: username.value,
      duration: pairDuration()});
    await refreshPairs();
  });
  $('refreshPairs').onclick = command(refreshPairs);
  $('copyPair').onclick = command(async () => {
    await refreshPairs();
    if (!currentCode || $('copyPair').disabled) return;
    if (!await desktop.ClipboardSetText(currentCode.code)) throw new Error('无法复制配对码');
    toast('已复制配对码');
  });
  dialog.querySelector('[data-close]').onclick = () => dialog.close();
  dialog.addEventListener('close', () => {
    dialog.querySelector('.code').textContent = '';
    currentCode = undefined;
    scheduleSlide();
  });
});
