const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const { createServer } = require("node:http");
const { resolve } = require("node:path");
const { test } = require("node:test");

const scripts = resolve(__dirname, "../skills/skillto-ai-studio-cli/scripts");
const cli = resolve(scripts, "skilltoai-creator-mcp.mjs");
const testKey = "skap_generation_fixture";
const productionKey = "skap_unrelated_fixture";
const models = { name: "generation_list_models", inputSchema: { type: "object" } };

function launch(args, env, input = "", entrypoint = cli) {
    const child = spawn(process.execPath, [entrypoint, "--env", "test", ...args], { env });
    let stdout = "";
    let stderr = "";
    child.stdout.setEncoding("utf8").on("data", (chunk) => { stdout += chunk; });
    child.stderr.setEncoding("utf8").on("data", (chunk) => { stderr += chunk; });
    child.stdin.on("error", (error) => { if (error.code !== "EPIPE") throw error; });
    child.stdin.end(input);
    return once(child, "close").then(([code]) => ({ code, stdout, stderr }));
}

test("bundled CLI discovers, calls, and bridges only generation tools", async (t) => {
    const requests = [];
    const server = createServer(async (request, response) => {
        const chunks = [];
        for await (const chunk of request) chunks.push(chunk);
        const rpc = JSON.parse(Buffer.concat(chunks).toString());
        requests.push({ url: request.url, auth: request.headers.authorization, ...rpc });
        let result;
        switch (rpc.method) {
            case "server/discover":
                result = { ready: true, supportedVersions: ["2026-07-28"], contract: { version: "creator-mcp-v0.3.0" } };
                break;
            case "tools/list":
                result = { tools: [models, { name: "drawing_list_projects" }] };
                break;
            case "tools/call":
                result = { content: [{ type: "text", text: testKey }] };
                break;
        }
        response.setHeader("Content-Type", "application/json");
        response.end(JSON.stringify({ jsonrpc: "2.0", id: rpc.id, result }));
    });
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    t.after(() => server.close());
    const env = {
        ...process.env,
        SKILLTO_CREATOR_API_KEY: productionKey,
        SKILLTO_WSL2_TEST_CREATOR_API_KEY: testKey,
        SKILLTO_WSL2_TEST_BASE_URL: `http://127.0.0.1:${server.address().port}`,
    };

    const status = await launch(["credential:status"], env);
    assert.equal(status.code, 0, status.stderr);
    assert.deepEqual(JSON.parse(status.stdout), { environment: "test", variable: "SKILLTO_WSL2_TEST_CREATOR_API_KEY", configured: true });
    assert.equal(requests.length, 0);

    const blocked = await launch(["tools:call", "generation_image"], env);
    assert.equal(blocked.code, 1);
    assert.match(blocked.stderr, /idempotency_key/);
    assert.equal(requests.length, 0);

    const listing = await launch(["tools:list"], env);
    assert.equal(listing.code, 0, listing.stderr);
    assert.deepEqual(JSON.parse(listing.stdout).tools, [models]);

    const called = await launch(["tools:call", models.name, "--args-json", '{"type":"image"}', "--json"], env);
    assert.equal(called.code, 0, called.stderr);
    assert.equal(JSON.parse(called.stdout).content[0].text, "[redacted]");
    assert.deepEqual(requests.at(-1).params.arguments, { type: "image" });

    const rpc = (id, method, params) => JSON.stringify({ jsonrpc: "2.0", id, method, params });
    const input = [
        rpc(1, "initialize", { protocolVersion: "2025-06-18" }),
        rpc(2, "tools/list"),
        rpc(3, "tools/call", { name: "drawing_list_projects" }),
        rpc(4, "tools/call", { name: models.name }),
    ].join("\n") + "\n";
    const stdio = await launch(["stdio"], env, input);
    assert.equal(stdio.code, 0, stdio.stderr);
    const replies = stdio.stdout.trim().split("\n").map(JSON.parse);
    assert.deepEqual(replies[1].result.tools, [models]);
    assert.equal(replies[2].result.isError, true);
    assert.equal(replies[3].result.content[0].text, "[redacted]");
    assert.ok(requests.every(({ url, auth }) => url === "/api/skillto-v2/creator-mcp" && auth === `Bearer ${testKey}`));
    assert.equal(requests.filter((request) => request.method === "tools/call").length, 2);
});

