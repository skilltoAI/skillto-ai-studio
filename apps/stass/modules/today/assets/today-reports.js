import {api, avatar, button, content, dayKey, dayObject, el, empty, field, guardDraft,
  link, offsetDay, select, showError, signal, status, url} from './today-common.js';

const labels = {completed: '完成', delayed: '延期', risk: '风险', high_risk: '高风险'};
const dailyLabels = {completed: '已完成', in_progress: '进行中', delayed: '延期', high_risk: '高风险', shelved: '搁置'};
const dateLabel = key => (dayObject(key).getMonth() + 1) + '月' + dayObject(key).getDate() + '日';
const weekLabel = key => dateLabel(key) + '–' + dateLabel(offsetDay(key, 6));
const weekday = key => '周' + '日一二三四五六'[dayObject(key).getDay()];
const monday = key => offsetDay(key, -((dayObject(key).getDay() + 6) % 7));
const entryKey = (memberId, date) => memberId + ':' + date;

function counts(summary, states) {
  return [['总计', summary.total], ...states.filter(([value]) => summary.counts[value])
    .map(([value, label]) => [label, summary.counts[value], value])];
}

function tally(report, states) {
  const totals = Object.fromEntries(states.map(([value]) => [value, 0]));
  for (const item of report.items) {
    if (item.status) totals[item.status] += 1;
  }
  return {total: report.items.length, counts: totals};
}

function rows(report, weekly) {
  return el('div', {class: 'today-report-rows', role: 'list'},
    report.items.map(item => el('div', {class: 'today-report-row', role: 'listitem'},
      el('p', {class: 'today-report-text'}, item.text),
      el('span', {class: 'today-report-state ' + (item.status || '')}, (weekly ? labels : dailyLabels)[item.status] || '—'),
      weekly ? el('p', {class: 'today-report-text'}, item.review || '—') :
        el('span', {class: 'today-muted'}, item.dueDate || '—'))));
}

