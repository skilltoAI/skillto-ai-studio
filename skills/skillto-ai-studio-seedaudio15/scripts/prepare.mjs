import { randomUUID } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';

const [source, target] = process.argv.slice(2);
if (!source || !target) throw Error('用法: node prepare.mjs 提示词.txt 新请求.json');
const prompt = (await readFile(source, 'utf8')).trim();
if (!prompt || [...prompt].length > 5000) throw Error('提示词应为 1–5000 个字符');
const header = prompt.split(/\r?\n/, 1)[0].match(/生成\s*(\d+)\s*秒/);
if (!header) throw Error('首行请注明“生成N秒”');
let end = 0;
let count = 0;
for (const line of prompt.split(/\r?\n/)) {
  if (!line.trimStart().startsWith('[')) continue;
  const match = line.trim().match(/^\[(\d{2}):([0-5]\d)-(\d{2}):([0-5]\d)\]\s*(.+)$/);
  if (!match) throw Error('检查时间码或内容: ' + line);
  const [, m1, s1, m2, s2, cue] = match;
  const start = Number(m1) * 60 + Number(s1);
  const stop = Number(m2) * 60 + Number(s2);
  if (start !== end || stop <= start) throw Error('分段须从零开始且首尾相接，停顿可单列: ' + line);
  if (cue.includes('台词') && !/^.+?台词[：:]\s*“[^”]+”/.test(cue)) {
    throw Error('对白请使用 角色台词：“原句” 格式: ' + line);
  }
  end = stop;
  count++;
}
if (!count || end !== Number(header[1])) throw Error('检查分段及末尾与目标时长是否一致');
const job = {
  idempotency_key: randomUUID(),
  request: {
    request_id: randomUUID(),
    frontend_model_id: 'rw-doubao-seed-audio-15-generation',
    capability: 'audio.text_to_audio',
    prompt_text: prompt,
    connected_inputs: { text_inputs: [], image_inputs: [], video_inputs: [], audio_inputs: [] },
    generation_options: { generation_count: 1 },
  },
};
await writeFile(target, JSON.stringify(job, null, 2) + '\n', { flag: 'wx' });
console.log('已创建本地请求，%d 段，目标 %d 秒。', count, end);
