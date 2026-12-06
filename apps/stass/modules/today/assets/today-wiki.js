import {Editor, Node, AllSelection, TextSelection, StarterKit, Image, TaskItem, TaskList, DragHandle, Placeholder,
  TableKit, Details, DetailsSummary, DetailsContent} from './today-editor-vendor.js';
import {api, el, button, home, itemUrl, url, actionForm, field, input} from './today-common.js';

const SerialReference = Node.create({
  name: 'serialReference',
  group: 'block',
  atom: true,
  addAttributes() { return {serial: {default: ''}}; },
  parseHTML() { return [{tag: 'div[data-serial-reference]'}]; },
  renderHTML({node}) {
    return ['div', {'data-serial-reference': node.attrs.serial}, ['a',
      {href: home + 'resolve?serial=' + encodeURIComponent(node.attrs.serial), target: '_blank', rel: 'noopener noreferrer'},
      node.attrs.serial]];
  },
});

const blockCommands = [
  ['¶', '正文', 'text paragraph', chain => chain.setParagraph()],
  ['H1', '一级标题', 'heading h1', chain => chain.setHeading({level: 1})],
  ['H2', '二级标题', 'heading h2', chain => chain.setHeading({level: 2})],
  ['H3', '三级标题', 'heading h3', chain => chain.setHeading({level: 3})],
  ['•', '项目符号列表', 'bullets unordered', chain => chain.toggleBulletList()],
  ['1.', '编号列表', 'ordered numbered', chain => chain.toggleOrderedList()],
  ['☑', '任务列表', 'todo checklist', chain => chain.toggleTaskList()],
  ['❯', '折叠块', 'toggle details', chain => chain.setDetails()],
  ['❝', '引用段落', 'quote', chain => chain.setBlockquote()],
  ['</>', '代码块', 'code', chain => chain.setCodeBlock()],
  ['―', '分隔线', 'divider', chain => chain.setHorizontalRule()],
  ['▦', '表格', 'table', chain => chain.insertTable({rows: 3, cols: 3, withHeaderRow: true})],
];

const pages = [['今日概览', 'overview'], ['Backlog', 'backlog'], ['进行中', 'doing'], ['已完成', 'done'],
  ['看板', 'board'], ['日程安排', 'calendar'], ['甘特图', 'gantt']];
let editorCount = 0;

