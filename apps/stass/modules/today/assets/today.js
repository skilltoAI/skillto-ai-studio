import {api, team, el, link, button, status, showError, empty, panel, heading, root, content, signal, home,
  dayKey, dayObject, offsetDay, dateTime, clock, shortDate, fromInput, url, itemUrl, avatar, mediaUrl,
  field, input, select, memberOptions, priorityOptions, statusOptions, serialBadge, timeline, actionForm} from './today-common.js';

const params = new URLSearchParams(location.search);
const settingsPage = params.get('section') === 'settings';
const detail = location.pathname.match(/\/today\/item\/([0-9a-f-]+)$/)?.[1];
const view = location.pathname.endsWith('/today/gantt') ? 'gantt' : detail ? 'item' :
  params.get('view') || (settingsPage ? 'quick' : 'overview');
const stages = ['backlog', 'doing', 'done'];
const names = {overview: '今日概览', daily: '日报', weekly: '周报', backlog: 'Backlog', doing: '进行中', done: '已完成',
  board: '看板', calendar: '日程安排', gantt: '甘特图', team: '团队成员', trash: '已删除事项'};
const icons = {overview: '☼', daily: '≡', weekly: '▦', backlog: '▱', doing: '◉', done: '✓',
  board: '▥', calendar: '□', gantt: '▤', team: '♙', trash: '−'};
const settingsNames = {quick: '常用入口', team: '团队成员', options: '优先级与状态'};
const state = {settings: null, members: [], memberMap: new Map(), refresh: null};
let date = params.get('date');
let mine = false;
let overviewRequest = 0;
const boardInstances = [];

function sidebar() {
  const nav = root.querySelector('.today-side');
  const navLink = (id, label, href) => {
    const entry = link(el('span', {}, !settingsPage && el('i', {'aria-hidden': 'true'}, icons[id]), label), href);
    entry.setAttribute('aria-label', label);
    if (id === view || id === 'overview' && detail) entry.setAttribute('aria-current', 'page');
    return entry;
  };
  const caption = el('div', {class: 'today-side-title'}, settingsPage ? '设置' : '今日',
    !settingsPage && button('+', () => createItem(), 'today-plain', {'aria-label': '新建事项'}));
  nav.append(caption);
  if (settingsPage) {
    nav.append(navLink('quick', '常用入口', url('quick', true)), navLink('features', '组件与技能', home + 'features.html'),
      navLink('team', '团队成员', url('team', true)), navLink('options', '优先级与状态', url('options', true)),
      navLink('browser', '浏览器用户', home + 'browser-users'), navLink('about', '关于', home + 'about'));
    return;
  }
  const groups = [['', 'overview', 'daily', 'weekly'], ['事项', 'backlog', 'doing', 'done', 'board'],
    ['时间', 'calendar', 'gantt'], ['团队', 'team'], ['归档', 'trash']];
  for (const [label, ...entries] of groups) {
    if (label) nav.append(el('div', {class: 'today-side-group'}, label));
    for (const id of entries) nav.append(navLink(id, names[id], url(id)));
  }
}

async function editBody(id, trigger) {
  try {
    const {openItemEditor} = await import('./today-item.js');
    await openItemEditor(id, state, trigger);
  } catch (error) { showError(error); }
}

function createItem(defaultStage = 'backlog') {
  if (!state.settings || root.querySelector('dialog[open]')) return;
  const priorities = priorityOptions(state.settings);
  actionForm('新建事项', [
    field('标题', input('title', '', {required: true, maxLength: 300, autofocus: true})),
    field('状态', select('status', statusOptions(state.settings), {backlog:'not_started', doing:'in_progress', done:'success'}[defaultStage])),
    field('优先级', select('priority', priorities, state.settings.priorities.includes('P2') ? 'P2' : priorities[0][0])),
    field('责任人', select('assigneeId', memberOptions(state.members), '')),
    field('开始时间', input('startAt', '', {type: 'datetime-local'})),
    field('截止时间', input('deadline', '', {type: 'datetime-local'})),
  ], async (values, dialog) => {
    const valuesByName = Object.fromEntries(values);
    const result = await api('create_item', {...valuesByName, assigneeId: valuesByName.assigneeId || null,
      startAt: fromInput(valuesByName.startAt), deadline: fromInput(valuesByName.deadline)});
    if (view === 'item' || view === 'team' || view === 'trash') location.href = itemUrl(result.item.id);
    else {
      await state.refresh?.().catch(showError);
      dialog.addEventListener('close', () => editBody(result.item.id), {once: true});
    }
    status('事项已创建');
  }, '创建');
}

