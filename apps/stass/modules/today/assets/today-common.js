export const home = '/STASS/';
export const root = document.querySelector('[data-today-root]');
export const content = root.querySelector('.today-content');
const notice = root.querySelector('.today-notice');
const lifetime = new AbortController();
let dirtyCheck = () => false;
window.addEventListener('beforeunload', event => {
  if (dirtyCheck()) {
    event.preventDefault();
    event.returnValue = '';
  }
});
window.addEventListener('pagehide', event => {
  if (!event.persisted) lifetime.abort();
});
export const signal = lifetime.signal;
export function guardDraft(check) {
  dirtyCheck = check;
  return () => {
    if (dirtyCheck === check) dirtyCheck = () => false;
  };
}

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, val] of Object.entries(props)) {
    if (val == null) continue;
    if (key.startsWith('on')) node.addEventListener(key.slice(2), val);
    else if (key === 'class') node.className = val;
    else if (key in node && key !== 'list') node[key] = val;
    else node.setAttribute(key, val);
  }
  node.append(...children.flat(Infinity).filter(child => child != null && child !== false));
  return node;
}

export function link(label, href, css) {
  return el('a', {href, class: css}, label);
}
export function button(label, onClick, css, extra = {}) {
  return el('button', {type: 'button', onclick: onClick, class: css, ...extra}, label);
}
export function status(message = '', error = false) {
  notice.textContent = message;
  notice.classList.toggle('error', error);
}
export function showError(error) {
  if (error.name === 'AbortError') return;
  status(error.message, true);
}
export function empty(message = '暂无事项') {
  return el('p', {class: 'today-empty'}, message);
}
export function url(view, settings = false) {
  if (view === 'gantt') return home + 'today/gantt';
  if (!settings && view === 'overview') return home;
  return home + '?section=' + (settings ? 'settings' : 'today') + '&view=' + view;
}
export const itemUrl = id => home + 'today/item/' + encodeURIComponent(id);
export function mediaUrl(id) { return home + 'api/v1/media/' + encodeURIComponent(id); }

export async function api(action, args = {}, team = false, requestSignal = signal) {
  const response = await fetch(home + 'api/v1/today/' + (team ? 'team' : 'action'), {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({action, ...args}), signal: requestSignal,
  });
  const data = await response.json();
  if (!response.ok) {
    const messages = {
      401: '网页配对已过期，请重新配对后继续。',
      403: '当前会话没有操作权限。',
      409: '事项已有更新，请核对最新版本。',
    };
    throw Object.assign(new Error(messages[response.status] || data.error || '操作失败'), {
      status: response.status, current: data.current,
    });
  }
  return data;
}
export const team = (action, args) => api(action, args, true);
export function field(label, input) {
  return el('label', {class: 'today-field'}, el('span', {}, label), input);
}
export function input(name, value = '', props = {}) {
  return el('input', {name, value, ...props});
}
export function select(name, choices, value = '', props = {}) {
  const control = el('select', {name, ...props}, choices.map(([id, label]) => el('option', {value: id}, label)));
  control.value = value ?? '';
  return control;
}
export function dayKey(value = new Date()) {
  const date = new Date(value);
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].map((part, index) => String(part).padStart(index ? 2 : 4, '0')).join('-');
}
export const dayObject = key => new Date(key + 'T00:00:00');
export function offsetDay(key, days) {
  const date = dayObject(key);
  date.setDate(date.getDate() + days);
  return dayKey(date);
}
export const shortDate = value => value ? new Date(value).toLocaleDateString('zh-CN', {month: 'numeric', day: 'numeric'}) : '—';
export const clock = value => value ? new Date(value).toLocaleTimeString('zh-CN', {hour: '2-digit', minute: '2-digit', hour12: false}) : '—';
export const dateTime = value => value ? shortDate(value) + ' ' + clock(value) : '—';
export const asLocal = value => value ? dayKey(value) + 'T' + clock(value) : '';
export const fromInput = value => value ? new Date(value).toISOString() : null;
export const memberOptions = (members, chosen, blank = '未指派') =>
  [['', blank], ...members.filter(member => member.active || member.id === chosen).map(member => [member.id, member.name])];
export const statusOptions = settings => Object.entries(settings.statusLabels);
export const priorityOptions = (settings, chosen) => [...new Set([...settings.priorities, chosen].filter(Boolean))].map(value => [value, value]);

