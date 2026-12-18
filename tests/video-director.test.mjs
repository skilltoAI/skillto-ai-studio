import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtemp, readFile, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";

const bridge = fileURLToPath(new URL("../skills/skillto-ai-studio-video-replica/scripts/material.mjs", import.meta.url));

test("Creator material quotes, resumes a receipt and downloads without forwarding credentials", async t => {
  const dir = await mkdtemp(join(tmpdir(), "director-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const mock = join(dir, "mock.mjs");
  await writeFile(mock, `
    import { appendFileSync } from "node:fs";
    globalThis.fetch = async (url, options) => {
      if (String(url) === "https://media.invalid/take") {
        if (options.headers) throw new Error("unexpected headers");
        return new Response("fixture", { headers: { "content-type": "video/mp4" } });
      }
      const { id, method, params } = JSON.parse(options.body);
      let result = { ready: true, supportedVersions: ["2026-07-28"], contract: { version: "creator-mcp-v0.3.0" } };
      if (method === "tools/list") result = { tools: ["billing_quote_batch","billing_get_batch_receipt", "generation_video", "generation_get_task"].map(name => ({ name, _meta: { "skillto.ai/quoteRequired": true } })) };
      if (method === "tools/call") {
        appendFileSync("calls", JSON.stringify(params) + "\\n");
        const payload = {
          generation_video: { task_id: "bms_fixture" },
          billing_quote_batch: { batch_uuid:"00000000-0000-4000-8000-000000000001", point:{estimated:5,reserved:5},items:[{tool:"generation_video",estimated:5}] },
          billing_get_batch_receipt: { batch_uuid:params.arguments.batch_uuid,state:"quoted",items:[{tool:"generation_video",estimated:5,idempotency_key:params.arguments.batch_uuid?.endsWith("2")?"empty":"first"}] },
          generation_get_task: { status: "succeeded", outputs: [{ media_type: "video", url: "https://media.invalid/take" }] }
        }[params.name];
        result = params.arguments.idempotency_key === "empty"
          ? { isError: true, content: [{ type: "text", text: "insufficient_points" }] }
          : { content: [{ type: "text", text: JSON.stringify(payload) }] };
      }
      return Response.json({ jsonrpc: "2.0", id, result });
    };
  `);
  const env = { ...process.env, NODE_OPTIONS: "--import=" + pathToFileURL(mock).href,
    SKILLTO_WSL2_TEST_BASE_URL: "http://127.0.0.1:1", SKILLTO_WSL2_TEST_CREATOR_API_KEY: "skap_fixture" };
  const job = { type: "video", request: { frontend_model_id: "model-fixture" }, idempotency_key: "first" };
  await writeFile(join(dir, "job.json"), JSON.stringify(job));
  function run(action, approved = false, status = 0) {
    const args = [bridge, action, "job.json", "--env", "test"];

    const result = spawnSync(process.execPath, args, { cwd: dir, env, encoding: "utf8" });
    assert.equal(result.status, status, result.stderr);
    return status === 0 ? result.stdout : result.stdout + result.stderr;
  }
  for (const options of [undefined, {}, {resolution:"1080p"}, {resolution:"480p"}, {resolution:"720p",width:1920}]) {
    job.request.generation_options = options;
    await writeFile(join(dir,"job.json"), JSON.stringify({...job,batch_uuid:"blocked"}));
    for (const action of ["quote","submit"]) assert.match(run(action,false,1), /720P/);
  }
  job.request.generation_options = {resolution:"720p"};
  await writeFile(join(dir,"job.json"), JSON.stringify(job));
  assert.match(run("submit", false, 1), /batch_uuid/);
  const quote = JSON.parse(run("quote"));
  assert.equal(quote.point.estimated, 5);
  job.batch_uuid = quote.batch_uuid;
  await writeFile(join(dir, "job.json"), JSON.stringify(job));
  assert.equal(JSON.parse(run("submit", true)).task_id, "bms_fixture");
  assert.equal(JSON.parse(run("submit", true)).status, "succeeded");
  const saved = JSON.parse(run("collect").trim().split("\n").at(-1));
  assert.equal(await readFile(join(dir, saved.path), "utf8"), "fixture");
  assert.equal(JSON.parse(run("collect")).cached, true);
  const calls = (await readFile(join(dir, "calls"), "utf8")).trim().split("\n").map(JSON.parse);
  assert.deepEqual(calls.map(c => c.name), ["billing_quote_batch","billing_get_batch_receipt","generation_video","billing_get_batch_receipt","generation_get_task","generation_get_task"]);
  assert.deepEqual(calls[2].arguments, { request:job.request,batch_uuid:quote.batch_uuid,idempotency_key:"first" });
  assert.deepEqual(calls[4].arguments, { task_id: "bms_fixture" });
  await writeFile(join(dir, "job.json"), JSON.stringify({ ...job, batch_uuid:quote.batch_uuid.slice(0,-1)+"2", idempotency_key: "empty" }));
  assert.match(run("submit", true, 1), /point-details/);
});
