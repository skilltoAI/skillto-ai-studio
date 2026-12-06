(() => {
  const base = '/STASS/api/v1/media';
  async function action(args) {
    const response = await fetch(base, {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(args)
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.error || '素材操作失败');
    return result;
  }

  async function upload(file) {
    if (file.size > 512 * 1024 * 1024) throw Error('文件超过 512 MiB');
    const hash = crypto.subtle ? await crypto.subtle.digest('SHA-256', await file.arrayBuffer()) : null;
    const sha256 = hash ? Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('') : undefined;
    const ticket = await action({action:'begin_upload', filename:file.name, size:file.size, sha256});
    if (ticket.complete) return ticket;
    for (let offset = ticket.offset; offset < file.size;) {
      const bytes = new Uint8Array(await file.slice(offset, offset + ticket.chunkBytes).arrayBuffer());
      let binary = '';
      for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
      const result = await action({action:'upload_chunk', uploadId:ticket.uploadId, offset, base64:btoa(binary)});
      offset = result.offset;
    }
    return action({action:'finish_upload', uploadId:ticket.uploadId});
  }

  window.stassMedia = {upload, action};
  document.addEventListener('DOMContentLoaded', () => {
    if (document.querySelector('[data-today-root]')) return;
    const sections = {tables:'table', rewrites:'manuscript', motions:'assetItem', reports:'report',
      breakdowns:'id', docs:'id', schedule:'id', tools:'id', 'browser-users':'id', stcomp:'id'};
    if (!document.querySelector('script[src*="workspace-nav.js"]')) return;
    const panel = document.createElement('details');
    panel.style.margin = '12px';
    panel.innerHTML = '<summary>附件</summary><input type="file" aria-label="上传图片、视频或音频" accept="image/*,video/*,audio/*"><span role="status"></span><ul></ul>';
    const host = document.querySelector('.rewrite-table-embed body > .app-shell') || document.body;
    host.append(panel);
    const input = panel.querySelector('input'), status = panel.querySelector('span'), list = panel.querySelector('ul');
    function target() {
      const params = new URLSearchParams(location.search);
      const section = params.get('section') || (location.pathname.endsWith('/browser-users') ? 'browser-users' : 'tables');
      return {section, objectId: params.get(sections[section]) || ''};
    }
    function show(result) {
      list.replaceChildren(...result.files.map(file => {
        const item = document.createElement('li'), link = document.createElement('a');
        link.href = file.url + '?download=1';
        link.textContent = file.filename;
        item.append(link);
        return item;
      }));
    }
    panel.addEventListener('toggle', async () => {
      if (!panel.open) return;
      try { show(await action({action:'attachments', ...target()})); }
      catch (error) { status.textContent = error.message; }
    });
    input.addEventListener('change', async () => {
      const file = input.files[0], destination = target();
      if (!file) return;
      input.disabled = true;
      status.textContent = '上传中';
      try {
        const media = await upload(file);
        const result = await action({action:'attach', ...destination, mediaId:media.mediaId});
        if (JSON.stringify(destination) === JSON.stringify(target())) show(result);
        status.textContent = '已添加';
      } catch (error) { status.textContent = error.message; }
      finally { input.disabled = false; input.value = ''; }
    });
  });
})();
