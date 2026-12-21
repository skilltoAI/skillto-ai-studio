(() => {
  let definitions = [];
  let initialValues = [];
  let deleteButton;
  let draftMedia = [];

  function mediaEditor(field, name, value) {
    const ids = Array.isArray(value) ? [...value] : [];
    const editor = document.createElement('div');
    editor.className = 'schema-media-editor';
    const input = Object.assign(document.createElement('input'), {type:'hidden', name});
    const list = document.createElement('ol');
    const url = Object.assign(document.createElement('input'), {type:'text', inputMode:'url', placeholder:'https://…'});
    url.setAttribute('aria-label', field.label+'素材地址');
    const type = document.createElement('select');
    type.setAttribute('aria-label', field.label+'素材类型');
    type.add(new Option('图片', 'image'));
    type.add(new Option('视频', 'video'));
    const button = (label, click) => {
      const control = Object.assign(document.createElement('button'), {type:'button', textContent:label});
      control.onclick = click;
      return control;
    };
    let replacing = null;
    function draw() {
      input.value = JSON.stringify(ids);
      list.replaceChildren(...ids.map((id, index) => {
        const item = draftMedia.find(media => media.id === id);
        const row = document.createElement('li');
        const move = offset => {
          const target = index + offset;
          [ids[index], ids[target]] = [ids[target], ids[index]];
          draw();
        };
        const up = button('上移', () => move(-1));
        const down = button('下移', () => move(1));
        up.disabled = index === 0;
        down.disabled = index === ids.length - 1;
        row.append(item?.label || item?.src || id, up, down, button('替换', () => {
          replacing = id;
          type.value = item?.type || 'image';
          url.focus();
          url.placeholder = '输入新地址或上传替换文件';
        }), button('移除', () => {
          if (replacing === id) replacing = null;
          ids.splice(index, 1);
          draw();
        }));
        return row;
      }));
    }
    function add(src, kind, label) {
      const id = crypto.randomUUID();
      draftMedia.push({id, type:kind, src, label});
      const index = ids.indexOf(replacing);
      if (index < 0) ids.push(id);
      else ids[index] = id;
      replacing = null;
      url.placeholder = 'https://…';
      draw();
    }
    editor.append(input, list, url, type, button('添加链接', () => {
      if (!/^https?:\/\//i.test(url.value)) {
        notify('请输入有效的 HTTP(S) 素材地址', true);
        return;
      }
      add(url.value, type.value, '');
      url.value = '';
    }));
    if (window.stassMedia) {
      const file = Object.assign(document.createElement('input'), {type:'file', accept:'image/*,video/*', multiple:true});
      file.setAttribute('aria-label', '上传'+field.label);
      file.onchange = async () => {
        const submit = editor.closest('form').querySelector('[type=submit]');
        file.disabled = submit.disabled = true;
        const draft = draftMedia;
        try {
          for (const original of file.files) {
            const result = await window.stassMedia.upload(original);
            const kind = result.mime.split('/')[0];
            if (!['image','video'].includes(kind)) throw Error('请选择图片或视频');
            if (draft !== draftMedia || !editor.closest('dialog')?.open) break;
            add(result.url, kind, original.name);
          }
        } catch (error) {
          notify(error.message, true);
        } finally {
          file.disabled = submit.disabled = false;
          file.value = '';
        }
      };
      editor.append(file);
    }
    draw();
    return editor;
  }

  function fieldValue(form, field, index) {
    const input = form.elements['field'+index];
    if (field.type === 'multiple_choice') return [...input.selectedOptions].map(option => option.value);
    const value = input.value;
    if (['short_video_info','media_list'].includes(field.type)) return value ? JSON.parse(value) : null;
    if (value === '') return null;
    if (field.type === 'number') return Number(value);
    if (field.type === 'boolean') return value === 'true';
    return value;
  }
  const previousVideos = openVideos;
  openVideos = row => {
    previousVideos(row);
    document.querySelectorAll('#videosList .play-link').forEach(link => link.title = '打开原视频');
  };
  openRow = function(row = null) {
    state.row = row;
    draftMedia = [...(row?.media || [])];
    definitions = [...(state.table.fields || [])];
    for (const [name, value] of Object.entries(row?.fields || {})) {
      if (!definitions.some(field => field.name === name)) definitions.push({name, label: name, type: typeof value === 'number' ? 'number' : typeof value === 'boolean' ? 'boolean' : 'text'});
    }
    $('#rowDialogTitle').textContent = row ? '编辑记录' : '添加记录';
    deleteButton ??= $('#deleteRow');
    const form = $('#rowForm');
    form.innerHTML = definitions.map((field, index) => {
      const value = row?.fields[field.name];
      const name = `field${index}`;
      let control;
      if (field.type === 'boolean') control = `<select name="${name}"><option value="">未设置</option><option value="true" ${value === true ? 'selected' : ''}>是</option><option value="false" ${value === false ? 'selected' : ''}>否</option></select>`;
      else if (['single_choice','multiple_choice'].includes(field.type)) {
        const multi = field.type === 'multiple_choice';
        const selected = multi ? (Array.isArray(value) ? value : []) : value == null ? [] : [value];
        const options = [...new Set([...(field.options || []), ...selected])];
        control = `<select name="${name}" ${multi?'multiple':''}>${multi?'':'<option value="">未设置</option>'}${options.map(option =>
          `<option value="${escapeHtml(option)}" ${selected.includes(option)?'selected':''}>${escapeHtml(field.optionLabels?.[option] || option)}</option>`
        ).join('')}</select>`;
      }
      else if (field.type === 'media_list') control = `<span data-media-editor="${index}"></span>`;
      else if (field.type === 'number') control = `<input name="${name}" type="number" step="any" value="${escapeHtml(value ?? '')}">`;
      else control = `<textarea name="${name}" rows="${['short_video_info','multiple_choice'].includes(field.type) ? 4 : 2}">${escapeHtml(value == null ? '' : typeof value === 'object' ? JSON.stringify(value, null, 2) : value)}</textarea>`;
      return `<label class="field-label">${escapeHtml(field.label || field.name)}${control}</label>`;
    }).join('') + '<div class="modal-actions"><button class="button primary" type="submit">保存</button></div>';
    if (row && deleteButton) form.querySelector('.modal-actions').prepend(deleteButton);
    form.querySelectorAll('[data-media-editor]').forEach(slot => {
      const index = Number(slot.dataset.mediaEditor);
      const field = definitions[index];
      slot.replaceWith(mediaEditor(field, 'field'+index, row?.fields[field.name]));
    });
    initialValues = definitions.map((field, index) => fieldValue(form, field, index));
    $('#rowDialog').showModal();
  };
  const previousSelect = selectTable;
  selectTable = async function(entry) {
    await previousSelect(entry);
    document.title = state.table.title || entry.table.name;
    $('#addRowButton').hidden = false;
    $('#addRowButton').textContent = '+ 添加记录';
    $('#searchInput').placeholder = '搜索记录';
    document.querySelector('.sidebar-head small').textContent = '本地资料';
    document.querySelector('.metrics').style.display = 'none';
  };
  document.addEventListener('DOMContentLoaded', () => {
    $('#rowForm').onsubmit = async event => {
      event.preventDefault();
      try {
        const fields = {}, expectedFields = {};
        definitions.forEach((field, index) => {
          const value = fieldValue(event.target, field, index);
          if (state.row && JSON.stringify(value) === JSON.stringify(initialValues[index])) return;
          if (value && field.name === 'poster_url' && field.type === 'image' &&
              ['short_video_title', 'product_url'].every(key => definitions.some(f => f.name === key)) &&
              !/^https:\/\/www\.skillto\.ai\/resources\/upload\/images\/[\w-]+(?:\/[\w-]+)*\.\w+$/.test(value)) {
            throw Error('请填写 skillto.ai 公网海报地址，可授权私域 AI 上传图片。');
          }
          fields[field.name] = value;
          expectedFields[field.name] = state.row?.fields[field.name] ?? null;
        });
        if (!state.row || Object.keys(fields).length) {
          const request = {tableId:state.table.id, action:state.row?'update':'create', rowId:state.row?.id, fields};
          if (state.row) request.expectedFields = expectedFields;
          const lists = definitions.filter(field => field.type === 'media_list');
          if (lists.some(field => Object.hasOwn(fields, field.name))) {
            const ids = new Set(lists.flatMap(field => fields[field.name] ?? state.row?.fields[field.name] ?? []));
            const previousIds = new Set(lists.flatMap(field => state.row?.fields[field.name] ?? []));
            request.media = draftMedia.filter(item => ids.has(item.id) || (!previousIds.has(item.id) && state.row?.media?.includes(item)));
            if (state.row) request.expectedMedia = state.row.media || [];
          }
          await api('/api/row', request);
        }
        $('#rowDialog').close();
        await refreshTable();
        notify('已保存到本地文件');
      } catch (error) { notify(error.message, true); }
    };
  });
})();
