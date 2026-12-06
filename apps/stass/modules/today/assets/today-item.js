import {createWikiEditor} from './today-wiki.js';
import {api, el, button, link, home, root, content, status, showError, signal, empty, panel, field, input,
  select, memberOptions, priorityOptions, statusOptions, serialBadge, timeline, actionForm, guardDraft,
  asLocal, fromInput, dateTime, itemUrl, url} from './today-common.js';

export async function openItemEditor(id, state, trigger) {
  if (root.querySelector('.today-item-dialog[open]')) return;
  const controller = new AbortController();
  const lifetime = AbortSignal.any([signal, controller.signal]);
  const notice = el('div', {class: 'today-notice', role: 'status'});
  const notify = (message = '', error = false) => {
    notice.textContent = message;
    notice.classList.toggle('error', error);
  };
  const target = el('div', {}, empty('正在加载事项…'));
  const dialog = el('dialog', {class: 'today-dialog today-item-dialog', 'aria-label': '编辑事项正文'});
  let session;
  let changed = false;
  async function close() {
    if (session && !await session.finish()) return false;
    if (dialog.open) dialog.close();
    return true;
  }
  dialog.addEventListener('cancel', event => {
    event.preventDefault();
    close();
  });
  dialog.addEventListener('close', async () => {
    controller.abort();
    dialog.remove();
    if (changed) {
      try { await state.refresh?.(); }
      catch (error) { showError(error); }
    }
    if (document.querySelector('dialog[open]')) return;
    const replacement = root.querySelector('[data-id="' + CSS.escape(id) + '"] .today-edit-body');
    (trigger?.isConnected ? trigger : replacement)?.focus();
  }, {once: true});
  dialog.append(el('div', {class: 'today-item-dialog-head'},
    el('h2', {}, '编辑事项正文'),
    button('关闭', close, '', {'aria-label': '关闭事项编辑'})), notice, target);
  root.append(dialog);
  dialog.showModal();
  try {
    session = await showItem(id, state, {
      target, lifetime, notify, onChange: () => { changed = true; }, close,
    });
  } catch (error) {
    if (error.name === 'AbortError') return;
    notify(error.message, true);
    target.replaceChildren(button('重试', () => {
      dialog.close();
      openItemEditor(id, state, trigger);
    }));
  }
}

