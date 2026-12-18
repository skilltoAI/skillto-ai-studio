import { readFile, writeFile } from 'node:fs/promises';

const [input, output] = process.argv.slice(2);
if (!input || !output) throw Error('用法: node perform.mjs 表演设计.json 提示词.txt');
const plan = JSON.parse((await readFile(input, 'utf8')).replace(/^\uFEFF/, ''));
function line(value, field) {
  if (typeof value !== 'string' || !value.trim() || /[\r\n]/.test(value))
    throw Error(field + ' 应为单行非空文本');
  return value.trim();
}
function stamp(s) {
  if (!Number.isInteger(s) || s < 0 || s >= 6000) throw Error('时间请用整秒');
  return [Math.floor(s / 60), s % 60].map(x => String(x).padStart(2, '0')).join(':');
}
const voices = new Map();
for (const actor of plan.cast) {
  const name = line(actor.name, '角色名');
  if (voices.has(name)) throw Error('重名角色 ' + name);
  voices.set(name, line(actor.voice, name + '声线') + '。' + line(actor.goal, name + '意图'));
}
const used = new Set();
let start = 0;
const lines = plan.beats.map(({end, who, text, play}, i) => {
  const cue = '[' + stamp(start) + '-' + stamp(end) + ']';
  if (end <= start) throw Error('第 ' + (i + 1) + ' 段结束时间必须递增');
  start = end;
  const direction = line(play, cue + '表演');
  if (who == null && text == null) return cue + direction;
  if (!voices.has(who)) throw Error(cue + ' 未定义角色 ' + who);
  if (/[“”]/.test(text)) throw Error(cue + ' 请去除台词外层双引号，内层引用用「」');
  used.add(who);
  return cue + who + '台词：“' + line(text, cue + '台词') + '” ' + direction;
});
if (!used.size || used.size !== voices.size) throw Error('请核对角色表与实际出声角色');
const prompt = [
  '生成' + start + '秒' + line(plan.scene, '场景及收音'),
  ...Array.from(voices, ([name, notes]) => name + '，' + notes),
  ...lines,
  '按时间顺序，只说各句引号内的原话各一次。保持每个角色声线一致。' +
    (plan.sound == null ? '干净人声，无配乐、旁白或环境音。' : line(plan.sound, '声音要求'))
].join('\n');
if ([...prompt].length > 5000) throw Error('提示词超过 5000 字符，请拆场');
await writeFile(output, prompt + '\n', {flag: 'wx'});
