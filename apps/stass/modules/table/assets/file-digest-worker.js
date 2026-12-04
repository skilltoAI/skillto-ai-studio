// js-sha256 v0.11.1 (MIT) supplies SHA-256 when HTTP origins lack Web Crypto digest.
importScripts('./file-digest.js');
self.onmessage = async ({data: file}) => {
  try {
    const hash = self.sha256.create();
    const chunk = 1024 * 1024;
    for (let offset = 0; offset < file.size; offset += chunk) {
      hash.update(await file.slice(offset, offset + chunk).arrayBuffer());
    }
    self.postMessage({digest: hash.hex()});
  } catch (error) {
    self.postMessage({error: String(error)});
  }
};
