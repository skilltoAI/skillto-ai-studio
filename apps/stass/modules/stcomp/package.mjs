import { createHash, randomInt } from 'node:crypto';
import { readFile, readdir, mkdir, stat, lstat, realpath, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { join, basename, resolve, extname } from 'node:path';
import { tmpdir } from 'node:os';
import AdmZip from 'adm-zip';
import Ajv from 'ajv/dist/2020.js';

const ajv = new Ajv({allErrors: true, strict: true});
const alphabet = 'abcdefghijklmnopqrstuvwxyz0123456789';
const maxPackage = 512 * 1024 * 1024;
export const packageName = /^[a-z][a-z0-9]{7}$/;
export const digest = data => createHash('sha256').update(data).digest('hex');
export const json = async path => JSON.parse((await readFile(path, 'utf8')).replace(/^\uFEFF/, ''));
export const schema = async name => json(new URL(name + '.schema.json', import.meta.url));
export const writeJson = (path, value) => writeFile(path, JSON.stringify(value, null, 2) + '\n', {flag: 'wx'});
export function check(contract, value, label) {
  const validator = ajv.compile(contract);
  if (!validator(value)) {
    const errors = validator.errors.map(error => ({
      field: error.instancePath || '/', message: error.message, ...error.params,
    }));
    throw Object.assign(new Error(label), {details: errors});
  }
}
export function relative(path) {
  if (typeof path !== 'string' || !path.split('/').every(part =>
    /^[a-zA-Z0-9][a-zA-Z0-9._-]*$/.test(part) && !part.endsWith('.') &&
    !/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(part))) {
    throw new Error('Invalid package path: ' + path);
  }
  return path;
}
function allowed(path) {
  relative(path);
  if (/^(stcomp\.json|content\.schema\.json|demo\.json|integrity\.json)$/.test(path)) return;
  const ext = extname(path).toLowerCase();
  const extensions = {
    compositions: ['.mjs', '.js', '.css'],
    assets: ['.css', '.jpg', '.jpeg', '.png', '.webp', '.avif', '.gif', '.mp4', '.webm', '.wav', '.mp3', '.ogg', '.woff', '.woff2', '.ttf', '.json'],
    licenses: ['.txt', '.md'],
  };
  if (!extensions[path.split('/')[0]]?.includes(ext) || path.split('/').length < 2) {
    throw new Error('Unexpected package file: ' + path);
  }
}
async function list(root, prefix = '') {
  const found = [];
  for (const entry of await readdir(join(root, prefix), {withFileTypes: true})) {
    const path = prefix + entry.name;
    relative(path);
    if (entry.isDirectory()) found.push(...await list(root, path + '/'));
    else if (entry.isFile()) {
      allowed(path);
      found.push(path);
    } else throw new Error('Package links and special files are prohibited: ' + path);
  }
  return found.sort();
}
function unique(paths) {
  if (paths.length > 5000 || new Set(paths.map(path => path.toLowerCase())).size !== paths.length) {
    throw new Error('Duplicate package paths or too many files');
  }
}
export async function unpack(input, root) {
  const archive = new AdmZip(input);
  const entries = archive.getEntries();
  unique(entries.map(entry => entry.entryName.replace(/\/$/, '')));
  let size = 0;
  for (const entry of entries) {
    relative(entry.entryName.replace(/\/$/, ''));
    const type = (entry.attr >>> 16) & 0xf000;
    if (type && type !== (entry.isDirectory ? 0x4000 : 0x8000)) throw new Error('ZIP contains a special file');
    if (entry.isDirectory) continue;
    allowed(entry.entryName);
    size += entry.header.size;
    if (size > maxPackage) throw new Error('ZIP expands beyond 512 MiB');
    const path = join(root, entry.entryName);
    await mkdir(resolve(path, '..'), {recursive: true});
    const data = entry.getData();
    if (data.length !== entry.header.size) throw new Error('Invalid ZIP entry size');
    await writeFile(path, data, {flag: 'wx'});
  }
}
export async function withPackage(input, callback, {draft = false} = {}) {
  const source = resolve(input);
  const info = await lstat(source);
  const zip = info.isFile() && extname(source) === '.zip';
  if ((!zip && !info.isDirectory()) || info.size > maxPackage) throw new Error('Expected a template directory or ZIP');
  if (!draft && !packageName.test(basename(source, zip ? '.zip' : undefined))) {
    throw new Error('Expected a random eight-character package name');
  }
  const temporary = zip ? await mkdtemp(join(tmpdir(), 'stcomp-')) : null;
  try {
    if (zip) await unpack(source, temporary);
    const root = await realpath(temporary || source);
    const paths = (await list(root)).filter(path => path !== 'integrity.json');
    unique(paths);
    const files = {};
    let bytes = 0;
    for (const path of paths) {
      bytes += (await stat(join(root, path))).size;
      if (bytes > maxPackage) throw new Error('Package exceeds 512 MiB');
      files[path] = digest(await readFile(join(root, path)));
    }
    const hash = digest(JSON.stringify(files));
    if (!draft) {
      const expected = await json(join(root, 'integrity.json'));
      if (expected.digest !== hash || JSON.stringify(expected.files) !== JSON.stringify(files)) {
        throw new Error('Package integrity mismatch');
      }
    }
    const manifest = await json(join(root, 'stcomp.json'));
    const contentSchema = await json(join(root, 'content.schema.json'));
    check(await schema('stcomp'), manifest, 'Invalid template manifest');
    if (contentSchema.type !== 'object' || contentSchema.additionalProperties !== false ||
        !contentSchema.properties || '$ref' in contentSchema) {
      throw new Error('Content schema must declare a closed object');
    }
    for (const [key, slot] of Object.entries(contentSchema.properties)) {
      if (/(^|[-_.])(code|script|html|css|javascript|source)($|[-_.])/i.test(key)) throw new Error('Reserved slot: ' + key);
      if (!['string', 'integer', 'number', 'boolean', 'array'].includes(slot.type) ||
          (slot.type === 'array' && (!Number.isSafeInteger(slot.maxItems) || !['string','number','integer','boolean'].includes(slot.items?.type)))) {
        throw new Error('Unsupported content slot: ' + key);
      }
    }
    for (const comp of manifest.compositions) {
      if (!comp.entry.startsWith('compositions/') || !comp.entry.endsWith('.mjs') || !files[comp.entry] ||
          comp.startFrame + comp.durationFrames > manifest.timing.nativeFrames) throw new Error('Invalid composition: ' + comp.id);
    }
    if (new Set(manifest.compositions.map(comp => comp.id)).size !== manifest.compositions.length ||
        manifest.timing.minFrames > manifest.timing.nativeFrames ||
        manifest.timing.maxFrames < manifest.timing.nativeFrames ||
        (manifest.timing.maxFrames > manifest.timing.nativeFrames && manifest.timing.holdFrame === undefined) ||
        manifest.timing.holdFrame >= manifest.timing.nativeFrames ||
        manifest.keyframes.some(frame => frame >= manifest.timing.nativeFrames) ||
        !manifest.licenses.every(path => path.startsWith('licenses/') && files[path]) ||
        !Object.values(manifest.media).every(slot => slot.min <= slot.max)) throw new Error('Invalid template capabilities');
    for (const effect of manifest.effects || []) {
      if (!effect.file.startsWith('assets/') || !files[effect.file] ||
          effect.startFrame + effect.durationFrames > manifest.timing.nativeFrames) throw new Error('Invalid sound effect');
    }
    const demo = files['demo.json'] ? await json(join(root, 'demo.json')) : null;
    if (demo) {
      check(contentSchema, demo.content, 'Invalid demo content');
      for (const entries of Object.values(demo.media || {})) {
        for (const path of entries) if (!path.startsWith('assets/') || !files[path]) throw new Error('Invalid demo asset');
      }
    }
    return await callback({root, manifest, contentSchema, demo, files, digest: hash});
  } finally {
    if (temporary) await rm(temporary, {recursive: true, force: true});
  }
}
export async function randomDirectory(parent) {
  await mkdir(parent, {recursive: true});
  while (true) {
    const key = alphabet[randomInt(26)] + Array.from({length: 7}, () => alphabet[randomInt(36)]).join('');
    try {
      await mkdir(join(parent, key));
      return join(parent, key);
    } catch (error) {
      if (error.code !== 'EEXIST') throw error;
    }
  }
}
export async function pack(source, destination) {
  return withPackage(source, async pkg => {
    const output = await randomDirectory(destination);
    const archive = new AdmZip();
    const integrity = {digest: pkg.digest, files: pkg.files};
    try {
      for (const path of Object.keys(pkg.files)) {
        const data = await readFile(join(pkg.root, path));
        if (digest(data) !== pkg.files[path]) throw new Error('Package changed while packing');
        await mkdir(resolve(output, path, '..'), {recursive: true});
        await writeFile(join(output, path), data, {flag: 'wx'});
        archive.addFile(path, data);
      }
      await writeJson(join(output, 'integrity.json'), integrity);
      archive.addFile('integrity.json', Buffer.from(JSON.stringify(integrity, null, 2) + '\n'));
      const zip = output + '.zip';
      const bytes = archive.toBuffer();
      await writeFile(zip, bytes, {flag: 'wx'});
      return {directory: output, zip, packageDigest: pkg.digest, zipSha256: digest(bytes)};
    } catch (error) {
      await rm(output, {recursive: true, force: true});
      throw error;
    }
  }, {draft: true});
}