export function createWikiEditor({content, editable, onUpdate, onSave, onImage, lifetime}) {
  const editorRoot = el('div', {class: 'today-editor'});
  const menuId = 'today-wiki-menu-' + ++editorCount;
  const menu = el('div', {id: menuId, class: 'today-wiki-menu', hidden: true, role: 'listbox'});
  const bubble = el('div', {class: 'today-wiki-bubble', hidden: true, role: 'toolbar', 'aria-label': '选中文字格式'});
  const table = el('div', {class: 'today-wiki-table-tools', hidden: true, role: 'toolbar', 'aria-label': '编辑表格'});
  const outline = el('nav', {class: 'today-wiki-outline', hidden: true, 'aria-label': '正文目录'});
  const sideNote = el('div', {class: 'today-wiki-header'}, el('span', {}, '正文'),
    el('span', {class: 'today-wiki-hint'}, el('kbd', {}, '/'), ' 插入块', el('kbd', {}, '@'), ' 引用'));
  const picture = input('picture', '', {type: 'file', accept: 'image/*', hidden: true});
  const grip = el('div', {class: 'today-wiki-grip', title: '拖动块排序', 'aria-hidden': 'true'}, '⠿');
  const plus = button('+', openBlocks, 'today-wiki-plus', {'aria-label': '插入内容块', title: '插入内容块'});
  const area = el('section', {class: 'today-editor-area', 'aria-label': '正文'}, editable && sideNote,
    editorRoot, editable && plus, bubble, menu, table, picture);
  let active;
  let dismissed;
  let choices = [];
  let selected = 0;
  let searchTimer;
  let lookup;
  let frame;

  function keepSelection(control) {
    control.addEventListener('mousedown', event => event.preventDefault());
    return control;
  }
  keepSelection(plus);

  function addLink() {
    actionForm('添加链接', [field('链接地址', input('href', '', {type: 'url', required: true}))], values => {
      if (!/^https?:\/\//i.test(values.get('href'))) throw Error('请输入 HTTP 或 HTTPS 链接');
      editor.chain().focus().extendMarkRange('link').setLink({href: values.get('href')}).run();
    }, '添加');
  }
  function addReference() {
    actionForm('插入 STASS 引用', [field('STASP 或 STASR 编号', input('serial', '', {required: true, maxLength: 13}))],
      values => {
        const serial = values.get('serial').trim().toUpperCase();
        if (!/^STAS(?:P[A-Z0-9]{6}|R[A-Z0-9]{8})$/.test(serial)) throw Error('编号格式无效');
        editor.chain().focus().insertContent({type: 'serialReference', attrs: {serial}}).run();
      }, '插入');
  }
  picture.addEventListener('change', () => {
    const file = picture.files[0];
    picture.value = '';
    if (file) onImage(file);
  });
  const blocks = [...blockCommands,
    ['▧', '图片', 'image upload', chain => { chain.run(); picture.click(); }],
    ['↗', 'STASS 引用', 'serial reference', chain => { chain.run(); addReference(); }],
  ];

  function place(control, left, top) {
    const rect = area.getBoundingClientRect();
    control.style.left = Math.max(0, Math.min(left - rect.left, rect.width - control.offsetWidth)) + 'px';
    control.style.top = top - rect.top + 'px';
  }

  function closeMenu() {
    clearTimeout(searchTimer);
    lookup?.abort();
    active = undefined;
    menu.hidden = true;
    editor.view.dom.removeAttribute('aria-controls');
    editor.view.dom.removeAttribute('aria-activedescendant');
  }

  function highlight(scroll = false) {
    [...menu.querySelectorAll('[role=option]')].forEach((option, index) => {
      option.setAttribute('aria-selected', String(index === selected));
      if (index === selected) {
        editor.view.dom.setAttribute('aria-activedescendant', option.id);
        if (scroll) {
          const row = option.getBoundingClientRect();
          const viewport = menu.getBoundingClientRect();
          if (row.bottom > viewport.bottom) menu.scrollTop += row.bottom - viewport.bottom;
          if (row.top < viewport.top) menu.scrollTop -= viewport.top - row.top;
        }
      }
    });
  }

  function renderMenu(options, message, preserve = false) {
    choices = options;
    if (!preserve) selected = 0;
    if (!options.length) editor.view.dom.removeAttribute('aria-activedescendant');
    const title = active.kind === 'page' ? '引用事项或页面' : '插入内容块';
    menu.setAttribute('aria-label', title);
    editor.view.dom.setAttribute('aria-controls', menuId);
    menu.replaceChildren(el('div', {class: 'today-wiki-menu-title'}, title),
      ...options.map(({icon, label, detail}, index) => {
        const option = keepSelection(button('', () => choose(index), 'today-wiki-option',
          {id: menuId + '-' + index, role: 'option', tabIndex: -1}));
        option.append(el('span', {'aria-hidden': 'true'}, icon), el('span', {}, label),
          ...(detail ? [el('small', {}, detail)] : []));
        return option;
      }),
      message && el('div', {class: 'today-wiki-menu-title', role: 'status'}, message));
    menu.hidden = false;
    highlight();
    positionMenu();
  }

  function positionMenu() {
    const rect = editor.view.coordsAtPos(active.from);
    const dialogRect = area.closest('dialog')?.getBoundingClientRect();
    const top = Math.max(dialogRect?.top ?? document.querySelector('.workspace-nav')?.getBoundingClientRect().bottom ?? 0, 0);
    const bottom = Math.min(window.innerHeight, dialogRect?.bottom ?? Infinity);
    const spaceAbove = rect.top - top - 8;
    const spaceBelow = bottom - rect.bottom - 8;
    const above = spaceBelow < Math.min(menu.scrollHeight, 288) && spaceAbove > spaceBelow;
    menu.style.maxHeight = Math.min(288, Math.max(72, above ? spaceAbove : spaceBelow)) + 'px';
    place(menu, rect.left, above ? rect.top - menu.offsetHeight - 6 : rect.bottom + 6);
  }

  function choose(index) {
    const option = choices[index];
    if (!active || !option) return;
    const {kind, from, to, after} = active;
    closeMenu();
    const chain = editor.chain().focus();
    if (from !== to) chain.deleteRange({from, to});
    if (after !== undefined) {
      const position = after - (to - from);
      chain.insertContentAt(position, {type: 'paragraph'}).setTextSelection(position + 1);
    }
    if (kind === 'block') {
      const result = option.apply(chain);
      result?.run();
      return;
    }
    chain.insertContentAt(from, [
      {type: 'text', text: option.label, marks: [{type: 'link', attrs: {href: option.href}}]},
      {type: 'text', text: ' '},
    ]).unsetLink().run();
  }

  function showBlocks(query) {
    const matching = blocks.filter(([, label, keywords]) => (label + ' ' + keywords).toLowerCase().includes(query.toLowerCase()));
    renderMenu(matching.map(([icon, label, , command]) => ({icon, label, apply: command})),
      matching.length ? '' : '没有匹配的内容块');
  }

  function showPages(query) {
    const matches = pages.filter(([label]) => label.toLowerCase().includes(query.toLowerCase()))
      .map(([label, view]) => ({icon: '↗', label, detail: '页面', href: url(view)}));
    renderMenu(matches, '正在搜索事项…');
    const request = active;
    lookup = new AbortController();
    const requestSignal = AbortSignal.any([lifetime, lookup.signal]);
    searchTimer = setTimeout(async () => {
      try {
        const result = await api('list_items', {q: query, limit: 7}, false, requestSignal);
        if (active !== request) return;
        const found = result.items.map(item => ({icon: '↗', label: item.title, detail: item.serial, href: itemUrl(item.id)}));
        const options = [...matches, ...found];
        renderMenu(options, options.length ? '' : '没有匹配的事项或页面', true);
      } catch (error) {
        if (active === request && error.name !== 'AbortError') renderMenu(matches, '无法搜索事项，请重试', true);
      }
    }, 160);
  }

  function openBlocks() {
    editor.commands.focus();
    const {$from} = editor.state.selection;
    if (!$from.depth) return;
    const blank = $from.depth === 1 && $from.parent.type.name === 'paragraph' && !$from.parent.content.size;
    const after = blank ? undefined : $from.after(1);
    const anchor = blank ? $from.pos : $from.end(1);
    closeMenu();
    active = {kind: 'block', from: anchor, to: anchor, after, manual: true};
    bubble.hidden = true;
    showBlocks('');
  }

  function syncMenu(selection) {
    if (active?.manual) return;
    const {$from, empty} = selection;
    const before = $from.parent.isTextblock && !$from.parent.type.spec.code ?
      $from.parent.textBetween(0, $from.parentOffset, '', '\ufffc') : '';
    const slash = empty && $from.parent.type.name === 'paragraph' &&
      before.match(/(?:^|[\s。！？；：，、])[/／]([^/／]{0,40})$/);
    const page = empty && (before.match(/(?:^|\s)@([^\s@]{0,50})$/) || before.match(/\[\[([^\[\]]{0,50})$/));
    const match = slash || page;
    const query = match?.[1];
    const kind = slash ? 'block' : 'page';
    if (!match) {
      dismissed = undefined;
      if (active) closeMenu();
      return;
    }
    const from = $from.pos - query.length - (match[0].startsWith('[[') ? 2 : 1);
    const key = [from, kind, query].join(':');
    if (key === dismissed || key === active?.key) return;
    closeMenu();
    active = {key, kind, from, to: $from.pos};
    if (slash) {
      const hasText = before.slice(0, before.length - query.length - 1).trim() ||
        $from.parentOffset < $from.parent.content.size;
      if (hasText) active.after = $from.after(1);
      showBlocks(query.trim());
    }
    else showPages(query.trim());
  }

  function handleKey(event) {
    if (event.isComposing) return false;
    if (event.key.toLowerCase() === 's' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      onSave();
      return true;
    }
    if (!active) return false;
    if (event.key === 'Escape') {
      dismissed = active.key;
      closeMenu();
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      const step = event.key === 'ArrowDown' ? 1 : -1;
      if (choices.length) selected = (selected + step + choices.length) % choices.length;
      highlight(true);
    } else if (event.key === 'Enter' && choices.length && !event.shiftKey) {
      choose(selected);
    } else {
      if (active.manual && !['Shift', 'Control', 'Alt', 'Meta'].includes(event.key)) closeMenu();
      return false;
    }
    event.preventDefault();
    return true;
  }

  const marks = [
    ['B', '加粗', 'bold', 'toggleBold'], ['I', '斜体', 'italic', 'toggleItalic'],
    ['U', '下划线', 'underline', 'toggleUnderline'], ['S', '删除线', 'strike', 'toggleStrike'],
    ['</>', '行内代码', 'code', 'toggleCode'],
  ];
  const markButtons = marks.map(([symbol, label, mark, command]) =>
    [mark, keepSelection(button(symbol, () => editor.chain().focus()[command]().run(), '',
      {'aria-label': label, title: label}))]);
  bubble.append(...markButtons.map(([, control]) => control),
    keepSelection(button('链接', addLink, '', {title: '链接'})));

  const tableButtons = [
    ['加行', 'addRowAfter'], ['加列', 'addColumnAfter'], ['删行', 'deleteRow'], ['删列', 'deleteColumn'],
    ['合并 / 拆分', 'mergeOrSplit'], ['删除表格', 'deleteTable'],
  ].map(([label, command]) => [command,
    keepSelection(button(label, () => editor.chain().focus()[command]().run()))]);
  table.append(...tableButtons.map(([, control]) => control));

  function syncControls() {
    if (!editable || !area.isConnected) return;
    const selection = editor.state.selection;
    const focused = editor.isFocused;
    const textSelected = (selection instanceof TextSelection && !selection.empty) ||
      (selection instanceof AllSelection && Boolean(editor.state.doc.textContent));
    const inTable = editor.isActive('table');
    bubble.hidden = !focused || !textSelected || Boolean(active);
    table.hidden = !focused || !inTable || !bubble.hidden || Boolean(active);
    if (!bubble.hidden) {
      const start = editor.view.coordsAtPos(selection.from);
      place(bubble, start.left, start.top - bubble.offsetHeight - 6);
      markButtons.forEach(([mark, control]) => control.setAttribute('aria-pressed', String(editor.isActive(mark))));
    }
    if (!table.hidden) {
      const start = editor.view.coordsAtPos(selection.head);
      place(table, start.left, start.top - table.offsetHeight - 6);
      tableButtons.forEach(([command, control]) => { control.disabled = !editor.can()[command](); });
    }
    const {$from} = selection;
    const node = editor.view.nodeDOM($from.depth ? $from.before(1) : selection.from);
    if (node instanceof HTMLElement) {
      plus.style.top = Math.max(node.getBoundingClientRect().top - area.getBoundingClientRect().top, 36) + 'px';
    }
  }

  function scheduleControls() {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      if (active && area.isConnected) positionMenu();
      syncControls();
    });
  }

  function updateOutline() {
    const headings = [];
    editor.state.doc.descendants((node, pos) => {
      if (node.type.name === 'heading' && node.textContent.trim()) {
        headings.push(button(node.textContent, () => {
          editor.view.nodeDOM(pos)?.scrollIntoView({block: 'center'});
          if (editable) editor.chain().focus(pos + 1, {scrollIntoView: false}).run();
        }, 'today-wiki-outline-' + node.attrs.level));
      }
    });
    outline.replaceChildren(el('h2', {}, '正文目录'), ...headings);
    outline.hidden = !headings.length;
  }

  const editor = new Editor({
    element: editorRoot, content, editable, injectCSS: false,
    extensions: [StarterKit.configure({link: {openOnClick: false, defaultProtocol: 'https'}, dropcursor: {color: '#141518'}}),
      Image, TaskList, TaskItem.configure({nested: true}), SerialReference,
      Placeholder.configure({placeholder: '输入正文，或键入 / 添加内容块'}),
      TableKit.configure({table: {resizable: true}}), Details.configure({persist: true}), DetailsSummary, DetailsContent,
      ...(editable ? [DragHandle.configure({render: () => grip,
        computePositionConfig: {placement: 'left-start', strategy: 'absolute'}})] : [])],
    editorProps: {
      attributes: {'aria-label': '事项正文', role: 'textbox', 'aria-multiline': 'true', spellcheck: 'false'},
      handleKeyDown(_view, event) { return handleKey(event); },
      handleClick(_view, _position, event) {
        const anchor = event.target.closest?.('a[href]');
        if (anchor && (!editable || anchor.getAttribute('href').startsWith(home) || event.ctrlKey || event.metaKey)) {
          event.preventDefault();
          window.open(anchor.href, '_blank', 'noopener,noreferrer');
          return true;
        }
        return false;
      },
    },
    onUpdate({editor: changed}) {
      onUpdate(changed.getJSON());
      updateOutline();
    },
    onTransaction({editor: changed, transaction}) {
      if (editable && (transaction.docChanged || transaction.selectionSet) && changed.isFocused) {
        if (active?.manual) closeMenu();
        syncMenu(changed.state.selection);
      }
      scheduleControls();
    },
    onBlur({event}) {
      if (!area.contains(event.relatedTarget) && active) closeMenu();
      scheduleControls();
    },
  });
  updateOutline();
  scheduleControls();
  area.addEventListener('pointerdown', event => {
    if (active?.manual && editorRoot.contains(event.target)) closeMenu();
  }, {signal: lifetime});
  window.addEventListener('resize', scheduleControls, {signal: lifetime});
  window.addEventListener('scroll', scheduleControls, {capture: true, passive: true, signal: lifetime});
  lifetime.addEventListener('abort', () => {
    closeMenu();
    cancelAnimationFrame(frame);
    editor.destroy();
  }, {once: true});
  return {editor, area, outline, updateOutline};
}
