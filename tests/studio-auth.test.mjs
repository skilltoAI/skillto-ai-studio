import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { createServer } from "node:http";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { createDeviceLogin, vault } from "../skills/skillto-ai-studio-cli/scripts/device.mjs";

const fixtureID = "20c15e8a-6823-4d94-b50c-f60dee8605c0";
const exchangeSecret = "b".repeat(64);
const fixtureKey = "skap_device_fixture";
const cli = fileURLToPath(new URL("../skills/skillto-ai-studio-cli/scripts/skilltoai.mjs", import.meta.url));

test("a non-interactive host can open, display, and resume a binding", async () => {
    const credentials = new Map();
    const opened = [];
    const exchanges = [];
    let requests = 0;
    let browserApproved = false;
    const now = () => 1800000000000;
    function credentialStore(mode, action, value, pending = false) {
        const slot = mode + ":" + pending;
        if (action === "read") return credentials.get(slot) ?? "";
        if (action === "write") credentials.set(slot, value);
        if (action === "delete") credentials.delete(slot);
    }
    const dependencies = {
        credentialStore,
        now,
        openBrowser(url) { opened.push(url); return true; },
        async http(url, options) {
            if (String(url).startsWith("http://127.0.0.1:8080")) {
                return Response.json({ service: "STASS", protocol: 1, instanceId: fixtureID });
            }
            const body = JSON.parse(options.body);
            if (url.pathname.endsWith("/devices")) {
                requests++;
                assert.deepEqual(body, { workstation_uuid: fixtureID });
                return Response.json({
                    success: true,
                    data: {
                        device: { uuid: fixtureID, code: "4f8a226b", expires_at: 1800000600 },
                        secret: exchangeSecret,
                    },
                });
            }
            exchanges.push(body);
            return Response.json({
                success: true,
                data: browserApproved ? { state: "exchanged", api_key: fixtureKey } : { state: "pending" },
            });
        },
    };
    const endpoint = "https://www.skillto.ai/api/skillto-v2/creator-mcp";
    const first = createDeviceLogin(endpoint, "production", dependencies);
    const invitation = await first.begin();
    assert.equal(invitation.status, "authorization_pending");
    assert.equal(invitation.verification_code, "4F8A226B");
    assert.equal(invitation.next, "auth resume");
    assert.equal(invitation.connect_url, "https://www.skillto.ai/studio/connect?device=" + fixtureID);
    assert.equal(invitation.api_keys_url, "https://www.skillto.ai/account/creator/api-keys");
    assert.deepEqual(opened, [invitation.connect_url]);
    assert.equal(exchanges.length, 0);
    assert.ok(!JSON.stringify(invitation).includes(exchangeSecret));

    const nextProcess = createDeviceLogin(endpoint, "production", dependencies);
    assert.equal((await nextProcess.begin({ open: false })).connect_url, invitation.connect_url);
    assert.equal(requests, 1);
    assert.deepEqual(opened, [invitation.connect_url]);
    assert.equal((await nextProcess.resume()).status, "authorization_pending");
    assert.equal((await createDeviceLogin("https://unrelated.example", "production", dependencies).resume()).status, "auth_required");
    assert.equal(exchanges.length, 1);

    browserApproved = true;
    const connected = await nextProcess.resume();
    assert.deepEqual(connected, { status: "connected", connected: true, environment: "production" });
    assert.deepEqual(exchanges, [{ uuid: fixtureID, secret: exchangeSecret }, { uuid: fixtureID, secret: exchangeSecret }]);
    assert.equal(credentials.get("production:false"), fixtureKey);
    assert.equal(credentials.has("production:true"), false);
    assert.equal((await first.resume()).status, "connected");
});

test("an expired Creator Key gets the official links without returning credentials", async (t) => {
    const server = createServer((request, response) => {
        request.resume();
        response.writeHead(401, { "Content-Type": "application/json" }).end("{}");
    });
    server.listen(0, "127.0.0.1");
    await once(server, "listening");
    t.after(() => server.close());
    const origin = "http://127.0.0.1:" + server.address().port;
    const env = { ...process.env, SKILLTO_WSL2_TEST_BASE_URL: origin, SKILLTO_WSL2_TEST_CREATOR_API_KEY: fixtureKey };
    const child = spawn(process.execPath, [cli, "--env", "test", "doctor", "--json"], { env });
    let stdout = "";
    let stderr = "";
    child.stdout.setEncoding("utf8").on("data", value => { stdout += value; });
    child.stderr.setEncoding("utf8").on("data", value => { stderr += value; });
    assert.equal((await once(child, "close"))[0], 1);
    const report = JSON.parse(stdout);
    assert.equal(report.status, "auth_required");
    assert.equal(report.connect_url, origin + "/studio/connect");
    assert.equal(report.api_keys_url, origin + "/account/creator/api-keys");
    assert.match(stderr, /已失效/);
    assert.ok(!(stdout + stderr).includes(fixtureKey));
});

test("Windows vault isolates pending sessions from Creator Keys", { skip: process.platform !== "win32" }, () => {
    const scope = "fixture-" + randomUUID();
    try {
        const pending = Buffer.from("pending fixture").toString("base64url");
        vault(scope, "write", pending, true);
        assert.equal(vault(scope, "read", "", true), pending);
        assert.equal(vault(scope, "read"), "");
        vault(scope, "write", fixtureKey);
        assert.equal(vault(scope, "read"), fixtureKey);
        vault(scope, "delete", "", true);
        assert.equal(vault(scope, "read", "", true), "");
        assert.equal(vault(scope, "read"), fixtureKey);
    } finally {
        vault(scope, "delete", "", true);
        vault(scope, "delete");
    }
});
