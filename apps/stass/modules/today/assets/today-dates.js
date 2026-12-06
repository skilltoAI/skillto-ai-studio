import {api, el, link, button, home, content, status, showError, heading, empty, actionForm, field, select, input,
  asLocal, dayKey, dayObject, fromInput, offsetDay, itemUrl, signal, clock} from './today-common.js';

function style(filename) {
  if (document.querySelector('link[href$="' + filename + '"]')) return;
  document.head.append(el('link', {rel: 'stylesheet', href: home + 'today/assets/' + filename}));
}
async function eventDialog(state, refresh, event = {}, anchor = new Date()) {
  const allDay = input('allDay', '1', {type:'checkbox', checked: Boolean(event.allDay)});
  const start = input('start'), end = input('end');
  const starting = event.start ? new Date(event.start) : new Date(anchor);
  const finish = event.end ? new Date(event.end) : new Date(starting.getTime() + 60 * 60000);
  const setDates = () => {
    start.type = end.type = allDay.checked ? 'date' : 'datetime-local';
    start.value = allDay.checked ? dayKey(starting) : asLocal(starting);
    end.value = allDay.checked ? (dayKey(finish) === dayKey(starting) ? offsetDay(dayKey(starting), 1) : dayKey(finish))
      : asLocal(finish);
  };
  setDates();
  allDay.addEventListener('change', () => {
    const startValue = start.value, endValue = end.value;
    start.type = end.type = allDay.checked ? 'date' : 'datetime-local';
    start.value = allDay.checked ? startValue.slice(0, 10) : startValue + 'T09:00';
    end.value = allDay.checked ? (endValue.slice(0, 10) > start.value ? endValue.slice(0, 10) : offsetDay(start.value, 1))
      : endValue + 'T10:00';
  });
  start.required = end.required = true;
  let cursor = 0;
  const itemOptions = [['', '无']];
  do {
    const result = await api('list_items', {limit: 200, cursor});
    itemOptions.push(...result.items.map(item => [item.id, item.title]));
    cursor = result.nextCursor;
  } while (cursor != null);
  const memberSelect = select('memberIds', state.members.filter(member => member.active || event.memberIds?.includes(member.id))
    .map(member => [member.id, member.name]), '', {multiple: true, size: Math.min(4, state.members.length || 1)});
  for (const choice of memberSelect.options) choice.selected = event.memberIds?.includes(choice.value) || false;
  const remove = event.id && button('删除日程', click => {
    const parent = click.currentTarget.closest('dialog');
    const confirm = actionForm('删除日程', [el('p', {}, event.title)], async () => {
      await api('delete_event', {id: event.id, revision: event.revision});
      parent?.close();
      refresh();
      status('日程已删除');
    }, '删除');
    confirm.querySelector('button[type=submit]').focus();
  });
  actionForm(event.id ? '编辑日程' : '新建日程', [
    field('标题', input('title', event.title, {required: true, maxLength: 300, autofocus: true})),
    field('全天', allDay), field('开始', start), field('结束', end),
    field('关联事项', select('itemId', itemOptions, event.itemId)),
    field('参与成员', memberSelect),
    field('地点', input('location', event.location, {maxLength: 300})),
    field('备注', el('textarea', {name: 'note', value: event.note || '', maxLength: 10000})),
  ], async values => {
    const isAllDay = Boolean(values.get('allDay'));
    const body = {title: values.get('title'), allDay: isAllDay, itemId: values.get('itemId') || null,
      memberIds: values.getAll('memberIds'), location: values.get('location'), note: values.get('note'),
      start: isAllDay ? values.get('start') : fromInput(values.get('start')),
      end: isAllDay ? values.get('end') : fromInput(values.get('end'))};
    if (event.id) await api('update_event', {id: event.id, revision: event.revision, patch: body});
    else await api('create_event', body);
    refresh();
    status('日程已保存');
  }, '保存', [remove]);
}