test("Studio discovers, quotes and executes paginated Douyin account collection", async (t) => {
    const calls = [];
    const operation = { platform: "douyin", surface: "", operation: "posts" };
    const quoted = new Map();
    const secondCursor = "90071992547409931";
    const tools = [
        { name: "collection_list_capabilities" },
        { name: "collection_quote" },
        { name: "collection_execute", _meta: { "skillto.ai/quoteRequired": true } },
        { name: "billing_get_batch_receipt" },
    ];
    const server = createServer(async (request, response) => {
        const chunks = [];
        for await (const chunk of request) chunks.push(chunk);
        const rpc = JSON.parse(Buffer.concat(chunks).toString());
        let result;
        if (rpc.method === "server/discover") {
            result = { ready: true, supportedVersions: ["2026-07-28"], contract: { version: "creator-mcp-v0.3.0" } };
        } else if (rpc.method === "tools/list") {
            result = { tools };
        } else {
            calls.push(rpc.params);
            const { name, arguments: args } = rpc.params;
            let data;
            if (name === "collection_list_capabilities") {
                data = { items: [operation, { platform: "tiktok", operation: "posts" }] };
            } else if (name === "collection_quote") {
                const batch = "batch-" + args.idempotency_key;
                data = { batch_uuid: batch, state: "quoted", point: { estimated: 1, reserved: 2 }, items: [
                    { tool: "collection_execute", model: "douyin.posts", estimated: 1, idempotency_key: args.idempotency_key },
                ] };
                quoted.set(batch, data);
            } else if (name === "billing_get_batch_receipt") {
                data = quoted.get(args.batch_uuid);
            } else if (name === "collection_execute") {
                const firstPage = args.params.max_cursor === "0";
                data = { status: "succeeded", records: [
                    { aweme_id: firstPage ? "7000000000000000001" : "7000000000000000002", statistics: { collect_count: 3060 } },
                ], cursor: firstPage ? secondCursor : null };
                quoted.set(args.batch_uuid, { ...quoted.get(args.batch_uuid), point: { charged: 1 } });
            }
            result = { content: [{ type: "text", text: JSON.stringify(data) }] };
        }
        response.setHeader("Content-Type", "application/json");
        response.end(JSON.stringify({ jsonrpc: "2.0", id: rpc.id, result }));
    });
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    t.after(() => server.close());
    const env = {
        ...process.env,
        SKILLTO_WSL2_TEST_CREATOR_API_KEY: testKey,
        SKILLTO_WSL2_TEST_BASE_URL: `http://127.0.0.1:${server.address().port}`,
    };
    const entry = resolve(scripts, "skilltoai.mjs");
    const list = await launch(["collect", "capabilities", "--filter", "DOUYIN.POSTS"], env, "", entry);
    assert.equal(list.code, 0, list.stderr);
    assert.deepEqual(JSON.parse(list.stdout).items, [operation]);
    const args = { ...operation, params: { sec_user_id: "fixture", count: 1, max_cursor: "0" }, idempotency_key: "first-page" };
    const invoke = ["collect", "invoke", "--args-json", JSON.stringify(args)];
    const quote = await launch([...invoke, "--quote-only"], env, "", entry);
    assert.equal(quote.code, 0, quote.stderr);
    assert.equal(JSON.parse(quote.stdout).batch_uuid, "batch-first-page");
    assert.deepEqual(calls.map(({ name }) => name), ["collection_list_capabilities", "collection_quote"]);
    assert.deepEqual(calls.at(-1).arguments, args);

    const first = await launch([...invoke, "--batch", "batch-first-page"], env, "", entry);
    assert.equal(first.code, 0, first.stderr);
    const { records, cursor } = JSON.parse(first.stdout);
    assert.equal(records[0].aweme_id, "7000000000000000001");
    assert.equal(cursor, secondCursor);
    const next = { platform: "douyin", params: { ...args.params, max_cursor: cursor }, idempotency_key: "next-page" };
    const last = await launch(["collect", "posts", "--args-json", JSON.stringify(next)], env, "", entry);
    assert.equal(last.code, 0, last.stderr);
    assert.equal(JSON.parse(last.stdout).cursor, null);
    assert.equal(JSON.parse(last.stdout).records[0].aweme_id, "7000000000000000002");
    const executions = calls.filter(({ name }) => name === "collection_execute");
    assert.deepEqual(executions.map(call => call.arguments.params.max_cursor), ["0", secondCursor]);
    assert.deepEqual(executions.map(call => call.arguments.batch_uuid), ["batch-first-page", "batch-next-page"]);

    const fs=await import("node:fs/promises");
    const {tmpdir}=await import("node:os");
    const dir=await fs.mkdtemp(resolve(tmpdir(),"studio-page-check-"));
    const output=resolve(dir,"run.json");
    const paged=await launch(["collect","posts","--args-json",JSON.stringify(args),
        "--max-pages","2","--max-points","3","--output",output],env,"",entry);
    assert.equal(paged.code,0,paged.stderr);
    const report=JSON.parse(paged.stdout);
    assert.equal(report.complete,true);
    assert.equal(report.charged,2);
    assert.equal(report.coverage.unique,2);
    assert.equal(report.pages[1].new_records,1);
    assert.equal(report.unsettled_reserved,0);
    assert.deepEqual(calls.filter(c=>c.name==="collection_execute").slice(-2).map(c=>c.arguments.params.max_cursor),["0",secondCursor]);
    const resumed=await launch(["collect","posts","--resume",output],env,"",entry);
    assert.equal(resumed.code,0,resumed.stderr);
    assert.equal(calls.filter(c=>c.name==="collection_execute").length,4);
});