export async function showReports(kind, params) {
  const weekly = kind === 'weekly';
  const states = Object.entries(weekly ? labels : dailyLabels);
  const label = weekly ? '周报' : '日报';
  const periodLabel = key => weekly ? weekLabel(key) : dateLabel(key) + ' ' + weekday(key);
  const shell = el('div', {class: 'today-reports' + (weekly ? ' weekly' : '')});
  const pageDate = el('h1');
  const toolbar = el('div', {class: 'today-report-toolbar'});
  const grid = el('div', {class: 'today-report-grid'});
  const detail = el('section', {class: 'today-report-detail', 'aria-label': label + '详情'});
  const hover = el('aside', {class: 'today-report-hover', id: 'today-report-hover', role: 'tooltip', hidden: true});
  shell.append(el('header', {class: 'today-report-heading'}, el('p', {class: 'today-muted'}, label), pageDate),
    toolbar, grid, detail, hover);
  content.replaceChildren(shell);

  let calendar, member, selected, editing = false, calendarLoading = false;
  let summaries = new Map();
  const records = new Map();
  let selectedButton, hoverButton, showTimer, hideTimer;

  function closeHover() {
    clearTimeout(showTimer);
    clearTimeout(hideTimer);
    hoverButton?.removeAttribute('aria-describedby');
    hoverButton = null;
    hover.hidden = true;
  }

  function readReport(memberId, date) {
    const key = entryKey(memberId, date);
    if (!records.has(key)) {
      const request = api('get_report', {kind, memberId, date}).then(({report}) => report).catch(error => {
        if (records.get(key) === request) records.delete(key);
        throw error;
      });
      records.set(key, request);
    }
    return records.get(key);
  }

  function positionHover(trigger) {
    const rect = trigger.getBoundingClientRect();
    const margin = 10;
    const right = document.documentElement.clientWidth - hover.offsetWidth - margin;
    hover.style.left = Math.max(margin, Math.min(rect.left, right)) + 'px';
    const above = rect.top - hover.offsetHeight - 4;
    const bottom = window.innerHeight - hover.offsetHeight - margin;
    const below = rect.bottom + 4;
    hover.style.top = (above >= margin ? above : Math.max(margin, Math.min(below, bottom))) + 'px';
  }

  function queueHover(trigger, person, date) {
    clearTimeout(hideTimer);
    if (editing || calendarLoading || hoverButton === trigger) return;
    closeHover();
    hoverButton = trigger;
    showTimer = setTimeout(async () => {
      try {
        const report = await readReport(person.id, date);
        if (hoverButton !== trigger) return;
        const groups = [...states, [null, '尚未填写状态']];
        hover.replaceChildren(el('h3', {}, person.name + ' · ' + periodLabel(date)),
          el('p', {class: 'today-muted'}, '共 ' + report.items.length + ' 项' + counts(tally(report, states), states).slice(1)
            .map(([name, total]) => ' · ' + name + ' ' + total).join('')),
          ...groups.map(([value, name]) => {
            const items = report.items.filter(item => item.status === value);
            if (!items.length) return null;
            return el('section', {class: 'today-report-hover-group'},
              el('h4', {class: 'today-report-state ' + (value || '')}, name + ' · ' + items.length + ' 项'),
              el('ul', {}, items.map(item => el('li', {}, el('p', {class: 'today-report-text'}, item.text),
                weekly && item.review && el('p', {class: 'today-report-text today-muted'}, '复盘　' + item.review),
                !weekly && item.dueDate && el('p', {class: 'today-muted'}, '预计完成　' + item.dueDate)))));
          }).filter(Boolean));
      } catch (error) {
        if (hoverButton !== trigger || error.name === 'AbortError') return;
        hover.replaceChildren(el('p', {}, '事项暂时无法加载，点击查看详情。'));
      }
      hover.hidden = false;
      positionHover(trigger);
      trigger.setAttribute('aria-describedby', hover.id);
    }, 140);
  }

  function leaveHover() {
    clearTimeout(hideTimer);
    hideTimer = setTimeout(closeHover, 160);
  }

  function renderGrid() {
    closeHover();
    selectedButton = null;
    if (!calendar.members.length) {
      grid.replaceChildren(empty('暂无团队成员'), link('添加团队成员', url('team')));
      return;
    }
    const columns = calendar.dates.map(date => el('th', {scope: 'col',
      class: date > (weekly ? monday(calendar.today) : calendar.today) ? 'future' : ''},
    el('time', {dateTime: date}, weekly ? weekLabel(date) : weekday(date) + ' ' + dayObject(date).getDate())));
    grid.replaceChildren(el('table', {'aria-label': label + '事项日历'},
      el('thead', {}, el('tr', {}, el('th', {scope: 'col'}, '成员'), columns)),
      el('tbody', {}, calendar.members.map(person => el('tr', {},
        el('th', {scope: 'row'}, el('span', {class: 'today-report-person'},
          el('span', {'aria-hidden': 'true'}, avatar(person)), person.name)),
        calendar.dates.map(date => {
          const summary = summaries.get(entryKey(person.id, date));
          const metrics = summary ? counts(summary, states) : [];
          const active = person.id === member.id && date === selected;
          const description = summary ? metrics.map(([name, count]) => name + ' ' + count + ' 项').join('，') : '未填写';
          const control = button(metrics.length ? metrics.map(([name, count, value]) =>
            el('span', {class: 'today-report-count ' + (value || '')},
              el('strong', {}, count), el('small', {}, name))) : '—',
          () => {
            closeHover();
            if (control === selectedButton) return;
            selectedButton?.setAttribute('aria-pressed', 'false');
            selectedButton = control;
            control.setAttribute('aria-pressed', 'true');
            member = person;
            selected = date;
            pageDate.textContent = periodLabel(selected);
            loadDetail();
          }, 'today-report-cell', {'aria-label': person.name + '，' + periodLabel(date) + '，' + description,
            'aria-pressed': String(active)});
          if (active) selectedButton = control;
          if (summary?.total) {
            control.addEventListener('pointerenter', event => {
              if (event.pointerType !== 'touch') queueHover(control, person, date);
            });
            control.addEventListener('pointerleave', leaveHover);
            control.addEventListener('focus', () => queueHover(control, person, date));
            control.addEventListener('blur', closeHover);
          }
          return el('td', {}, control);
        }))))));
  }

  function showDetail(report, focus = false) {
    const edit = member.active && button((report.revision ? '编辑' : '填写') + label,
      () => editReport(report), 'today-primary');
    detail.replaceChildren(el('header', {class: 'today-report-detail-head'},
      el('h2', {}, member.name + ' · ' + periodLabel(report.date),
        report.revision ? el('small', {}, report.items.length + ' 项') : null), edit),
    report.items.length ? el('div', {},
      el('div', {class: 'today-report-row today-report-columns'},
        el('span', {}, weekly ? '本周计划' : '事项'), el('span', {}, '状态'), el('span', {}, weekly ? '周复盘' : '预计完成日')),
      rows(report, weekly)) : empty(report.revision ? '暂无事项' : '尚未填写' + label));
    if (focus) (edit || selectedButton)?.focus();
  }

  async function loadDetail() {
    if (!member) {
      detail.replaceChildren();
      detail.removeAttribute('aria-busy');
      return;
    }
    const person = member;
    const date = selected;
    detail.replaceChildren(empty('正在加载' + label + '…'));
    detail.setAttribute('aria-busy', 'true');
    try {
      const report = await readReport(person.id, date);
      if (member === person && selected === date) showDetail(report);
    } catch (error) {
      if (member === person && selected === date && error.name !== 'AbortError') {
        detail.replaceChildren(empty(error.message), button('重试', loadDetail));
      }
    } finally {
      if (member === person && selected === date) detail.removeAttribute('aria-busy');
    }
  }

  function renderToolbar() {
    const nextDate = delta => {
      if (!weekly) return offsetDay(selected || calendar.date, 7 * delta);
      const month = dayObject(calendar.date);
      month.setDate(1);
      month.setMonth(month.getMonth() + delta);
      return dayKey(month);
    };
    const period = weekly ? dayObject(calendar.date).getFullYear() + '年' + (dayObject(calendar.date).getMonth() + 1) + '月' :
      weekLabel(calendar.dates[0]);
    toolbar.replaceChildren(
      button('‹', () => loadCalendar(nextDate(-1)).catch(showError), '', {'aria-label': weekly ? '上个月' : '上一周'}),
      el('strong', {}, period),
      button('›', () => loadCalendar(nextDate(1)).catch(showError), '', {'aria-label': weekly ? '下个月' : '下一周'}),
      button(weekly ? '本周' : '今天', () => loadCalendar(calendar.today).catch(showError)));
    pageDate.textContent = periodLabel(selected);
  }

  async function loadCalendar(date) {
    if (calendarLoading || editing) return;
    calendarLoading = grid.inert = toolbar.inert = true;
    closeHover();
    const memberId = member?.id;
    try {
      calendar = await api('report_calendar', {kind, date});
      records.clear();
      summaries = new Map(calendar.summaries.map(entry => [entryKey(entry.memberId, entry.date), entry]));
      member = calendar.members.find(person => person.id === memberId) ||
        calendar.members.find(person => person.id === calendar.selfMemberId) || calendar.members[0];
      selected = weekly ? monday(calendar.date) : calendar.date;
      renderToolbar();
      renderGrid();
      await loadDetail();
    } finally {
      calendarLoading = grid.inert = toolbar.inert = false;
    }
  }

  function updateReport(report) {
    const key = entryKey(report.memberId, report.date);
    if (report.revision || report.items.length) summaries.set(key, tally(report, states));
    else summaries.delete(key);
    records.set(key, Promise.resolve(report));
  }

  function editReport(opened) {
    editing = grid.inert = toolbar.inert = true;
    closeHover();
    let current = opened;
    let saving = false;
    const entries = [];
    const fields = el('div', {class: 'today-report-edit-rows'});
    const feedback = el('p', {class: 'today-form-error', role: 'alert'});
    const newer = el('details', {class: 'today-report-conflict', hidden: true});
    const save = el('button', {type: 'submit', class: 'today-primary'}, '保存' + label);

    function draft() {
      return entries.map(({item, choice, review, due}) => ({text: item.value.trim(), status: choice.value || null,
        ...(weekly ? {review: review.value.trim()} : {dueDate: due.value || null})}))
        .filter(entry => entry.text || (weekly && (entry.status || entry.review)) || entry.dueDate);
    }

    function changed() {
      return JSON.stringify(draft()) !== JSON.stringify(current.items);
    }

    function finish(report) {
      releaseDraft();
      editing = grid.inert = toolbar.inert = false;
      updateReport(report);
      renderGrid();
      showDetail(report, true);
    }

    function cancel() {
      if (!changed() || window.confirm('放弃这次未保存的修改？')) finish(current);
    }

    function add(item = {}, focus = false) {
      const textarea = (value, placeholder) => {
        const box = el('textarea', {rows: 2, maxLength: 1500, placeholder});
        box.value = value || '';
        return box;
      };
      const itemInput = textarea(item.text, weekly ? '简述本周计划事项' : '填写事项及进展');
      const choice = select('status', weekly ? [['', '选择状态'], ...states] : states,
        item.status ?? (weekly ? '' : 'in_progress'), {'aria-label': '状态'});
      const review = weekly && textarea(item.review, '补写复盘结果');
      const due = !weekly && el('input', {type: 'date', value: item.dueDate || ''});
      const entry = {item: itemInput, choice, review, due};
      const remove = button('移除', () => {
        const index = entries.indexOf(entry);
        entries.splice(index, 1);
        row.remove();
        addButton.disabled = false;
        (entries[index]?.item || entries[index - 1]?.item || addButton).focus();
      }, 'today-plain');
      const row = el('div', {class: 'today-report-row today-report-edit-row'},
        field(weekly ? '本周计划' : '事项', itemInput), field('状态', choice),
        weekly ? field('周复盘', review) : field('预计完成日', due), remove);
      fields.append(row);
      entries.push(entry);
      addButton.disabled = entries.length >= 50;
      if (focus) itemInput.focus();
    }

    const addButton = button('+ 添加事项', () => add({}, true));
    const releaseDraft = guardDraft(() => editing && (saving || changed()));
    const fieldset = el('fieldset', {}, fields, el('div', {class: 'today-report-add'}, addButton),
      feedback, newer, el('div', {class: 'today-report-actions'}, button('取消', cancel), save));
    const form = el('form', {class: 'today-report-form', onsubmit: async event => {
      event.preventDefault();
      if (saving) return;
      const invalid = entries.find(entry => !entry.item.value.trim() &&
        (weekly ? entry.choice.value || entry.review.value.trim() : entry.due.value));
      if (invalid) {
        feedback.textContent = invalid.item.value.trim() ? '请为事项选择状态。' : '请填写事项内容。';
        (invalid.item.value.trim() ? invalid.choice : invalid.item).focus();
        return;
      }
      saving = fieldset.disabled = true;
      feedback.textContent = '正在保存…';
      try {
        const {report} = await api('save_report', {kind, date: current.date, memberId: current.memberId,
          revision: current.revision, items: draft()});
        finish(report);
        status(label + '已保存');
      } catch (error) {
        if (error.name === 'AbortError') return;
        if (error.status === 409 && error.current) {
          current = error.current;
          feedback.textContent = '同一报告已有更新。请核对最新内容，再决定是否保存当前填写。';
          newer.replaceChildren(el('summary', {}, '最新已保存内容'),
            current.items.length ? rows(current, weekly) : empty('暂无事项'));
          newer.hidden = false;
          newer.open = true;
          save.textContent = '保存当前填写';
        } else {
          feedback.textContent = error.message;
        }
      } finally {
        saving = fieldset.disabled = false;
      }
    }}, fieldset);
    for (const item of opened.items) add(item);
    const blankRows = weekly ? Number(!opened.items.length) : Math.min(5, 50 - opened.items.length);
    for (let index = 0; index < blankRows; index++) add();
    detail.replaceChildren(el('header', {class: 'today-report-detail-head'},
      el('h2', {}, '填写' + label + ' ', el('small', {}, member.name + ' · ' + periodLabel(opened.date)))), form);
    entries[0].item.focus();
  }

  await loadCalendar(params.get('date') || undefined);
  hover.addEventListener('pointerenter', () => clearTimeout(hideTimer));
  hover.addEventListener('pointerleave', leaveHover);
  window.addEventListener('resize', closeHover, {signal});
  window.addEventListener('scroll', event => {
    if (hoverButton && !(event.target instanceof Node && hover.contains(event.target))) closeHover();
  }, {capture: true, signal});
  window.addEventListener('keydown', event => {
    if (event.key === 'Escape') closeHover();
  }, {signal});
  signal.addEventListener('abort', closeHover, {once: true});
}