async function calendarPage(state) {
  style('today-calendar-vendor.css');
  const {Calendar, classic, dayGrid, timeGrid, list, interaction, zhCN} = await import('./today-calendar-vendor.js');
  const canvas = el('div', {class: 'today-calendar'});
  const title = el('h2', {});
  const modes = [['timeGridWeek', '周'], ['dayGridMonth', '月'], ['listWeek', '列表']];
  const modeButtons = modes.map(([mode, label]) => button(label, () => calendar.changeView(mode), '',
    {'aria-pressed': 'false'}));
  const tools = el('div', {class: 'today-calendar-tools'}, el('div', {},
    button('‹', () => calendar.prev(), '', {'aria-label': '上一时段'}),
    button('›', () => calendar.next(), '', {'aria-label': '下一时段'}),
    button('今天', () => calendar.today())), title, el('div', {class: 'today-segment'}, modeButtons));
  const edits = (event, date) => eventDialog(state, () => calendar.refetchEvents(), event, date).catch(showError);
  content.replaceChildren(heading('日程安排', button('+ 新建日程', () => edits({}, calendar.getDate()), 'today-primary')), tools, canvas);
  const calendar = new Calendar(canvas, {
    plugins: [classic, dayGrid, timeGrid, list, interaction], locale: zhCN,
    firstDay: state.settings.weekStart % 7, initialView: 'timeGridWeek', height: 'auto',
    scrollTime: '08:00:00', nowIndicator: true,
    headerToolbar: false,
    datesSet({view}) {
      title.textContent = view.title;
      modeButtons.forEach((toggle, index) => toggle.setAttribute('aria-pressed', String(view.type === modes[index][0])));
    },
    dateClick: info => edits({}, info.date),
    eventClick({event}) {
      const info = event.extendedProps;
      if (info.milestone) location.href = itemUrl(info.milestone.itemId);
      else edits(info.record);
    },
    events(range, success, fail) {
      api('list_events', {from: range.startStr, to: range.endStr}).then(result => success([
        ...result.events.map(event => ({id: event.id, title: event.title, allDay: event.allDay,
          start: event.allDay ? dayKey(event.start) : event.start, end: event.allDay ? dayKey(event.end) : event.end,
          color: '#3a3c40', extendedProps: {record: event}})),
        ...result.milestones.map(milestone => ({id: milestone.id + '-' + milestone.kind,
          title: (milestone.kind === 'deadline' ? '截止 · ' : '开始 · ') + milestone.title, start: milestone.start,
          color: milestone.kind === 'deadline' && new Date(milestone.start) < new Date() ? '#a25b49' : '#6b6d72',
          extendedProps: {milestone}})),
      ])).catch(error => { showError(error); fail(error); });
    },
  });
  calendar.render();
  signal.addEventListener('abort', () => calendar.destroy(), {once: true});
}

