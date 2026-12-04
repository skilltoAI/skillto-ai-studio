// The workbench also runs over HTTP on a private LAN. Legacy modules use these browser APIs.
(() => {
  if (!crypto.randomUUID) {
    crypto.randomUUID = () => {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      bytes[6] = (bytes[6] & 0x0f) | 0x40;
      bytes[8] = (bytes[8] & 0x3f) | 0x80;
      const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
      return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join('-');
    };
  }
  if (!navigator.clipboard) {
    Object.defineProperty(navigator, 'clipboard', {value: {
      async writeText(text) {
        const focused = document.activeElement;
        const field = document.createElement('textarea');
        field.value = text;
        field.style.position = 'fixed';
        field.style.opacity = '0';
        (document.querySelector('dialog[open]') || document.body).append(field);
        try {
          field.select();
          if (!document.execCommand('copy')) throw new Error('浏览器未允许复制');
        } finally {
          field.remove();
          focused?.focus({preventScroll: true});
        }
      }
    }});
  }
})();
