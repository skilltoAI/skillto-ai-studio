import { execFileSync } from 'node:child_process';
import { link, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';

const [source, target] = process.argv.slice(2);
if (!source || !target) throw Error('用法: node save-wav.mjs 任务.json 新文件.wav');
const envelope = JSON.parse((await readFile(source, 'utf8')).replace(/^\uFEFF/, ''));
const task = envelope.structuredContent ?? (envelope.content?.[0]?.text
  ? JSON.parse(envelope.content[0].text) : envelope);
if (task.status !== 'succeeded') throw Error('请回读已成功的原任务');
const tracks = task.outputs.filter(item => item.media_type === 'audio');
if (tracks.length !== 1) throw Error('请核对输出清单，单文件工具需要一条音频');
const track = tracks[0];
if (!track.url) throw Error('结果缺少音频地址');
const url = new URL(track.url, 'https://www.skillto.ai/');
if (url.protocol !== 'https:' || url.username || url.password) throw Error('需要 HTTPS 媒体地址');
const response = await fetch(url, { redirect: 'error', signal: AbortSignal.timeout(120000) });
if (!response.ok) throw Error('下载失败，回读原任务检查链接，HTTP ' + response.status);
const wav = Buffer.from(await response.arrayBuffer());
if ((track.size_bytes && wav.length !== track.size_bytes) ||
    wav.toString('ascii', 0, 4) !== 'RIFF' || wav.toString('ascii', 8, 12) !== 'WAVE') {
  throw Error('音频大小或 WAV 文件头不符');
}

const temp = await mkdtemp(join(dirname(target), '.seedaudio-'));
try {
  const file = join(temp, 'result.wav');
  await writeFile(file, wav);
  const fields = 'stream=codec_name,sample_rate,channels,duration';
  const probe = execFileSync('ffprobe', ['-v', 'error', '-select_streams', 'a:0',
    '-show_entries', fields, '-of', 'json', file], { encoding: 'utf8' });
  const [audio] = JSON.parse(probe).streams;
  if (!(Number(audio?.duration) > 0)) throw Error('音轨为空或时长无效');
  execFileSync('ffmpeg', ['-nostdin', '-v', 'error', '-xerror', '-i', file, '-f', 'null', '-']);
  await link(file, target);
  console.log(JSON.stringify({ task_id: task.task_id, file: target, bytes: wav.length, ...audio }));
} finally {
  await rm(temp, { recursive: true, force: true });
}
