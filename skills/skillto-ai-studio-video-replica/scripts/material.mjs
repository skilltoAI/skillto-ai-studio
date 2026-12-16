import { spawnSync } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { createWriteStream } from "node:fs";
import { link, lstat, mkdir, readFile, unlink, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { pipeline } from "node:stream/promises";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const cli = fileURLToPath(new URL("../../skillto-ai-studio-cli/scripts/skilltoai.mjs", import.meta.url));
const { positionals, values } = parseArgs({
  allowPositionals: true,
  options: { env: { type: "string", default: "production" } }
});
const [action, file] = positionals;
const read = async path => JSON.parse((await readFile(path, "utf8")).replace(/^\uFEFF/, ""));

function call(tool, args) {
  const result = spawnSync(process.execPath, [cli, "--env", values.env, "tools:call", tool, "--args-file", args, "--json", ...(action==="quote"?["--quote-only"]:[])],
    { encoding: "utf8", windowsHide: true, stdio: ["ignore", "pipe", "pipe"], maxBuffer: 16 * 1024 * 1024 });
  if (result.status !== 0) {
    const diagnostic = result.stdout + result.stderr;
    if (/insufficient_points|insufficient.*balance|积分不足/i.test(diagnostic)) throw new Error("积分不足，请前往 https://www.skillto.ai/pricing#recharge 充值，到账后核对原任务。https://www.skillto.ai/point-details");
    if (/401|403|unauthorized|forbidden|API_KEY/i.test(diagnostic)) throw new Error("检查 SkillTo.ai Creator Key 和权限。https://www.skillto.ai/account/creator/api-keys");
    throw new Error(tool + " 调用失败。用生成 CLI 核查凭据、请求或任务记录，保留原幂等键。");
  }
  if (result.stderr) process.stderr.write(result.stderr);
  const envelope = JSON.parse(result.stdout);
  return envelope.structuredContent ?? JSON.parse(envelope.content[0].text);
}

async function collect(output, destination) {
  const url = new URL(output.url);
  if (url.protocol !== "https:" || url.username || url.password) throw new Error("需要 HTTPS 素材地址");
  const response = await fetch(url, { redirect: "error", signal: AbortSignal.timeout(300000) });
  if (!response.ok || !response.body) throw new Error("下载失败，重新查询原任务");
  const mime = (output.mime_type || response.headers.get("content-type") || "").split(";")[0];
  if (!mime.startsWith(output.media_type + "/")) throw new Error("核对素材类型和下载地址");
  const temp = destination + "." + randomUUID() + ".part";
  try {
    await pipeline(response.body, createWriteStream(temp, { flags: "wx" }));
    await link(temp, destination);
  } finally {
    await unlink(temp).catch(() => {});
  }
  console.log(JSON.stringify({ path: destination, mime }));
}

async function main() {
  if (!["production", "test"].includes(values.env)) throw new Error("Use --env production or --env test");
  if (!["quote", "submit", "status", "collect"].includes(action) || !file || positionals.length !== 2)
    throw new Error("material.mjs quote|submit|status|collect JOB.json [--env test]");
  const { type, request, idempotency_key, batch_uuid, index = 0 } = await read(file);
  if (!["image", "video", "audio"].includes(type) || !request?.frontend_model_id || !idempotency_key?.trim() ||
      !Number.isSafeInteger(index) || index < 0) throw new Error("检查 type、request.frontend_model_id、idempotency_key 和 index");
  if (type === "video" && (action === "quote" || action === "submit")) {
    const options = request.generation_options;
    if (options?.resolution !== "720p" ||
        [request, options].some(obj => Object.keys(obj).some(key =>
          /^(width|height|video_resolution|output_resolution|size)$/i.test(key) ||
          (key.toLowerCase() === "resolution" && obj[key] !== "720p"))))
      throw new Error('视频复刻仅允许 720P。请仅用 request.generation_options.resolution = "720p" 指定分辨率。');
  }
  const root = join(dirname(file), ".skillto", values.env);
  const digest = createHash("sha256").update(JSON.stringify([type, idempotency_key, request])).digest("hex");
  const folder = join(root, digest);
  await mkdir(folder, { recursive: true, mode: 0o700 });
  const receipt = join(folder, "task.json");
  const destination = join(folder, "output-" + index);
  if (action === "collect") {
    const saved = await lstat(destination).catch(error => {
      if (error.code !== "ENOENT") throw error;
    });
    if (saved?.isFile() && saved.size > 0) {
      console.log(JSON.stringify({ path: destination, cached: true }));
      return;
    }
  }
  const args = join(folder, randomUUID() + ".json");
  await writeFile(args, JSON.stringify({ request, idempotency_key, ...(action === "submit" ? { batch_uuid } : {}) }), { mode: 0o600, flag: "wx" });
  try {
    if (action === "quote") {
      console.log(JSON.stringify(call("generation_" + type, args)));
      return;
    }
    const task = await read(receipt).catch(error => {
      if (error.code !== "ENOENT") throw error;
    });
    if (!task && action === "submit" && batch_uuid) {
      const { task_id } = call("generation_" + type, args);
      if (!/^bms_[\w-]+$/.test(task_id)) throw new Error("缺少任务回执，请用原幂等键核查");
      console.log(JSON.stringify({ task_id }));
      await writeFile(args, JSON.stringify({ task_id }));
      await link(args, receipt);
      return;
    }
    if (!task) throw new Error("未找到回执。请先在官网确认并提供 batch_uuid");
    const result = call("generation_get_task", receipt);
    console.log(JSON.stringify({ task_id: task.task_id, status: result.status, point: result.point, progress: result.progress }));
    if (action !== "collect") return;
    const output = result.outputs?.[index];
    if (!["succeeded", "partial_succeeded"].includes(result.status) || output?.media_type !== type)
      throw new Error("该序号暂无可用素材，检查原任务状态及输出");
    await collect(output, destination);
  } finally {
    await unlink(args);
  }
}

main().catch(error => {
  console.error(error.code === "EEXIST" ? "已有回执或素材，复用原文件。" : error.message);
  process.exitCode = 1;
});