export function avatar(member) {
  if (!member) return el('span', {class: 'today-avatar unassigned', title: '未指派', 'aria-label': '未指派'}, '–');
  if (member.avatarMediaId) return el('img', {class: 'today-avatar', src: mediaUrl(member.avatarMediaId), alt: member.name});
  const shade = ['#141518', '#55575c', '#8a8c91', '#dcdcd8', '#f4f4f2'];
  const index = [...member.id].reduce((sum, c) => sum + c.charCodeAt(0), 0) % shade.length;
  return el('span', {class: 'today-avatar', style: 'background:' + shade[index] + ';color:' + (index < 2 ? 'white' : '#141518'),
    title: member.name, 'aria-label': member.name}, [...member.name][0]);
}

export function serialBadge(serial) {
  if (!serial) return null;
  return button(serial + ' ⧉', async () => {
    try {
      if (navigator.clipboard) await navigator.clipboard.writeText(serial);
      else {
        const selection = input('serial', serial, {readOnly: true});
        selection.style.position = 'fixed';
        root.append(selection);
        selection.select();
        const copied = document.execCommand('copy');
        selection.remove();
        if (!copied) throw new Error('复制失败');
      }
      status('已复制 ' + serial);
    } catch {
      status(serial);
    }
  }, 'today-serial', {'aria-label': '复制编号 ' + serial});
}

export function panel(title, ...children) {
  return el('section', {class: 'today-panel'}, el('div', {class: 'today-panel-head'}, title), ...children);
}
export function heading(title, actions) {
  return el('header', {class: 'today-heading'}, el('h1', {}, title), actions);
}
export function actionForm(title, fields, save, label = '保存', extra = []) {
  const error = el('p', {class: 'today-form-error', role: 'alert'});
  const confirm = el('button', {type: 'submit', class: 'today-primary'}, label);
  const dialog = el('dialog', {class: 'today-dialog', 'aria-label': title});
  let saving = false;
  const cancel = button('取消', () => dialog.close());
  const form = el('form', {onsubmit: async event => {
    event.preventDefault();
    if (saving) return;
    saving = true;
    confirm.disabled = cancel.disabled = true;
    error.textContent = '正在保存…';
    try {
      await save(new FormData(form), dialog);
      dialog.close();
    } catch (problem) {
      error.textContent = problem.message;
    } finally {
      confirm.disabled = cancel.disabled = false;
      saving = false;
    }
  }}, el('h2', {}, title), el('div', {class: 'today-form-fields'}, fields), error,
  el('div', {class: 'today-dialog-actions'}, extra, cancel, confirm));
  dialog.addEventListener('cancel', event => { if (saving) event.preventDefault(); });
  dialog.append(form);
  root.append(dialog);
  dialog.addEventListener('close', () => dialog.remove(), {once: true});
  dialog.showModal();
  return dialog;
}

const FIELD_LABELS = {title: '标题', status: '状态', stage: '列表', assigneeId: '责任人', priority: '优先级',
  deadline: '截止时间', startAt: '开始时间', deletedAt: '删除状态', completedAt: '完成时间',
  blockerReason: '阻塞原因', rank: '顺序', tags: '标签', links: '引用'};
const HISTORY_LABELS = {create: '新建事项', update: '更新事项', move: '移动事项', delete: '删除事项',
  restore: '恢复事项', comment: '评论'};
export function timeline(entries, settings, members) {
  const format = (key, value) => {
    if (value == null || value === '') return '—';
    if (key === 'status') return settings.statusLabels[value] || value;
    if (key === 'assigneeId') return members.get(value)?.name || value;
    if (['startAt', 'deadline', 'completedAt', 'deletedAt'].includes(key)) return dateTime(value);
    return Array.isArray(value) ? value.join('、') || '—' : String(value);
  };
  return el('ol', {class: 'today-history'}, entries.map(entry => el('li', {class: entry.actor.kind},
    el('div', {class: 'today-history-label'},
      el('span', {class: 'today-actor'}, entry.actor.kind === 'mcp' ? entry.actor.label.toUpperCase() : '网页'),
      HISTORY_LABELS[entry.action] || entry.action, el('time', {dateTime: entry.at}, dateTime(entry.at))),
    entry.note && el('p', {}, entry.note),
    ['create', 'comment'].includes(entry.action) ? null : entry.changes.map(change => {
      if (change.field === 'content') return el('div', {}, '正文已修改（字数 ' + change.from + ' → ' + change.to + '）');
      if (change.field === 'rank') return el('div', {}, '列内顺序已调整');
      return el('div', {}, (FIELD_LABELS[change.field] || change.field) + ' ', el('del', {}, format(change.field, change.from)),
        ' → ', el('strong', {}, format(change.field, change.to)));
    }))));
}