export async function showItem(id, state, {
  target = content, lifetime = signal, notify = status, onChange = () => {}, close,
} = {}) {
  const result = await api('get_item', {id, includeDeleted: true}, false, lifetime);
  let item = result.item;
  let pending = {};
  let inflight = null;
  let timer;
  let conflict;
  let uploading = false;
  const localDraft = () => Object.keys(pending).length > 0 || Boolean(inflight) || uploading;
  const releaseDraft = guardDraft(localDraft);
  lifetime.addEventListener('abort', releaseDraft, {once: true});
  const report = error => {
    if (error.name !== 'AbortError') notify(error.message, true);
  };

  const saveState = el('span', {class: 'today-muted', role: 'status'}, '已保存');
  const compare = el('div', {class: 'today-conflict', hidden: true, role: 'alert'});
  const headingText = el('h1', {}, item.title);
  const historySlot = el('div', {class: 'today-item-history'});
  const attachmentList = el('ul', {class: 'today-file-list'});
  const properties = el('div', {class: 'today-properties'});
  const linkList = el('div', {class: 'today-item-links'});
  const save = button('保存', () => flush(), '');
  const back = close ? button('打开事项全页', async () => {
    if (await close()) location.href = itemUrl(id);
  }) : link('‹ 今日', url('overview'));

  function updateLinks(links) {
    linkList.replaceChildren(...links.map(value => link(value, /^STA[SP][PR]/.test(value) ?
      home + 'resolve?serial=' + encodeURIComponent(value) : value)));
  }

  function showHistory(entries, nextBefore = null, append = false) {
    if (!append) historySlot.replaceChildren();
    else historySlot.querySelector('.today-more-history')?.remove();
    historySlot.append(entries.length ? timeline(entries, state.settings, state.memberMap) : empty('暂无修改记录'));
    if (nextBefore) historySlot.append(button('加载更多', async () => {
      try {
        const page = await api('item_history', {id, before: nextBefore});
        showHistory(page.history, page.nextBefore, true);
      } catch (error) { report(error); }
    }, 'today-more-history'));
  }

  async function reloadHistory() {
    const response = await api('item_history', {id, limit: 15});
    showHistory(response.history, response.nextBefore);
  }

  function mergePatch(patch) {
    Object.assign(pending, patch);
    if (patch.title !== undefined) headingText.textContent = patch.title || '事项';
    if (patch.links) updateLinks(patch.links);
    saveState.textContent = '有待保存的更改';
    clearTimeout(timer);
    if (!conflict) timer = setTimeout(flush, 650);
  }

  function showConflict(server) {
    conflict = server;
    compare.hidden = false;
    const summary = (name, record) => el('div', {}, el('h3', {}, name), el('p', {}, record.title),
      el('p', {}, state.settings.statusLabels[record.status], ' · ', record.priority, ' · ', dateTime(record.deadline)),
      el('pre', {}, record.contentText || ''));
    const local = {...item, ...pending, contentText: editor.getText()};
    compare.replaceChildren(el('h2', {}, '修订冲突'), el('div', {},
      summary('当前草稿', local), summary('服务器版本', server)),
    button('以服务器版本为准', () => {
      pending = {};
      item = server;
      conflict = null;
      headingText.textContent = item.title;
      editor.commands.setContent(item.content, {emitUpdate: false});
      updateOutline();
      renderProperties();
      updateLinks(item.links);
      compare.hidden = true;
      saveState.textContent = '已载入服务器版本';
      reloadHistory().catch(report);
    }),
    button('用草稿字段覆盖并保存', () => {
      item = server;
      conflict = null;
      compare.hidden = true;
      const displayed = {...item, ...pending};
      renderProperties(displayed);
      updateLinks(displayed.links);
      if (!pending.content) editor.commands.setContent(item.content, {emitUpdate: false});
      updateOutline();
      flush();
    }, 'today-primary'));
  }

  async function flush() {
    clearTimeout(timer);
    if (inflight) return inflight;
    if (!Object.keys(pending).length) return true;
    if (conflict) return false;
    const submitted = pending;
    pending = {};
    saveState.textContent = '保存中…';
    notify();
    inflight = (async () => {
      try {
        const response = await api('update_item', {id, revision: item.revision, patch: submitted});
        item = response.item;
        onChange();
        headingText.textContent = pending.title ?? item.title;
        saveState.textContent = '已保存';
        reloadHistory().catch(report);
        return true;
      } catch (error) {
        pending = {...submitted, ...pending};
        saveState.textContent = '保存失败，已保留草稿';
        report(error);
        if (error.status === 409 && error.current) showConflict(error.current);
        return false;
      }
    })();
    const saved = await inflight;
    inflight = null;
    if (saved && Object.keys(pending).length) return flush();
    return saved;
  }

  async function finish() {
    if (uploading) {
      notify('附件正在上传，请稍后关闭。');
      return false;
    }
    while (inflight || Object.keys(pending).length) {
      if (!await flush()) return false;
    }
    return true;
  }

  function renderProperties(displayed = item) {
    const update = (key, value) => mergePatch({[key]: value});
    const attrs = displayed.deletedAt ? {disabled: true} : {};
    const title = input('title', displayed.title, {...attrs, maxLength: 300, oninput: event => update('title', event.target.value)});
    const duration = (name, value) => input(name, asLocal(value), {...attrs, type: 'datetime-local', onchange: event => update(name, fromInput(event.target.value))});
    const choices = (name, all, value) => select(name, all, value, {...attrs, onchange: event => update(name, event.target.value || null)});
    const tags = input('tags', displayed.tags.join('、'), {...attrs, onchange: event => update('tags', event.target.value.split(/[、,]/).map(value => value.trim()).filter(Boolean))});
    const links = input('links', displayed.links.join(' '), {...attrs, onchange: event => update('links', event.target.value.split(/\s+/).map(value => value.trim()).filter(Boolean))});
    properties.replaceChildren(field('标题', title),
      field('状态', choices('status', statusOptions(state.settings), displayed.status)),
      field('优先级', choices('priority', priorityOptions(state.settings, displayed.priority), displayed.priority)),
      field('责任人', choices('assigneeId', memberOptions(state.members, displayed.assigneeId), displayed.assigneeId)),
      field('开始时间', duration('startAt', displayed.startAt)), field('截止时间', duration('deadline', displayed.deadline)),
      field('标签', tags), field('引用', links), field('阻塞原因', input('blockerReason', displayed.blockerReason,
        {...attrs, maxLength: 2000, onchange: event => update('blockerReason', event.target.value)})));
  }

  function attachFiles(result) {
    attachmentList.replaceChildren(...result.files.map(file => el('li', {}, link(file.filename, file.url + '?download=1'))));
    if (!result.files.length) attachmentList.append(el('li', {class: 'today-muted'}, '暂无附件'));
  }
  const attachment = input('attachment', '', {type: 'file', accept: 'image/*,video/*,audio/*', disabled: Boolean(item.deletedAt)});
  attachment.addEventListener('change', () => uploadFile(attachment.files[0], false).finally(() => {attachment.value = '';}));
  async function uploadFile(file, insert) {
    if (!file || uploading) return;
    uploading = true;
    notify('正在上传…');
    try {
      const media = await window.stassMedia.upload(file);
      if (insert && !media.mime.startsWith('image/')) throw Error('请选择图片');
      const files = await window.stassMedia.action({action:'attach', section:'today', objectId:id, mediaId: media.mediaId});
      attachFiles(files);
      if (insert) editor.chain().focus().setImage({src: media.url, alt: file.name}).run();
      notify('附件已添加');
    } catch (error) { report(error); }
    finally { uploading = false; }
  }

  const {editor, area, outline, updateOutline} = createWikiEditor({
    content: item.content, editable: !item.deletedAt, lifetime,
    onUpdate: content => mergePatch({content}), onSave: flush,
    onImage: file => uploadFile(file, true),
  });
  lifetime.addEventListener('abort', () => clearTimeout(timer), {once: true});

  const commentText = el('textarea', {name: 'comment', required: true, maxLength: 10000, placeholder: '添加评论', 'aria-label': '添加评论'});
  const submitComment = el('button', {type: 'submit'}, '发送评论');
  const comment = el('form', {class: 'today-comment', onsubmit: async event => {
    event.preventDefault();
    submitComment.disabled = true;
    try {
      await api('add_comment', {id, text: commentText.value});
      commentText.value = '';
      await reloadHistory();
    } catch (error) { report(error); }
    finally { submitComment.disabled = false; }
  }}, commentText, submitComment);

  const removal = button(item.deletedAt ? '恢复事项' : '删除事项', async () => {
    if (!await flush()) return;
    const restore = Boolean(item.deletedAt);
    actionForm(restore ? '恢复事项' : '删除事项', [el('p', {}, item.title)], async () => {
      await api(restore ? 'restore_item' : 'delete_item', {id, revision: item.revision});
      if (close) {
        onChange();
        await close();
      } else {
        location.href = restore ? location.pathname : url('trash');
      }
    }, restore ? '恢复' : '删除');
  });
  renderProperties();
  updateLinks(item.links);
  showHistory(result.history, result.nextBefore);
  target.classList.add('today-item-layout');
  target.replaceChildren(
    el('div', {class: 'today-item-top'}, back, el('div', {}, serialBadge(item.serial), saveState, !item.deletedAt && save, removal)),
    compare,
    el('div', {class: 'today-item-grid'},
      el('article', {class: 'today-document'}, headingText, properties, linkList,
        area),
      el('aside', {class: 'today-item-aside'}, outline, panel(el('h2', {}, '修改记录'), historySlot, !item.deletedAt && comment),
        panel(el('h2', {}, '附件'), el('div', {class: 'today-panel-foot'}, field('上传附件', attachment)), attachmentList))));
  window.stassMedia.action({action:'attachments', section:'today', objectId:id}).then(attachFiles).catch(report);
  return {finish};
}
