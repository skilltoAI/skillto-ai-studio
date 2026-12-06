const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const { createServer } = require("node:http");
const { resolve } = require("node:path");
const { test } = require("node:test");

const cli = resolve(__dirname, "../skills/skillto-ai-studio-cli/scripts/skilltoai-creator-mcp.mjs");
const testKey = "skap_generation_fixture";
const productionKey = "skap_unrelated_fixture";
const models = { name: "generation_list_models", inputSchema: { type: "object" } };

function launch(args, env, input = "") {
    const child = spawn(process.execPath, [cli, "--env", "test", ...args], { env });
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