function teamMember(id) { return state.memberMap.get(id); }
function statusMark(item) {
  const marks = {not_started: '○', research: '◌', in_progress: '◐', blocked: '◕', success: '✓', failed: '×', cancelled: '⊘'};
  return el('span', {class: 'today-state state-' + item.status, title: state.settings.statusLabels[item.status],
    'aria-label': state.settings.statusLabels[item.status]}, marks[item.status] || '○');
}
function priority(value) { return el('span', {class: 'today-priority priority-' + value}, value); }

async function mutateMove(item, stage, options, statusValue) {
  try {
    await api('move_item', {id: item.id, revision: item.revision, stage, ...options, ...(statusValue ? {status: statusValue} : {})});
  } catch (error) {
    if (error.status === 409) await state.refresh?.();
    throw error;
  }
  await state.refresh?.();
  status('事项已移动');
}
function move(item, stage, options = {}) {
  if (stage === 'done' && item.stage !== 'done') {
    actionForm('选择完成结果', [field('结果', select('result', statusOptions(state.settings)
      .filter(([key]) => ['success', 'failed', 'cancelled'].includes(key)), 'success'))],
    data => mutateMove(item, stage, options, data.get('result')), '移动');
  } else {
    mutateMove(item, stage, options, stage === item.stage ? item.status : null).catch(showError);
  }
}
function sendMenu(item) {
  const menu = el('details', {class: 'today-send'}, el('summary', {'aria-label': '发送到 ' + item.title}, '发送到…'));
  const list = el('div', {class: 'today-send-list'});
  for (const stage of stages.filter(id => id !== item.stage)) {
    list.append(button(names[stage], () => {
      menu.open = false;
      move(item, stage);
    }));
  }
  menu.append(list);
  return menu;
}
function itemCard(item, {compact = false, useHistory = false, board = false} = {}) {
  const deleted = Boolean(item.deletedAt);
  const row = el('article', {class: 'today-row' + (board ? ' today-board-card' : ''), 'data-id': item.id});
  const assignee = teamMember(item.assigneeId);
  const overdue = item.stage !== 'done' && item.deadline && new Date(item.deadline) < new Date();
  const title = deleted ? el('strong', {}, item.title) : link(item.title, itemUrl(item.id), 'today-item-title');
  const label = el('div', {class: 'today-item-label'}, title);
  if (!compact && !board) label.append(el('small', {}, state.settings.statusLabels[item.status],
    item.blockerReason ? ' · ' + item.blockerReason : ''));
  const header = el('div', {class: 'today-row-head'},
    board && el('span', {class: 'today-drag', title: '拖动排序', 'aria-hidden': 'true'}, '⠿'),
    statusMark(item), priority(item.priority), label, avatar(assignee),
    item.deadline && el('time', {class: overdue ? 'today-overdue' : '', dateTime: item.deadline}, dateTime(item.deadline)),
    !deleted && button('编辑正文', event => editBody(item.id, event.currentTarget), 'today-edit-body',
      {'aria-label': '编辑正文 ' + item.title}));
  row.append(header);
  if (board || !compact) row.append(el('div', {class: 'today-row-meta'}, serialBadge(item.serial),
    deleted ? button('恢复', async () => {
      try {
        await api('restore_item', {id: item.id, revision: item.revision});
        await state.refresh();
        status('事项已恢复');
      } catch (error) { showError(error); }
    }) : sendMenu(item)));
  if (!deleted) row.addEventListener('keydown', event => {
    if (!event.altKey || !['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    const stage = stages[stages.indexOf(item.stage) + (event.key === 'ArrowLeft' ? -1 : 1)];
    if (stage) {
      event.preventDefault();
      move(item, stage);
    }
  }, {signal});
  if (useHistory && !deleted) {
    const details = el('details', {class: 'today-row-history'}, el('summary', {}, '修改记录'));
    const historySlot = el('div', {});
    details.append(historySlot);
    const show = entries => historySlot.replaceChildren(entries.length ?
      timeline(entries, state.settings, state.memberMap) : empty('暂无修改记录'));
    if (item.history) show(item.history);
    else details.addEventListener('toggle', async () => {
      if (!details.open || historySlot.children.length) return;
      try { show((await api('item_history', {id: item.id, limit: 3})).history); }
      catch (error) { historySlot.replaceChildren(empty(error.message)); }
    });
    row.append(details);
  }
  return row;
}

function isoWeek(value) {
  const date = new Date(Date.UTC(value.getFullYear(), value.getMonth(), value.getDate()));
  date.setUTCDate(date.getUTCDate() + 4 - (date.getUTCDay() || 7));
  const year = new Date(Date.UTC(date.getUTCFullYear(), 0, 1));
  return Math.ceil(((date - year) / 86400000 + 1) / 7);
}

function weekStrip(data) {
  const choose = value => { date = value; state.refresh().catch(showError); };
  const dates = data.week.map(entry => {
    const day = dayObject(entry.date);
    const toggle = button(el('span', {}, '日一二三四五六'[day.getDay()], el('strong', {}, day.getDate()),
      el('i', {class: entry.overdue ? 'overdue' : '', hidden: !entry.due})), () => choose(entry.date),
    'today-day' + (entry.date === data.today ? ' is-today' : ''),
    {'aria-pressed': entry.date === data.date ? 'true' : 'false', 'aria-label': entry.date + '，' + entry.due + ' 项截止'});
    return toggle;
  });
  return el('nav', {class: 'today-week', 'aria-label': '本周日期'},
    button('‹', () => choose(offsetDay(data.date, -7)), 'today-plain', {'aria-label': '上一周'}),
    el('div', {class: 'today-week-dates'}, dates),
    button('›', () => choose(offsetDay(data.date, 7)), 'today-plain', {'aria-label': '下一周'}));
}
function miniGantt(data) {
  const dates = data.week.map(entry => entry.date);
  const rows = data.gantt.items.slice(0, 8).map(item => {
    const start = dayKey(item.startAt || item.deadline);
    const finish = dayKey(item.deadline || item.startAt);
    const cells = dates.map(value => {
      const active = value >= start && value <= finish;
      const klass = active ? 'mini-bar state-' + item.status : '';
      return el('span', {class: klass + (value === data.today ? ' today-column' : '')}, active && !item.startAt ? '◆' : '');
    });
    return el('div', {class: 'today-mini-row'}, link(item.title, itemUrl(item.id)), cells);
  });
  return panel(el('h2', {}, '本周'), el('div', {class: 'today-mini'},
    el('div', {class: 'today-mini-row'}, el('small', {}, '事项'), dates.map(key => el('small', {}, key.slice(8)))),
    rows.length ? rows : empty('暂无本周排期')),
  el('div', {class: 'today-panel-foot'}, link('展开甘特图 →', url('gantt'))));
}
function scheduleRows(data) {
  const entries = [...data.calendar.events, ...data.calendar.milestones].sort((a, b) => a.start.localeCompare(b.start));
  const rows = [];
  let nowShown = false;
  for (const entry of entries) {
    if (!nowShown && data.date === data.today && entry.start >= data.now) {
      rows.push(el('li', {class: 'today-now'}, '现在 ' + clock(data.now)));
      nowShown = true;
    }
    const title = (entry.kind === 'deadline' ? '截止 · ' : entry.kind === 'start' ? '开始 · ' : '') + entry.title;
    rows.push(el('li', {class: 'today-schedule-row' + ((entry.end || entry.start) < data.now ? ' is-past' : '')},
      el('time', {dateTime: entry.start}, entry.allDay ? '全天' : clock(entry.start)),
      entry.itemId ? link(title, itemUrl(entry.itemId)) : el('span', {}, title), entry.location && el('small', {}, entry.location)));
  }
  if (rows.length && !nowShown && data.date === data.today) {
    rows.push(el('li', {class: 'today-now'}, '现在 ' + clock(data.now)));
  }
  return rows.length ? el('ol', {class: 'today-schedule'}, rows) : empty('当天暂无日程');
}
function overviewWidget(title, count, target, children) {
  return panel(el('h2', {}, title, el('small', {}, count)), el('div', {class: 'today-panel-link'}, link('查看全部 →', url(target))), children);
}

async function overview() {
  const request = ++overviewRequest;
  const data = await api('overview', {date, mine});
  if (request !== overviewRequest) return;
  date = data.date;
  const selected = dayObject(date);
  const scope = el('div', {class: 'today-segment'},
    button('我负责的', () => {
      if (!state.settings.selfMemberId) {
        actionForm('选择本人责任人', [field('责任人', select('member', memberOptions(state.members, null, '请选择')))], async values => {
          if (!values.get('member')) throw new Error('请选择成员');
          const result = await api('update_settings', {revision: state.settings.revision, patch: {selfMemberId: values.get('member')}});
          state.settings = result.settings;
          mine = true;
          await overview();
        });
      } else {
        mine = true;
        overview().catch(showError);
      }
    }, '', {'aria-pressed': String(mine)}),
    button('全部', () => { mine = false; overview().catch(showError); }, '', {'aria-pressed': String(!mine)}));
  const dateTitle = el('header', {class: 'today-overview-head'},
    el('div', {}, el('div', {class: 'today-kicker'}, '今日', serialBadge(data.serial), 'W' + isoWeek(selected)),
      el('h1', {}, (selected.getMonth() + 1) + '月' + selected.getDate() + '日',
        el('span', {}, '周' + '日一二三四五六'[selected.getDay()]))),
    weekStrip(data), el('div', {class: 'today-head-actions'}, scope, button('+ 新建事项', () => createItem(), 'today-primary')));
  const counts = data.metrics;
  const metric = (caption, count, detail, css = '') => el('div', {class: 'today-metric ' + css},
    el('span', {}, caption), el('div', {}, el('strong', {}, count), detail));
  const total = counts.doing + counts.completed + counts.backlog;
  const next = data.next;
  const minutes = next ? Math.max(0, Math.ceil((new Date(next.start) - new Date(data.now)) / 60000)) : 0;
  const when = minutes >= 60 ? Math.floor(minutes / 60) + ' 小时 ' + minutes % 60 + ' 分钟后' : minutes + ' 分钟后';
  const ledger = el('section', {class: 'today-ledger', 'aria-label': '今日指标'}, metric('逾期', counts.overdue, null, counts.overdue ? 'today-overdue' : ''),
    metric('今日到期', counts.dueToday), metric('进行中', counts.doing, el('small', {}, '阻塞 ' + counts.blocked)),
    metric('本周完成', counts.completed, el('div', {class: 'today-metric-detail'}, el('small', {}, '/ ' + total),
      el('progress', {'aria-label': '本周完成进度', value: counts.completed, max: total || 1}))),
    el('div', {class: 'today-next'}, el('div', {}, '接下来', next ? ' · ' + when : ''),
      next ? el('div', {}, el('time', {dateTime: next.start}, clock(next.start)), next.itemId ? link(next.title, itemUrl(next.itemId)) : next.title,
        avatar(teamMember(next.assigneeId))) : el('small', {}, '暂无截止事项或日程')));
  const quick = input('title', '', {placeholder: '添加到 Backlog…', required: true, maxLength: 300, 'aria-label': '添加到 Backlog'});
  const add = el('form', {class: 'today-panel-foot today-quick-add', onsubmit: async event => {
    event.preventDefault();
    if (!quick.value.trim()) return;
    quick.disabled = true;
    try {
      await api('create_item', {title: quick.value, assigneeId: mine ? state.settings.selfMemberId : null});
      await overview();
      content.querySelector('.today-quick-add input')?.focus();
      status('已添加到 Backlog');
    } catch (error) { showError(error); quick.disabled = false; }
  }}, el('span', {'aria-hidden': 'true'}, '+'), quick, el('button', {type:'submit'}, '添加'));
  const news = el('section', {class:'today-panel'});
  fetch('/STASS/api/v1/radar/action', {method:'POST',signal,headers:{'Content-Type':'application/json'},
    body:JSON.stringify({action:'today',until:Math.floor(dayObject(offsetDay(date,1)).getTime()/1000)-1})})
    .then(r => r.json()).then(({topics,warnings=[]}) => {
      if (request !== overviewRequest) return;
      news.replaceChildren(el('div',{class:'today-panel-head'},el('h2', {}, '新选题', el('small', {}, topics.length))),
        el('div',{class:'today-panel-link'},link('查看全部 →','/STASS/radar/?filter=new')),
        ...warnings.map(w=>el('p',{class:'radar-news today-muted'},w)),
        ...topics.slice(0,5).map(t=>el('p',{class:'radar-news'},el('small',{},t.notice+'  ·  最高收藏 '+t.top.toLocaleString()),
          link(t.title,'/STASS/radar/?track='+t.track+'&id='+t.id))),
        ...(topics.length?[]:[empty(warnings.length?'待补齐数据后复核新选题':'近 48 小时暂无新增或首次过线选题')]));
    }).catch(()=>{news.textContent='新选题暂时无法加载';});
  const right = el('div', {class: 'today-stack'}, news,
    overviewWidget('Backlog', counts.backlog, 'backlog', [data.backlog.length ? data.backlog.map(item => itemCard(item, {compact: true})) : empty('暂无待开始事项'), add]),
    overviewWidget('今日日程', data.calendar.events.length + data.calendar.milestones.length, 'calendar', scheduleRows(data)),
    overviewWidget('本周已完成', counts.completed, 'done', data.done.length ? data.done.map(item => itemCard(item, {compact: true})) : empty('本周暂无完成事项')));
  const left = el('div', {class: 'today-stack'},
    overviewWidget('进行中', counts.doing, 'doing', data.doing.length ?
      data.doing.map(item => itemCard(item, {useHistory: true})) : empty('暂无进行中的事项')), miniGantt(data));
  content.replaceChildren(dateTitle, ledger, el('div', {class: 'today-overview-grid'}, left, right));
}

function filters(stage, callback) {
  const form = el('form', {class: 'today-filters', onsubmit: event => {
    event.preventDefault();
    callback(Object.fromEntries(new FormData(form))).catch(showError);
  }},
  field('搜索', input('q', '', {type: 'search', placeholder: '标题、内容或标签'})),
  field('优先级', select('priority', [['', '全部'], ...priorityOptions(state.settings, 'P4')])),
  field('责任人', select('assigneeId', [['', '全部'], ...state.members.map(member => [member.id, member.name])])),
  field('状态', select('status', [['', '全部'], ...statusOptions(state.settings).filter(([key]) =>
    stage !== 'backlog' ? (stage !== 'done' ? !['not_started', 'success', 'failed', 'cancelled'].includes(key)
      : ['success', 'failed', 'cancelled'].includes(key)) : key === 'not_started')])),
  field('截止从', input('dueFrom', '', {type: 'date'})), field('截止到', input('dueTo', '', {type: 'date'})),
  el('button', {type: 'submit'}, '筛选'));
  return form;
}

async function itemsPage() {
  const trash = view === 'trash';
  const slot = el('div', {class: 'today-list'});
  let selected = {};
  let cursor = 0;
  let loading = 0;
  async function load(next = selected, nextCursor = cursor) {
    const currentRequest = ++loading;
    const data = await api('list_items', {stage: trash ? null : view, deleted: trash, ...next, cursor: nextCursor, limit: 50});
    if (currentRequest !== loading) return;
    selected = next;
    cursor = nextCursor;
    const rows = data.items.length ? data.items.map(item => itemCard(item, {useHistory: view === 'doing'})) : [empty()];
    const results = view === 'done' ? ['success', 'failed', 'cancelled'].map(key => {
      const cards = data.items.filter(item => item.status === key).map(item => itemCard(item));
      return panel(el('h2', {}, state.settings.statusLabels[key]), cards.length ? cards : empty());
    }) : rows;
    const paging = el('div', {class: 'today-paging'},
      el('span', {}, data.total + ' 项'), button('上一页', () => load(selected, Math.max(0, cursor - 50)).catch(showError), '', {disabled: !cursor}),
      button('下一页', () => load(selected, data.nextCursor).catch(showError), '', {disabled: data.nextCursor == null}));
    slot.replaceChildren(...results, paging);
  }
  state.refresh = () => load();
  content.replaceChildren(heading(names[view], !trash && button('+ 新建事项', () => createItem(view), 'today-primary')),
    !trash ? filters(view, query => load(query, 0)) : '', slot);
  await load();
}

async function boardPage() {
  const {default: Sortable} = await import('./today-sortable-vendor.js');
  const streams = await Promise.all(stages.map(async stage => {
    let cursor = 0;
    const items = [];
    do {
      const result = await api('list_items', {stage, cursor, limit: 200});
      items.push(...result.items);
      cursor = result.nextCursor;
    } while (cursor != null);
    return items;
  }));
  while (boardInstances.length) boardInstances.pop().destroy();
  const byId = new Map(streams.flat().map(item => [item.id, item]));
  const columns = el('div', {class: 'today-board'});
  for (const [index, stage] of stages.entries()) {
    const items = streams[index];
    const list = el('div', {class: 'today-board-list', 'data-stage': stage},
      items.map(item => itemCard(item, {board: true})));
    const section = el('section', {class: 'today-board-col'}, el('header', {},
      el('h2', {}, names[stage], el('small', {}, items.length)),
      button('+', () => createItem(stage), 'today-plain', {'aria-label': '向' + names[stage] + '添加事项'})), list);
    columns.append(section);
    boardInstances.push(Sortable.create(list, {
      group: 'today-board', animation: 130, handle: '.today-drag', draggable: '.today-board-card',
      ghostClass: 'today-dragged', forceFallback: true, fallbackOnBody: true, fallbackTolerance: 4,
      onEnd(event) {
        if (event.from === event.to && event.oldIndex === event.newIndex) return;
        const item = byId.get(event.item.dataset.id);
        const options = {beforeId: event.item.nextElementSibling?.dataset.id, afterId: event.item.previousElementSibling?.dataset.id};
        const originalChildren = Array.from(event.from.children).filter(child => child !== event.item);
        event.from.insertBefore(event.item, originalChildren[event.oldIndex] || null);
        move(item, event.to.dataset.stage, options);
      },
    }));
  }
  content.replaceChildren(heading('看板', button('+ 新建事项', () => createItem(), 'today-primary')), columns);
}
signal.addEventListener('abort', () => {
  while (boardInstances.length) boardInstances.pop().destroy();
}, {once: true});

async function loadPreferences() {
  const [{settings}, {members}] = await Promise.all([api('get_settings'), team('list_members')]);
  state.settings = settings;
  state.members = members;
  state.memberMap = new Map(members.map(member => [member.id, member]));
}

function editMember(member) {
  const upload = input('avatar', '', {type: 'file', accept: 'image/*'});
  actionForm(member ? '编辑成员' : '新增成员', [
    field('姓名', input('name', member?.name, {required: true, maxLength: 100, autofocus: true})),
    field('邮箱', input('email', member?.email, {type: 'email', required: true, maxLength: 254})),
    field('角色', input('role', member?.role, {maxLength: 100})),
    field('头像', upload),
  ], async values => {
    const body = {name: values.get('name'), email: values.get('email'), role: values.get('role')};
    if (upload.files[0]) body.avatarMediaId = (await window.stassMedia.upload(upload.files[0])).mediaId;
    if (member) await team('update_member', {id: member.id, revision: member.revision, patch: body});
    else await team('create_member', body);
    await renderTeam(true).catch(showError);
    status('成员已保存');
  });
}
function changeMember(member, action) {
  const choices = memberOptions(state.members.filter(entry => entry.id !== member.id), null, '未指定');
  const label = {deactivate_member: '停用成员', delete_member: '删除成员', update_member: '恢复成员'}[action];
  actionForm(label, [el('p', {}, member.name), action === 'deactivate_member' &&
    field('转交未完成事项与日程给', select('target', choices))], async values => {
    const common = {id: member.id, revision: member.revision};
    await team(action, {...common, ...(action === 'deactivate_member' ? {transferTo: values.get('target') || null} :
      action === 'update_member' ? {patch: {active: true}} : {})});
    await renderTeam(true).catch(showError);
    status(label + '成功');
  }, label);
}

async function renderTeam(refresh = false) {
  if (refresh) await loadPreferences();
  const head = heading('团队成员', button('+ 新增成员', () => editMember(), 'today-primary'));
  const grid = el('table', {class: 'today-team-table'}, el('thead', {}, el('tr', {},
    ['姓名', '邮箱', '角色', '状态', '操作'].map(label => el('th', {scope: 'col'}, label)))),
  el('tbody', {}, state.members.map(member => el('tr', {class: member.active ? '' : 'inactive'},
    el('td', {}, el('div', {}, avatar(member), member.name)), el('td', {}, member.email), el('td', {}, member.role || '—'),
    el('td', {}, member.active ? '● 在用' : '○ 已停用'),
    el('td', {}, el('div', {class: 'today-table-actions'}, button('编辑', () => editMember(member)),
      member.active ? button('停用', () => changeMember(member, 'deactivate_member')) :
        button('恢复', () => changeMember(member, 'update_member')),
      button('删除', () => changeMember(member, 'delete_member'))))))));
  content.replaceChildren(head, state.members.length ? el('div', {class: 'today-table-wrap'}, grid) : empty('暂无团队成员'));
}

function optionsPage() {
  const {settings} = state;
  const priorities = ['P0', 'P1', 'P2', 'P3', 'P4'];
  const checkboxes = priorities.map(value => el('label', {}, input('priorities', value,
    {type:'checkbox', checked: settings.priorities.includes(value)}), ' ' + value));
  const submit = el('button', {type: 'submit', class: 'today-primary'}, '保存设置');
  const form = el('form', {class: 'today-options', onsubmit: async event => {
    event.preventDefault();
    const data = new FormData(form);
    submit.disabled = true;
    try {
      const result = await api('update_settings', {revision: settings.revision, patch: {
        priorities: data.getAll('priorities'), statusLabels: Object.fromEntries(statusOptions(settings).map(([key]) => [key, data.get(key)])),
        selfMemberId: data.get('selfMemberId') || null, weekStart: Number(data.get('weekStart')), overviewLimit: Number(data.get('overviewLimit')),
      }});
      state.settings = result.settings;
      optionsPage();
      status('设置已保存');
    } catch (error) { showError(error); }
    finally { submit.disabled = false; }
  }},
  panel(el('h2', {}, '优先级'), el('div', {class: 'today-checkboxes'}, checkboxes)),
  panel(el('h2', {}, '状态名称'), el('div', {class: 'today-options-grid'}, statusOptions(settings).map(([key, label]) =>
    field(label, input(key, label, {required: true, maxLength: 24}))))),
  panel(el('h2', {}, '概览与日程'), el('div', {class: 'today-options-grid'},
    field('本人责任人', select('selfMemberId', memberOptions(state.members), settings.selfMemberId)),
    field('每周起始日', select('weekStart', Array.from('一二三四五六日', (label, index) => [String(index + 1), '周' + label]), String(settings.weekStart))),
    field('概览展示条数', input('overviewLimit', settings.overviewLimit, {type: 'number', min: 1, max: 30, required: true})))),
  el('div', {}, submit));
  content.replaceChildren(heading('优先级与状态'), form);
}

async function start() {
  try {
    if (settingsPage && view === 'quick') {
      content.replaceChildren(heading('常用入口'), el('div', {id: 'quick-actions'}), el('p', {id: 'quick-status', role: 'status'}));
      await import(home + 'profile-home.js');
      return;
    }
    if (!settingsPage && (view === 'daily' || view === 'weekly')) {
      await (await import('./today-reports.js')).showReports(view, params);
      return;
    }
    await loadPreferences();
    if (view === 'item') {
      state.refresh = null;
      await (await import('./today-item.js')).showItem(detail, state);
    } else if (view === 'calendar' || view === 'gantt') {
      const dated = await import('./today-dates.js');
      state.refresh = () => dated.showDates(view, state, params);
      await state.refresh();
    } else if (view === 'board') {
      state.refresh = boardPage;
      await boardPage();
    } else if (view === 'team') {
      await renderTeam();
    } else if (view === 'options' && settingsPage) {
      optionsPage();
    } else if (stages.includes(view) || view === 'trash') {
      await itemsPage();
    } else {
      state.refresh = overview;
      await overview();
    }
  } catch (error) {
    showError(error);
    content.replaceChildren(empty('页面暂不可用'), button('重试', start));
  } finally {
    content.setAttribute('aria-busy', 'false');
  }
}
sidebar();
document.addEventListener('keydown', event => {
  if (settingsPage || event.key.toLowerCase() !== 'n' || event.altKey || event.metaKey || event.ctrlKey ||
      event.target.closest('input, textarea, select, [contenteditable], dialog') || root.querySelector('dialog[open]')) return;
  event.preventDefault();
  createItem();
}, {signal});
start();
