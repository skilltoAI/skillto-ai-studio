/* Shared Topic navigation and personal asset editing. */
(() => {
  const filtersByLibrary = new Map();
  const aliases = {
    '415e11d55370f0178b7577ff': 'sto_4ba1c5e9-116d-5f0e-9098-4fd38d4e7c81',
    '749a6a5b32fb5db8e00c3c23': 'sto_bbb5b7e0-777b-5f62-ac4d-5e9070fe0c49'
  };
  const filterIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 5h18l-7 8v5l-4 2v-7z"/></svg>';
  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (className) node.className = className;
    return node;
  }
  function button(text, click) {
    const node = element('button', text);
    node.type = 'button';
    node.onclick = click;
    return node;
  }
  function select(options, value) {
    const node = element('select');
    for (const [key, text] of options) node.add(new Option(text, key));
    node.value = value;
    return node;
  }
  function field(text, input) {
    const label = element('label', text);
    label.append(input);
    return label;
  }
  function input(value, maxLength, multiline = false) {
    const node = element(multiline ? 'textarea' : 'input');
    node.value = value || '';
    node.maxLength = maxLength;
    return node;
  }

  async function mount(root, library, signal, render) {
    async function call(action, args = {}) {
      const response = await fetch('/api/ai-assets/topics', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action, library, ...args}), signal
      });
      const result = await response.json();
      if (!response.ok) throw Error(result.error || 'Topic 请求失败');
      return result;
    }
    const layout = element('div', '', 'asset-topic-layout');
    const nav = element('nav', '', 'asset-topic-nav');
    nav.setAttribute('aria-label', '资产 Topic');
    const main = element('div', '', 'asset-topic-content');
    const head = element('header', '', 'asset-topic-header');
    const filter = element('details', '', 'asset-topic-filter');
    const toggle = element('summary');
    toggle.setAttribute('aria-label', '筛选 Topic');
    toggle.title = '筛选 Topic';
    toggle.innerHTML = filterIcon;
    const popover = element('div', '', 'asset-topic-popover');
    const filters = filtersByLibrary.get(library) || {query: '', source: 'all', order: 'manual'};
    filtersByLibrary.set(library, filters);
    const query = input(filters.query, 200);
    query.type = 'search';
    query.placeholder = '搜索 Topic';
    const source = select([['all','全部'], ['official','官方'], ['local','本机'], ['server','服务端']], filters.source);
    const order = select([['manual','手动顺序'], ['newest','最新在前'], ['oldest','最早在前']], filters.order);
    popover.append(field('搜索 Topic', query), field('来源', source), field('时间排序', order));
    filter.append(toggle, popover);
    const add = button('＋', () => editTopic(null));
    add.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>';
    add.title = '新建 Topic';
    add.setAttribute('aria-label', add.title);
    const actions = element('div', '', 'asset-topic-actions');
    actions.append(add, filter);
    head.append(element('h2', 'Topic'), actions);
    const list = element('div', '', 'asset-topic-list');
    const status = element('p', '', 'asset-topic-status');
    status.setAttribute('role', 'status');
    nav.append(head, list, status);
    layout.append(nav, main);
    root.replaceChildren(layout);
    let rows = [], active, modal;
    signal.addEventListener('abort', () => modal?.close(), {once: true});
    document.addEventListener('click', event => {
      if (filter.open && !filter.contains(event.target)) filter.open = false;
    }, {signal});
    filter.addEventListener('keydown', event => {
      if (event.key === 'Escape') {
        filter.open = false;
        toggle.focus();
      }
    });
    filter.addEventListener('toggle', () => { if (filter.open) query.focus(); });

    function displayRows() {
      const term = filters.query.trim().toLocaleLowerCase();
      const matches = rows.filter(row => (filters.source === 'all' || row.origin === filters.source)
        && row.title.toLocaleLowerCase().includes(term));
      const keys = new Set(matches.flatMap(row => [row.id, row.parentId]));
      const visible = rows.filter(row => keys.has(row.id));
      if (filters.order !== 'manual') visible.sort((a, b) => {
        if (!a.createdAt || !b.createdAt) return Number(Boolean(b.createdAt)) - Number(Boolean(a.createdAt));
        return (filters.order === 'newest' ? -1 : 1) * a.createdAt.localeCompare(b.createdAt);
      });
      list.replaceChildren();
      const all = button('全部资产', () => choose(null, true));
      if (!active) all.setAttribute('aria-current', 'true');
      list.append(all);
      function append(row, indent = false) {
        const line = element('div', '', 'asset-topic-row' + (indent ? ' asset-topic-child' : ''));
        const target = button(row.title, () => choose(row, true));
        target.dataset.topic = row.id;
        target.title = row.title;
        if (row.id === active?.id) target.setAttribute('aria-current', 'true');
        line.append(target);
        if (row.editable && !row.fixed) {
          const edit = button('⋯', () => editTopic(row));
          edit.setAttribute('aria-label', '管理 Topic ' + row.title);
          line.append(edit);
        }
        list.append(line);
      }
      for (const row of visible.filter(row => !row.parentId)) {
        append(row);
        visible.filter(child => child.parentId === row.id).forEach(child => append(child, true));
      }
      if (!visible.length) list.append(element('p', '没有匹配的 Topic', 'asset-topic-status'));
    }
    for (const [control, key] of [[query, 'query'], [source, 'source'], [order, 'order']]) {
      control.addEventListener('input', () => {
        filters[key] = control.value;
        displayRows();
      });
    }

    function choose(row, push) {
      active = row;
      if (push) {
        const url = new URL(location.href);
        url.searchParams.set('assetTopic', row ? row.id : 'all');
        url.searchParams.set('assetTopicLibrary', library);
        if (library === 'stcomp') url.searchParams.delete('stcompProject');
        history.pushState(history.state, '', url);
      }
      displayRows();
      if (push) list.querySelector('[aria-current]')?.focus();
      return render(main, active, item => itemControls(row, item));
    }

    async function load(preferred) {
      const result = await call('list_topics');
      rows = result.topics;
      if (['red-white','stcomp'].includes(library)) {
        rows = [{id:'storefront', origin:'official', title:'官网商品与已购资产', storefront:true}, ...rows];
      }
      const params = new URL(location.href).searchParams;
      const specifiedLibrary = params.get('assetTopicLibrary');
      let requested = !specifiedLibrary || specifiedLibrary === library ? params.get('assetTopic') : null;
      if (!specifiedLibrary && !requested && library === 'stcomp') requested = params.get('stcompTopic');
      requested = preferred ?? (requested?.startsWith('local:') ? requested.slice(6) || 'all' : requested);
      const key = aliases[requested] || requested || result.defaultTopicId;
      const row = rows.find(entry => entry.id === key) || null;
      status.textContent = result.warning || '';
      if (result.warning) status.append(' ', button('重试', () => refresh()));
      await choose(row, preferred !== undefined && requested !== params.get('assetTopic'));
    }

    async function refresh(preferred) {
      try { await load(preferred); }
      catch (error) {
        if (!signal.aborted) {
          status.replaceChildren(error.message, ' ', button('重试', () => refresh()));
          if (!main.hasChildNodes()) main.textContent = 'Topic 读取失败';
        }
      }
    }

    function formDialog(title) {
      const opener = document.activeElement;
      const dialog = modal = element('dialog', '', 'asset-details asset-topic-editor');
      const heading = element('h2', title);
      heading.id = 'assetTopicEditorTitle';
      dialog.setAttribute('aria-labelledby', heading.id);
      const header = element('header');
      const close = button('×', () => dialog.close());
      close.setAttribute('aria-label', '关闭');
      header.append(heading, close);
      const form = element('form');
      const error = element('p', '', 'asset-topic-error');
      error.setAttribute('role', 'alert');
      const footer = element('footer');
      dialog.append(header, form);
      form.append(error, footer);
      dialog.addEventListener('close', () => {
        dialog.remove();
        if (modal === dialog) modal = null;
        if (opener.isConnected) opener.focus();
      }, {once: true});
      root.append(dialog);
      return {dialog, form, error, footer};
    }
    function submit(editor, work) {
      return async event => {
        event.preventDefault();
        const controls = [...editor.form.elements].filter(node => !node.disabled);
        controls.forEach(node => { node.disabled = true; });
        try { await work(); }
        catch (error) { if (!signal.aborted) editor.error.textContent = error.message; }
        finally { controls.forEach(node => { node.disabled = false; }); }
      };
    }
    function saveButton() {
      const save = element('button', '保存');
      save.type = 'submit';
      return save;
    }
    function editTopic(row) {
      const editor = formDialog(row ? '管理 Topic' : '新建 Topic');
      const title = input(row?.title, 200);
      title.required = true;
      const hasChildren = row && rows.some(item => item.parentId === row.id);
      const parents = rows.filter(item => item.editable && !item.parentId && item.id !== row?.id);
      const parent = select([['', '一级 Topic'], ...parents.map(item => [item.id, item.title])],
        row?.parentId || '');
      parent.disabled = Boolean(hasChildren);
      editor.form.prepend(field('名称', title), field('上级 Topic', parent));
      editor.form.onsubmit = submit(editor, async () => {
        const result = await call(row ? 'update_topic' : 'create_topic', {
          topicId: row?.id, title: title.value, parentId: parent.value || null
        });
        editor.dialog.close();
        await refresh(result.topic.id);
      });
      if (row) {
        const siblings = rows.filter(item => item.editable && (item.parentId || '') === (row.parentId || ''));
        const position = siblings.findIndex(item => item.id === row.id);
        const move = beforeId => submit(editor, async () => {
          await call('update_topic', {topicId: row.id, beforeId});
          filters.order = order.value = 'manual';
          editor.dialog.close();
          await refresh();
        });
        const up = button('上移', move(siblings[position - 1]?.id));
        const down = button('下移', move(siblings[position + 2]?.id ?? null));
        up.disabled = position <= 0;
        down.disabled = position >= siblings.length - 1;
        editor.footer.append(up, down, button('删除 Topic', submit(editor, async () => {
          if (!window.confirm('删除这个空 Topic？')) return;
          await call('delete_topic', {topicId: row.id});
          editor.dialog.close();
          await refresh(active?.id === row.id ? 'all' : undefined);
        })));
      }
      editor.footer.append(saveButton());
      editor.dialog.showModal();
    }
    function editItem(topic, item) {
      const editor = formDialog(item ? '编辑条目' : '添加条目');
      const title = input(item?.title, 200);
      title.required = true;
      const description = input(item?.description, 1000, true);
      const prompt = input(item?.prompt, 40000, true);
      const destination = select(rows.filter(row => row.editable).map(row => [
        row.id, [rows.find(parent => parent.id === row.parentId)?.title, row.title].filter(Boolean).join(' / ')
      ]), topic.id);
      editor.form.prepend(field('名称', title), field('Topic', destination),
        field('描述', description), field('提示词', prompt));
      const key = crypto.randomUUID();
      editor.form.onsubmit = submit(editor, async () => {
        await call(item ? 'update_item' : 'create_item', {itemId: item?.id, itemKey: key,
          topicId: destination.value, title: title.value, description: description.value, prompt: prompt.value});
        editor.dialog.close();
        await refresh();
      });
      editor.footer.append(saveButton());
      editor.dialog.showModal();
    }
    function itemControls(topic, item) {
      const controls = element('div', '', 'asset-personal-controls');
      if (!item) {
        controls.append(button('添加条目', () => editItem(topic, null)));
        return controls;
      }
      const state = element('span', '', 'asset-topic-status');
      state.setAttribute('role', 'status');
      const stars = element('div', '', 'asset-stars');
      stars.setAttribute('aria-label', '五星评分 ' + item.title);
      stars.setAttribute('role', 'group');
      const paint = () => {
        for (const [index, star] of [...stars.children].entries()) {
          star.textContent = item.rating >= index + 1 ? '★' : '☆';
          star.setAttribute('aria-pressed', String(item.rating === index + 1));
        }
        state.textContent = item.rating ? item.rating + ' / 5' : '未评分';
      };
      for (let score = 1; score <= 5; score++) {
        const star = button('☆', async () => {
          for (const node of stars.children) node.disabled = true;
          try {
            const saved = await call('rate_item', {itemId: item.id, rating: item.rating === score ? null : score});
            item.rating = saved.item.rating;
            paint();
          } catch (error) { state.textContent = error.message; }
          finally { for (const node of stars.children) node.disabled = false; }
        });
        star.setAttribute('aria-label', score + ' 星');
        star.title = score + ' 星';
        stars.append(star);
      }
      paint();
      controls.append(stars, state, button('编辑', () => editItem(topic, item)), button('删除', async () => {
        if (!window.confirm('删除条目「' + item.title + '」？')) return;
        try {
          await call('delete_item', {itemId: item.id});
          await refresh();
        } catch (error) { state.textContent = error.message; }
      }));
      return controls;
    }
    await refresh();
  }
  window.StudioAssetTopics = {mount};
})();