function safeText(value) {
  return String(value).replace(/[&<>"']/g, character => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[character]);
}
function moveDayTime(original, targetDate) {
  if (!original) return null;
  const clockTime = new Date(original);
  const moved = new Date(targetDate);
  moved.setHours(clockTime.getHours(), clockTime.getMinutes(), clockTime.getSeconds(), clockTime.getMilliseconds());
  return moved.toISOString();
}
async function ganttPage(state, params) {
  style('today-gantt-vendor.css');
  const {gantt} = await import('./today-gantt-vendor.js');
  const original = new Map();
  let selected = params.get('date') || dayKey();
  let range = params.get('range') || 'week';
  let generation = 0;
  const canvas = el('div', {class: 'today-gantt', 'aria-label': '甘特图时间轴'});
  let dateLabel = el('strong', {}, '');
  const timeRange = select('range', [['week', '本周'], ['month', '本月'], ['custom', '自定义']], range);
  const organize = select('group', [['', '不分组'], ['member', '责任人'], ['priority', '优先级']], params.get('group') || '');
  const from = input('from', params.get('from') || selected, {type: 'date', required: true});
  const to = input('to', params.get('to') || offsetDay(selected, 6), {type: 'date', required: true});
  const custom = el('div', {class: 'today-custom-range', hidden: range !== 'custom'},
    field('起始日', from), field('结束日', to), button('应用', () => load().catch(showError)));
  const moveRange = direction => {
    if (range === 'custom') {
      const distance = Math.round((dayObject(to.value) - dayObject(from.value)) / 86400000) + 1;
      from.value = offsetDay(from.value, direction * distance);
      to.value = offsetDay(to.value, direction * distance);
    } else if (range === 'week') selected = offsetDay(selected, direction * 7);
    else {
      const month = dayObject(selected);
      month.setDate(1);
      month.setMonth(month.getMonth() + direction);
      selected = dayKey(month);
    }
    load().catch(showError);
  };
  timeRange.addEventListener('change', () => {
    range = timeRange.value;
    custom.hidden = range !== 'custom';
    selected = dayKey();
    load().catch(showError);
  });
  organize.addEventListener('change', () => load().catch(showError));
  const meta = el('div', {class:'today-gantt-controls'},
    button('‹', () => moveRange(-1), '', {'aria-label': '上一时段'}), dateLabel,
    button('›', () => moveRange(1), '', {'aria-label': '下一时段'}),
    field('时段', timeRange), field('分组', organize), custom);
  const noTasks = empty('此时段暂无任务');
  const links = el('ul', {class:'today-gantt-items', 'aria-label': '甘特图事项'});
  content.replaceChildren(heading('甘特图'), meta, canvas, noTasks, links);
  gantt.i18n.setLocale('cn');
  Object.assign(gantt.config, {
    date_format: '%Y-%m-%d', grid_width: 280, row_height: 38, bar_height: 23, min_column_width: 38,
    scroll_on_click: false, readonly: false, drag_move: true, drag_resize: true, drag_links: false,
    drag_progress: false, show_progress: false, show_links: false,
    columns: [{name: 'text', label: '事项', width: '*', tree: true}],
    scales: [{unit: 'day', step: 1, format: '%m/%d'}],
  });
  gantt.templates.task_class = (_start, _end, task) => task.status ? 'today-gantt-' + task.status : '';
  gantt.templates.task_text = (_start, _end, task) => task.marker ? '◆' : task.text;
  gantt.templates.task_cell_class = (_task, day) => dayKey(day) === dayKey() ? 'today-gantt-today' : '';
  gantt.attachEvent('onBeforeLightbox', ident => {
    if (original.has(ident)) location.href = itemUrl(ident);
    return false;
  });
  gantt.attachEvent('onBeforeTaskDrag', ident => original.has(ident));
  gantt.attachEvent('onBeforeTaskDrag', (ident, mode) => mode !== 'resize' || gantt.getTask(ident).resize);
  gantt.attachEvent('onAfterTaskDrag', async ident => {
    const item = original.get(ident);
    if (!item) return;
    const task = gantt.getTask(ident);
    const finish = dayObject(offsetDay(dayKey(task.end_date), -1));
    const changes = {};
    if (item.startAt) changes.startAt = moveDayTime(item.startAt, task.start_date);
    if (item.deadline) changes.deadline = moveDayTime(item.deadline, item.startAt ? finish : task.start_date);
    try {
      await api('update_item', {id: ident, revision: item.revision, patch: changes});
      status('排期已更新');
    } catch (error) { showError(error); }
    finally { await load().catch(showError); }
  });
  gantt.init(canvas);
  signal.addEventListener('abort', () => gantt.destructor(), {once: true});
  async function load() {
    const version = ++generation;
    const result = await api('gantt', {range, date: selected, from: from.value, to: to.value});
    if (version !== generation) return;
    dateLabel.textContent = result.from + ' – ' + result.to;
    const current = new URL(location.href);
    current.searchParams.set('range', range);
    current.searchParams.set('date', selected);
    if (range === 'custom') {
      current.searchParams.set('from', from.value);
      current.searchParams.set('to', to.value);
    } else {
      current.searchParams.delete('from');
      current.searchParams.delete('to');
    }
    if (organize.value) current.searchParams.set('group', organize.value);
    else current.searchParams.delete('group');
    history.replaceState(null, '', current);
    original.clear();
    const rows = [];
    const groups = new Map();
    for (const item of result.items) {
      original.set(item.id, item);
      const start = dayKey(item.startAt || item.deadline);
      const end = offsetDay(dayKey(item.deadline || item.startAt), 1);
      let parent;
      if (organize.value) {
        const key = (organize.value === 'priority' ? item.priority : item.assigneeId) || '_';
        if (!groups.has(key)) {
          const label = organize.value === 'priority' ? key : state.memberMap.get(key)?.name || '未指派';
          groups.set(key, 'group-' + groups.size);
          rows.push({id: groups.get(key), text: safeText(label), type: 'project', open: true});
        }
        parent = groups.get(key);
      }
      rows.push({id: item.id, parent, text: safeText(item.title), marker: !item.startAt, status: item.status,
        start_date: dayObject(start), end_date: dayObject(end), resize: Boolean(item.startAt && item.deadline)});
    }
    gantt.config.start_date = dayObject(result.from);
    gantt.config.end_date = dayObject(offsetDay(result.to, 1));
    gantt.clearAll();
    gantt.parse({data: rows, links: []});
    gantt.render();
    noTasks.hidden = rows.length > 0;
    links.replaceChildren(...result.items.map(item => el('li', {}, link(item.title, itemUrl(item.id)),
      ' · ', item.startAt ? clock(item.startAt) : '仅截止')));
  }
  await load();
}
export async function showDates(view, state, params) {
  if (view === 'calendar') await calendarPage(state);
  else await ganttPage(state, params);
}
