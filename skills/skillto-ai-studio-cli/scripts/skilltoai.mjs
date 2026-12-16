#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { readFile } from "node:fs/promises";
import { createInterface, emitKeypressEvents } from "node:readline";
import { setTimeout as delay } from "node:timers/promises";
import { randomUUID } from "node:crypto";
import { parseArgs } from "node:util";

import { authLinks, createDeviceLogin, supportsDeviceLogin, vault } from "./device.mjs";
import { CreatorMCPClient } from "./creator-mcp-client.mjs";
import { collectionResponse, collectionRow, diagnostic, reconcileCollection, publicReceipt, publicCollectionData } from "./collection-result.mjs";
import { alternativesTool, listAlternatives, routeView, publicUUID } from "./collection-alternatives.mjs";
import { consumerAlias, consumerTools, permitted, billingText, businessError, productCards, productView } from "./consumer.mjs";

const credentialNames = {
    production: "SKILLTO_CREATOR_API_KEY",
    test: "SKILLTO_WSL2_TEST_CREATOR_API_KEY",
};
const createsTask = new Set(["generation_image", "generation_video", "generation_audio", "generation_text"]);
const help = `SkillTo.ai 官网 CLI
  version | doctor | auth login [--no-wait] [--no-open] | auth resume | auth status | auth setup | auth logout
  models list | routes list [--args-json JSON]
  marketplace search|get|access|purchases|guide|download [--query TEXT] [--slug SLUG]
  assets topics|list|search|get|items|access|download|prepare [--library red-white|stcomp] [--asset-uuid UUID] [--slug SLUG] [--query TEXT]
  skill install --slug SLUG [--host codex|claude] [--skills-dir DIR]
  assets import|stcomp import --asset-uuid UUID --studio-client FILE --profile FILE [--topic ID] [--reviewed-sha256 HASH] [--create-project]
  Download to a new file with --save FILE
  generate image|video|audio|text --args-file FILE [--quote-only | --batch UUID]
  collect posts|search|comments [--limit N] [--since TIME] [--until TIME] [--max-pages N --max-points N --output FILE | --resume FILE]
  collect search --args-file FILE [--search-mode video_v2|experience | --ranking weekly|monthly]
  抖音周榜用 V2，月榜用经验搜索。按实际发布时间复筛近 7 天或 30 天。
  collect platforms | collect capabilities [--filter TEXT]
  collect alternatives [--filter douyin.posts|douyin] [--json]
  collect posts|search|comments --resume FILE --switch-route UUID
  collect posts --args-file FILE --batch UUID --submit-unstarted
  collect invoke|search|profile|posts|detail|comments|media|batch --args-file FILE
  collect media --args-file FILE --video-file FILE.mp4 [--quote-only | --batch UUID]
  collect result --args-file TASK.json --video-file FILE.mp4
  drawing|workflow|asset|account|capability|billing <operation> --args-file FILE
  task get|cancel TASK_ID
  tools:list | tools:call TOOL | mcp stdio
Options: --env production|test, --toolset, --args-file, --args-json, --json,
         --model UUID, --route UUID, --strategy auto, --batch UUID
`;
let secret = "";

try {
    await main();
} catch (error) {
    console.error(redact(error.message));
    process.exitCode = 1;
}

async function main() {
    const { values, positionals } = parseArgs({
        allowPositionals: true,
        options: {
            env: { type: "string" },
            toolset: { type: "string", default: "all" },
            "args-file": { type: "string" },
            "args-json": { type: "string" },
            batch: { type: "string" },
            "quote-only": {type:"boolean"},
            "submit-unstarted": {type:"boolean"},
            "no-wait": { type: "boolean" },
            "no-open": { type: "boolean" },
            "catalog-only": { type: "boolean" },
            strategy: { type: "string" },
            model: { type: "string" },
            ...Object.fromEntries(["slug","asset-uuid","library","query","host","skills-dir","save","studio-client","profile","topic","reviewed-sha256"].map(k=>[k,{type:"string"}])),
            "create-project": {type:"boolean"},
            route: { type: "string" },
            "switch-route": { type:"string" },
            ...Object.fromEntries(["limit","since","until","max-pages","max-points","resume","output"].map(k=>[k,{type:"string"}])),
            filter: { type: "string" },
            ranking: { type: "string" },
            "search-mode": { type: "string" },
            "video-file": { type: "string" },
            json: { type: "boolean" },
            help: { type: "boolean", short: "h" },
        },
    });
    let [command = "help", tool, ...extra] = positionals;
    const consumer=consumerAlias(command,tool);
    if (typeof consumer==="string") { tool=consumer; command="tools:call"; }
    if (values["submit-unstarted"] && (command!=="collect" || tool!=="posts" || !values.batch ||
        ["quote-only","resume","output","limit","since","until","max-pages","max-points","switch-route"].some(key=>values[key]!==undefined)))
        throw Error("--submit-unstarted 只用于带 --batch 的单页 collect posts 原请求。");
    if (["image","audio","text","video"].includes(command) && tool==="generate") [command,tool]=["generate",command];
    if (command === "canvas") {command="drawing"; tool=({create:"create_canvas",import:"import_canvas",run:"run_node"})[tool]??tool;}
    if(command==="capabilities")command="capability";
    if(command==="task"&&["resume","status"].includes(tool))tool=tool==="resume"?"watch":"get";
    if(command==="mcp"&&tool==="serve")tool="stdio";
    if (command === "video") {
        const project = fileURLToPath(new URL("../../skillto-ai-studio-video-replica/scripts/project.mjs", import.meta.url));
        const environment = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/CREATOR_API_KEY/i.test(name)));
        execFileSync(process.execPath, [project, tool ?? "", ...extra], { env: environment, stdio: "inherit" });
        return;
    }
    if (command === "version") return print({ version: "0.4.0" });
    if (command === "auth" && ["status", "setup"].includes(tool)) {
        command = "credential:" + tool;
        tool = undefined;
    }
    if (command === "mcp" && tool === "stdio") {
        command = "stdio";
        tool = undefined;
    }
    const watching = command === "task" && tool === "watch";
    if (command === "task" && ["get", "cancel", "watch"].includes(tool) && extra.length === 1) {
        values["args-json"] = JSON.stringify({ task_id: extra.pop() });
        tool = "generation_" + (watching ? "get" : tool) + "_task";
        command = "tools:call";
    }
    if (["models", "generate", "collect", "drawing", "workflow", "asset", "account", "capability", "billing"].includes(command) && tool) {
        if (command === "drawing" && extra.length === 1) tool = extra.pop() + "_" + tool;
        tool = alias(command, tool);
        command = "tools:call";
    }
    if (command === "routes" && tool === "list") {
        command = "tools:call";
        tool = "capability_list_routes";
    }
    if (command === "quote") {
        command = "tools:call";
        tool = "billing_quote_batch";
    }
    if (values.help || command === "help") {
        process.stdout.write(help);
        return;
    }
    const toolsets = ["all", "generation", "drawing", "workflow", "asset", "collection","marketplace","ai_assets"];
    if (!toolsets.includes(values.toolset)) throw new Error("Unknown toolset.");
    const scope = name => permitted(name) && ((name==="capability_list_routes" && ["generation","collection"].includes(values.toolset)) || name.startsWith("billing_") || values.toolset === "all" || name.startsWith(values.toolset + "_") ||
        (["drawing", "workflow"].includes(values.toolset) && name.startsWith("asset_")) ||
        (values.toolset==="asset" && name.startsWith("ai_assets_")) ||
        (["asset","ai_assets"].includes(values.toolset) && name==="marketplace_get_access"));
    if (tool && !scope(tool)) throw new Error("Tool outside the selected toolset.");
    const mode = values.env || readEnvironment("SKILLTO_ENV") || "production";
    values.env=mode;
    if (!Object.hasOwn(credentialNames, mode)) throw new Error("Use --env production or --env test.");
    const name = credentialNames[mode];
    const envKey = readEnvironment(name);
    if (command === "auth" && tool === "logout") {
        vault(mode, "delete");
        vault(mode, "delete", "", true);
        return print({ device_removed: true, environment_key_present: !!envKey, revoke: authLinks().api_keys_url });
    }
    secret = envKey || vault(mode, "read");
    if (command === "auth" && ["login", "resume"].includes(tool)) {
        const endpoint = resolveEndpoint(mode);
        if (envKey) {
            printAuthRequired(mode, endpoint, "当前环境变量优先。如需重新绑定，请先移除或修正 " + name + "。", values.json);
            return;
        }
        if (!supportsDeviceLogin()) {
            printAuthRequired(mode, endpoint, "当前系统请使用官网手动创建的 Creator API Key。", values.json);
            return;
        }
        const device = createDeviceLogin(endpoint, mode);
        try {
            const result = tool === "resume"
                ? await device.resume()
                : await device.begin({
                    open: !values["no-open"],
                    wait: !values["no-wait"] && !!process.stdin.isTTY && !!process.stderr.isTTY,
                });
            if (result.status === "auth_required") {
                printAuthRequired(mode, endpoint, "绑定请求已过期或已取消，请重新发起。", values.json);
                return;
            }
            print(result);
        } catch (error) {
            printAuthRequired(mode, endpoint, "设备绑定暂未完成。 " + redact(error.message), values.json);
        }
        return;
    }
    if (command === "credential:status") {
        const configured = validKey(secret);
        const status = { environment: mode, variable: name, configured };
        if (!configured) Object.assign(status, authorizationHelp(mode, authOrigin(mode)));
        print(status);
        process.exitCode = configured ? 0 : 1;
        return;
    }
    if (!["credential:setup", "doctor", "tools:list", "tools:call", "stdio"].includes(command) ||
        extra.length || (tool && command !== "tools:call")) {
        throw new Error("Invalid command. Run --help for usage.");
    }
    const args = command === "tools:call" ? await readArguments(tool, values) : {};
    for (const field of ["slug","asset-uuid","library","query"]) {
        if (values[field]===undefined) continue;
        if (!consumerTools.has(tool)) throw Error("商品参数仅可用于普通用户商品及资产工具。");
        args[field.replace("-","_")]=values[field];
    }
    if (positionals[0]==="stcomp") args.library="stcomp";
    if (values.save && !["marketplace_download_skill","ai_assets_download"].includes(tool))
        throw Error("--save 仅用于商品或资产下载。");
    values.localAction=consumer && ["import","install"].includes(positionals[1]) ? positionals[1] : undefined;
    if (tool === "billing_get_batch_receipt" && args.task_id) tool="billing_get_receipt";
    if (values.filter !== undefined && !["collection_list_capabilities",alternativesTool.name].includes(tool)) {
        throw new Error("--filter 仅用于采集能力目录。");
    }
    const paging=["limit","since","until","max-pages","max-points","resume","output"].some(k=>values[k]!==undefined);
    if (values["switch-route"] !== undefined && (!(values.resume || values.output) || !publicUUID(values["switch-route"])))
        throw Error("切换备选线路需要断点及公开 UUID。");
    if (paging && tool!=="collection_execute") throw Error("分页选项仅适用于单项采集。");
    if (positionals[0] === "collect" && tool === "collection_execute") {
        if (positionals[1] !== "invoke") args.operation = positionals[1];
        else if (!values.resume && (typeof args.operation !== "string" || !args.operation.trim())) {
            throw new Error("collect invoke 需要在参数中指定官网目录中的 operation。");
        }
    }
    let rankWindow;
    if (values.ranking!==undefined || values["search-mode"]!==undefined) {
        if (tool!=="collection_execute") throw Error("搜索选项仅用于抖音关键词搜索。");
        const {configureSearch}=await import("./douyin-search.mjs");
        rankWindow=configureSearch(args,values);
    }
    let download;
    if (values["video-file"] !== undefined) {
        const mediaRequest = tool === "collection_execute" && args.platform === "douyin" &&
            args.operation === "media" && !args.surface && !args.items;
        if (positionals[0] !== "collect" || paging || (!mediaRequest && tool !== "collection_get_result")) {
            throw Error("--video-file 仅用于抖音单条媒体采集或读取已有采集结果。");
        }
        if (!values["quote-only"]) {
            const { prepareVideoDownload } = await import("./collection-video.mjs");
            download = await prepareVideoDownload(values["video-file"]);
        }
    }
    if (command === "credential:setup" && validKey(secret)) {
        print({ environment: mode, variable: name, configured: true });
        return;
    }
    const localDiscovery = tool===alternativesTool.name ||
        (["stdio","tools:list"].includes(command) && scope(alternativesTool.name));
    async function offline() {
        if (command==="stdio") return serveStdio(null,[alternativesTool]);
        if (command==="tools:list") return print({tools:[alternativesTool]});
        const result=await execute(null,[alternativesTool],tool,args,values);
        print(values.json ? result : result.structuredContent);
    }
    if (localDiscovery && !validKey(secret)) return offline();
    const endpoint = resolveEndpoint(mode);
    if (mode==="test") values.testOrigin=new URL(endpoint).origin;
    const missing = !secret;
    if (!missing && !validKey(secret)) {
        printAuthRequired(mode, endpoint, name + " 中的 Creator API Key 格式无效。");
        return;
    }
    if (missing) {
        if (command === "credential:setup" && process.stdin.isTTY && process.stderr.isTTY && process.platform === "win32") {
            secret = await readHiddenKey(name);
            if (!validKey(secret)) {
                printAuthRequired(mode, endpoint, "请输入以 skap_ 开头的 Creator API Key。");
                return;
            }
        } else {
            if (command === "tools:call" && !values["catalog-only"] && supportsDeviceLogin()) {
                try {
                    const result = await createDeviceLogin(endpoint, mode).begin({ open: !values["no-open"] });
                    if (values.json) print(result);
                    process.exitCode = 1;
                    return;
                } catch (error) {
                    printAuthRequired(mode, endpoint, "无法发起设备绑定。 " + redact(error.message), values.json);
                    return;
                }
            }
            printAuthRequired(mode, endpoint, "请先绑定 SkillTo.ai 账号。", command !== "stdio" && values.json);
            return;
        }
    }
    const timeoutMs = Number(readEnvironment("SKILLTO_CREATOR_MCP_TIMEOUT_MS") || 30000);
    if (!Number.isSafeInteger(timeoutMs) || timeoutMs <= 0 || timeoutMs > 2147483647) {
        throw new Error("SKILLTO_CREATOR_MCP_TIMEOUT_MS must be a positive timer value in milliseconds.");
    }
    const client = new CreatorMCPClient({
        endpoint, apiKey: secret, timeoutMs,
        headers: { Authorization: `Bearer ${secret}`, "Content-Type": "application/json" },
    });
    let discoveredTools;
    try {
        await client.initialize();
        discoveredTools = await client.listTools();
    } catch (error) {
        if (localDiscovery) return offline();
        if (error.status !== 401) throw error;
        printAuthRequired(mode, endpoint, "Creator API Key 已失效，请重新绑定或更新凭据。", command !== "stdio" && values.json);
        return;
    }
    if (missing) {
        // Check authorization through read-only discovery before saving a manually entered key.
        if (!discoveredTools.length) throw new Error("The Creator Key did not expose any tools.");
        vault(mode, "write", secret);
    }
    const tools = discoveredTools.filter(entry => scope(entry.name) && entry.name!==alternativesTool.name);
    client.openBrowser=values["no-open"] || mode==="test" ? ()=>false : undefined;
    client.opened=new Set();
    if (scope(alternativesTool.name) && command!=="doctor") tools.push(alternativesTool);
    switch (command) {
        case "credential:setup":
            print({ environment: mode, variable: name, configured: true });
            break;
        case "doctor":
            print({ ok: true, endpoint, environment: mode, toolset: values.toolset, tool_count: tools.length });
            break;
        case "tools:list":
            print({ tools });
            break;
        case "tools:call": {
            // CLI conveniences adapt to discovery. Never advertise synthesized MCP tools.
            if (consumer && tool.startsWith("ai_assets_")) {
                const has=name=>tools.some(t=>t.name===name);
                if (tool==="ai_assets_search" && args.slug) tool="ai_assets_list_product_items";
                if (!has(tool)) {
                    if (values.localAction==="import" && has("ai_assets_download")) tool="ai_assets_download";
                    else if (["ai_assets_get","ai_assets_get_access"].includes(tool) && has("ai_assets_list_product_items")) {
                        if (!publicUUID(args.asset_uuid)) throw Error("请提供卡片 --asset-uuid。");
                        tool="ai_assets_list_product_items";
                    } else if (tool==="ai_assets_search" && has("marketplace_search_products") && has("ai_assets_list_product_items")) {
                        tool="marketplace_search_products";
                        values.productPicker=true;
                    }
                }
            }
            if (paging) {
                const {collectPages}=await import("./collection-pages.mjs");
                const lookup=filter=>alternatives(client,tools,{filter});
                const data=await collectPages(args,{...values,env:mode,rankWindow,lookup},async (input,opts)=>{
                    const result=await execute(client,tools,opts.receipt?"billing_get_batch_receipt":tool,input,opts);
                    if(result.isError && (opts.receipt || opts["quote-only"])) {
                        const error=diagnostic(payload(result).error);
                        throw Object.assign(Error(error.message),{diagnostic:error});
                    }
                    return payload(result);
                });
                print(data);
                if (!data.complete) process.exitCode=2;
                break;
            }
            let result = await execute(client, tools, tool, args, values);
            if (rankWindow && !result.isError && Array.isArray(payload(result).records)) {
                const {rankRecords}=await import("./douyin-search.mjs");
                const data=payload(result);
                const filtered={...data,window:rankWindow,candidate_count:data.records.length,records:rankRecords(data.records,rankWindow)};
                result={...result,structuredContent:filtered,content:[{type:"text",text:JSON.stringify(filtered)}]};
            }
            if (download && !result.isError) {
                const data = payload(result);
                try {
                    const saved = await download(data);
                    // Report the file and receipt without printing temporary CDN URLs.
                    const { records, ...summary } = data;
                    const output = { ...summary, ...saved };
                    result = { structuredContent: output, content: [{ type: "text", text: JSON.stringify(output) }] };
                } catch (error) {
                    const task = data.task_id ? "。采集任务 " + data.task_id : "";
                    const batch = data.batch_uuid ? "，报价批次 " + data.batch_uuid : "";
                    throw Error(error.message.replace(/。$/, "") + task + batch);
                }
            }
            if (watching) {
                const deadline = Date.now() + 86400000;
                while (!result.isError && Date.now() < deadline) {
                    const state = payload(result);
                    if (!["queued", "submitted", "running", "awaiting_cost"].includes(state.status) &&
                        !["awaiting_cost","unsettled","pending"].includes(state.settlement_status)) break;
                    await delay(5000);
                    result = await execute(client, tools, tool, args, values);
                }
            }
            if (values.json) print(result);
            else console.log(redact(result.content?.[0]?.text || JSON.stringify(result.structuredContent ?? result)));
            if (result.isError) process.exitCode = payload(result).complete === false ? 2 : 1;
            break;
        }
        case "stdio":
            await serveStdio(client, tools);
            break;
    }
}

function readEnvironment(name) {
    return process.env[name]?.trim() || (process.platform === "win32" ? windowsEnvironment(name).trim() : "");
}

function windowsEnvironment(name, value) {
    const write = value !== undefined;
    const command = write
        ? "$ErrorActionPreference='Stop'; [Environment]::SetEnvironmentVariable($env:STUDIO_GENERATION_ENV_NAME,[Console]::In.ReadToEnd(), 'User')"
        : "$value=[Environment]::GetEnvironmentVariable($env:STUDIO_GENERATION_ENV_NAME,'User'); " +
          "if (-not $value) {$value=[Environment]::GetEnvironmentVariable($env:STUDIO_GENERATION_ENV_NAME,'Machine')}; " +
          "[Console]::Write($value)";
    try {
        return execFileSync("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", command], {
            env: { ...process.env, STUDIO_GENERATION_ENV_NAME: name },
            input: value, encoding: "utf8", windowsHide: true, stdio: ["pipe", "pipe", "pipe"],
        });
    } catch {
        throw new Error(`Could not ${write ? "save" : "read"} Windows environment variable ${name}.`);
    }
}

function validKey(value) {
    return /^skap_[^\s]+$/.test(value);
}

async function readHiddenKey(name) {
    emitKeypressEvents(process.stdin);
    const wasRaw = process.stdin.isRaw;
    process.stderr.write(`Enter ${name} (hidden, saved to the Windows user environment after verification): `);
    try {
        return await new Promise((resolve, reject) => {
            let value = "";
            function onKey(text, key) {
                if (key?.ctrl && key.name === "c") finish(() => reject(new Error("Key setup cancelled.")));
                else if (key?.name === "return" || key?.name === "enter") finish(() => resolve(value.trim()));
                else if (key?.name === "backspace") value = value.slice(0, -1);
                else if (text && !key?.ctrl && !key?.meta) value += text;
            }
            function finish(callback) {
                process.stdin.off("keypress", onKey);
                callback();
            }
            process.stdin.setRawMode(true);
            process.stdin.on("keypress", onKey);
            process.stdin.resume();
        });
    } finally {
        process.stdin.setRawMode(wasRaw);
        process.stdin.pause();
        process.stderr.write("\n");
    }
}

function authOrigin(mode) {
    if (mode === "test") {
        try {
            return new URL(resolveEndpoint(mode)).origin;
        } catch {
            return undefined;
        }
    }
    return "https://www.skillto.ai";
}

function authorizationHelp(mode, endpoint) {
    return {
        status: "auth_required",
        ...((endpoint || mode === "production") ? authLinks(endpoint) : {}),
        next: supportsDeviceLogin() ? "auth login --no-wait" : "create_creator_api_key",
    };
}

function printAuthRequired(mode, endpoint, message, json = false) {
    const help = authorizationHelp(mode, endpoint);
    console.error(message);
    if (help.connect_url) console.error("官网登录或注册 " + help.connect_url);
    if (supportsDeviceLogin()) console.error("发起设备绑定 auth login --no-wait，确认后运行 auth resume。");
    if (help.api_keys_url) console.error("手动创建 Creator API Key " + help.api_keys_url);
    console.error("请在本机配置凭据，勿把 Key 发到聊天中。");
    if (json) print({ ...help, environment: mode });
    process.exitCode = 1;
}

function resolveEndpoint(mode) {
    const test = mode === "test";
    const base = test ? readEnvironment("SKILLTO_WSL2_TEST_BASE_URL") : "https://www.skillto.ai";
    if (!base) throw new Error("Set SKILLTO_WSL2_TEST_BASE_URL for --env test.");
    let url;
    try {
        url = new URL(base);
    } catch {
        throw new Error("Invalid Creator MCP base URL.");
    }
    if (!["https:", "http:"].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
        throw new Error("The Creator MCP base URL must be HTTP(S) without credentials, query, or fragment.");
    }
    url.pathname = url.pathname.replace(/\/+$/, "") + "/api/skillto-v2/creator-mcp";
    return url.href;
}

async function readArguments(tool, options) {
    if (options["args-file"] && options["args-json"]) throw new Error("Choose either --args-file or --args-json.");
    const raw = options["args-file"] ? await readFile(options["args-file"], "utf8") : options["args-json"] ?? "{}";
    let args;
    try {
        args = JSON.parse(raw.replace(/^\uFEFF/, ""));
    } catch {
        throw new Error("Tool arguments must be valid JSON.");
    }
    if (process.argv.includes("generate") && createsTask.has(tool)) args.idempotency_key ??= randomUUID();
    validateToolCall(tool, args);
    return args;
}

function validateToolCall(tool, args) {
    if (!/^[a-z][a-z0-9_]+$/.test(tool)) throw new Error("Choose a tool from tools:list.");
    if (!args || typeof args !== "object" || Array.isArray(args)) throw new Error("Tool arguments must be a JSON object.");
    if (createsTask.has(tool) && (typeof args.idempotency_key !== "string" || !args.idempotency_key.trim())) {
        throw new Error("Pass a stable idempotency_key for this creation request and its retries.");
    }
}

function alias(group, operation) {
    if (group === "models" && operation === "list") return "generation_list_models";
    if (group === "generate") return "generation_" + operation;
    if (group === "collect") return {
        alternatives:alternativesTool.name,
        platforms: "collection_list_platforms", capabilities: "collection_list_capabilities",
        batch: "collection_batch_execute",quote:"collection_quote",status:"collection_get_task",result:"collection_get_result",cancel:"collection_cancel_task"
    }[operation] ?? "collection_execute";
    const shortcut = {
        "billing.batch-quote":"billing_quote_batch", "billing.quote":"billing_quote_batch", "billing.receipt":"billing_get_batch_receipt",
        "account.info": "account_get_summary", "account.balance": "account_get_summary",
        "account.usage": "account_get_usage", "asset.upload": "asset_upload_resource",
        "workflow.run": "workflow_start_run", "workflow.status": "workflow_get_run",
        "workflow.quote": "workflow_prepare_run", "workflow.validate": "workflow_validate_draft",
    }[group + "." + operation];
    return shortcut ?? group + "_" + operation.replaceAll("-", "_");
}

function payload(result) {
    try { return result.structuredContent ?? JSON.parse(result.content[0].text); }
    catch { return {}; }
}

function collectionFailure(response) {
    return diagnostic(payload(response).error ?? response?.content?.[0]?.text, "collection_interrupted");
}

async function readCollection(client, name, args) {
    try {
        const response = await client.callTool(name,args);
        if (!response.isError) return payload(response);
    } catch { /* Only the original receipt or task is authoritative. */ }
    return null;
}

function showSettlement(data) {
    for (const item of data.items ?? []) {
        const label=item.model??item.idempotency_key??"单项";
        if (Number.isSafeInteger(item.charged)) console.error(label + " 实际扣除 " + item.charged + " 积分");
        if (item.point) console.error(label,billingText(item,true));
        else if (item.settlement_status) console.error(label,"结算状态",item.settlement_status);
    }
    console.error(billingText(data,true));
}

function alternatives(client,tools,args) {
    return listAlternatives(args,(name,input)=>{
        const tool=tools.find(t=>t.name===name);
        if (!client || !tool || tool.annotations?.billingHint==="paid" || tool._meta?.["skillto.ai/quoteRequired"]) return null;
        return readCollection(client,name,input);
    });
}

async function execute(client, tools, name, args, options, stdio = false) {
    if (!permitted(name)) throw Error("普通用户入口不提供该工具。");
    const opened=stdio ? new Set() : (client?.opened??new Set());
    let notice;
    const guarded={authorization:client?.config?.headers?.Authorization,callTool:async (tool,input)=>{
        if (!permitted(tool)) throw Error("不支持此操作。");
        let response, rpcError;
        try { response=await client.callTool(tool,input); }
        catch(error) {
            if (!error.business) throw error;
            rpcError=error;
            response=collectionResponse(error.business,true);
        }
        const data=payload(response);
        const errorData=response.isError && !data?.code && !data?.error ? {code:response.content?.[0]?.text} : data;
        const browsing=consumerTools.has(name) && !["ai_assets_prepare_import","ai_assets_download",
            "marketplace_download_skill","marketplace_get_skill_guide"].includes(name);
        const info=businessError(errorData,input,browsing?()=>false:client.openBrowser,opened);
        if (!info) {
            if (consumerTools.has(tool) && (response.isError || data?.error))
                return collectionResponse({error:{code:"DELIVERY_FAILED",message:"官网未授权或未完成本次查询或交付。"}},true);
            if (rpcError) throw rpcError;
            return response;
        }
        notice=info;
        console.error(info.error.message,info.error.action?.url??"");
        return collectionResponse(info,true);
    }};
    const response=await executeAllowed(guarded,tools,name,args,options,stdio);
    if (!notice && response.isError) {
        notice=businessError(payload(response),args,client?.openBrowser,opened);
        if (notice) console.error(notice.error.message,notice.error.action?.url??"");
    }
    if (notice) return collectionResponse({...payload(response),...notice},true);
    return response;
}

async function executeAllowed(client, tools, name, args, options, stdio) {
    const tool = tools.find(entry => entry.name === name);
    if (!tool) throw new Error("当前官网连接未开放 " + name);
    if (consumerTools.has(name)) {
        if (["recording","preview"].some(key=>Object.hasOwn(args,key)))
            throw Error("普通 Studio 不提供录屏或创作者预览，请使用有权限的网页登录。");
        if (args.asset_uuid!==undefined && !publicUUID(args.asset_uuid)) throw Error("请提供有效的资产 UUID。");
        if (args.slug!==undefined && !/^[a-zA-Z0-9_-]{1,120}$/.test(args.slug)) throw Error("无效的商品标识。");
        if (tool.annotations?.billingHint==="paid" || tool._meta?.["skillto.ai/quoteRequired"]) throw Error("普通商品交付不能提交扣分请求。");
        if (["ai_assets_prepare_import","ai_assets_download","marketplace_download_skill","marketplace_get_skill_guide"].includes(name)) {
            const {deliver}=await import("./delivery.mjs");
            return deliver(client,tools,name,args,options);
        }
        if (name==="ai_assets_list_product_items" && !args.slug) throw Error("请提供 --slug 指定商品。");
        const params=name==="ai_assets_list_product_items" ? {slug:args.slug} :
            options.productPicker ? {query:args.query??""} : args;
        const response=await client.callTool(name,params);
        const data=payload(response);
        if (response.isError) return response;
        if (name==="ai_assets_list_product_items") {
            const cards=productCards(data,args.slug,args);
            if (args.asset_uuid && cards.items.length!==1) throw Error("此商品没有匹配的唯一资产卡片。");
            return collectionResponse(args.asset_uuid ? cards.items[0] : cards);
        }
        const view=productView(name,data);
        if (options.productPicker) Object.assign(view,{kind:"products",next:"assets list --slug SLUG"});
        return collectionResponse(view);
    }
    if (name==="billing_quote_batch" && args.items?.some(row=>!createsTask.has(row.tool) &&
        !["collection_execute","drawing_run_node"].includes(row.tool))) throw Error("批次包含非普通用户工具。");
    if (name===alternativesTool.name) {
        const input=options.filter===undefined ? args : {...args,filter:options.filter};
        return collectionResponse(await alternatives(client,tools,input));
    }
    if (name==="capability_list_routes" && args.collection_operation) {
        if (tool.annotations?.billingHint==="paid") throw Error("线路目录未开放只读查询。");
        const data=await readCollection(client,name,args);
        return collectionResponse(routeView(data), !Array.isArray(data?.items));
    }
    const generation = createsTask.has(name);
    const drawing = name === "drawing_run_node";
    const collection = ["collection_execute", "collection_batch_execute"].includes(name);
    if (!generation && !drawing && !collection) {
        if (!/^(generation|drawing|workflow|asset|collection|capability|billing|account)_/.test(name))
            throw new Error("该工具尚未接入 Studio 公共费用合同。");
        if (tool.annotations?.billingHint === "paid" || /^(drawing|workflow|collection|billing)_.*(?:execute|run|submit)/.test(name) &&
            !/(?:get|list|cancel|quote|receipt|status|prepare)/.test(name))
            throw new Error("费用合同尚不可用。");
        const isPublicRead=name.startsWith("collection_") || name.startsWith("billing_get_");
        let response = await client.callTool(name, args).catch(error=>{
            if (!isPublicRead) throw error;
            return collectionResponse({error:diagnostic(error,"collection_interrupted")},true);
        });
        if (["collection_get_task","collection_get_result"].includes(name)) {
            const data = response.isError ? {error:collectionFailure(response)} : payload(response);
            const row = collectionRow(data,{task_id:args.task_id});
            if (!response.isError && !row.billing && tools.some(t=>t.name==="billing_get_receipt")) {
                const receipt=await readCollection(client,"billing_get_receipt",{task_id:args.task_id});
                if (receipt?.task_id===args.task_id) {
                    row.billing=publicReceipt(receipt);
                    row.batch_uuid=receipt.batch_uuid;
                }
            }
            if (row.billing) showSettlement(row.billing);
            return collectionResponse(row, row.complete===false);
        }
        if (isPublicRead && response.isError) return collectionResponse({error:collectionFailure(response)},true);
        if (response.isError) return response;
        const raw=payload(response);
        if (name==="collection_quote" || (name.startsWith("billing_") &&
            (raw.items?.some(item=>item.tool==="collection_execute") || raw.tool==="collection_execute" ||
            raw.task_type==="collection" || args.items?.some(item=>item.tool==="collection_execute")))) {
            response=collectionResponse(publicReceipt(raw));
        } else if (name.startsWith("collection_")) response=collectionResponse(publicCollectionData(raw));
        const data = payload(response);
        if (name === "generation_get_task" && tools.some(t => t.name === "billing_get_receipt")) {
            const result = await client.callTool("billing_get_receipt",{task_id:args.task_id});
            if (!result.isError) {
                const receipt=payload(result);
                const view={...data,...receipt};
                if (receipt.task_id && receipt.task_id!==args.task_id) throw Error("回执与原任务不匹配。");
                showSettlement(receipt);
                return {structuredContent:view,content:[{type:"text",text:JSON.stringify(view)}]};
            }
        }
        if (["collection_list_platforms", "collection_list_capabilities"].includes(name) &&
            Array.isArray(data.items) && data.items.length === 0) {
            console.error("官网当前未向此凭据开放采集操作。请记录能力缺口，保留其他已完成的结果。");
        }
        if (name === "collection_list_capabilities" && options.filter?.trim() && Array.isArray(data.items)) {
            const filter = options.filter.trim().toLowerCase();
            const items = data.items.filter(({ platform, surface, operation }) =>
                [platform, surface, operation].filter(Boolean).join(".").toLowerCase().includes(filter));
            const filtered = { ...data, items };
            return { ...response, structuredContent: filtered, content: [{ type: "text", text: JSON.stringify(filtered) }] };
        }
        if (["billing_quote_batch", "collection_quote", "drawing_quote_node"].includes(name)) reportQuote(data);
        else if (name === "generation_quote") {
            if (!Number.isSafeInteger(data.point?.estimated)) throw Error("官网未返回积分预估。");
            console.error(billingText(data));
        } else if (data.point || data.settlement_status) showSettlement(data);
        return response;
    }
    if (tool._meta?.["skillto.ai/quoteRequired"] !== true ||
        !tools.some(t => t.name === "billing_get_batch_receipt"))
        throw Error("官网尚未启用云端报价校验，未提交收费任务。");
    const { idempotency_key = randomUUID(), batch_uuid, request: wrapped, ...rest } = args;
    const request = wrapped ?? rest;
    if (options.model && generation) request.frontend_model_id = options.model;
    if (options.strategy && (options.strategy !== "auto" || options.route)) throw Error("请选择自动路由或指定单条线路。");
    if (options.route !== undefined) {
        if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(options.route)) throw Error("请使用 routes list 返回的线路 UUID。");
        if (generation) request.metadata = {...request.metadata, studio_route_uuid:options.route};
        else if (name === "collection_execute") {
            if (rest.route_uuid && rest.route_uuid!==options.route) throw Error("用户指定的线路不一致。");
            rest.route_uuid = options.route;
        }
        else throw Error("批量采集需逐项指定 route_uuid，画布节点沿用官网路由。");
    }
    const input = generation ? {request, idempotency_key} : {...rest, idempotency_key};
    const entries = name === "collection_batch_execute" ? rest.items : [input];
    if (!entries?.length || entries.some(x => !x.idempotency_key)) throw Error("每个任务都需要稳定的 idempotency_key。");
    if (collection && entries.some(x=>x.route_uuid!=null && !publicUUID(x.route_uuid)))
        throw Error("请使用公开线路 UUID。");
    let batch = options.batch ?? batch_uuid;
    if (options["submit-unstarted"] && (name!=="collection_execute" || !args.idempotency_key ||
        !options.batch || (batch_uuid && batch_uuid!==options.batch)))
        throw Error("续提需要原批次及原逐项幂等键。");
    let quote;
    if (!batch) {
        const quoted = generation
            ? await client.callTool("billing_quote_batch", {items:[{tool:name,...input}]})
            : await client.callTool(drawing ? "drawing_quote_node" : "collection_quote", input).catch(error=>{
                if (drawing) throw error;
                return collectionResponse({error:diagnostic(error,"collection_interrupted")},true);
            });
        if (quoted.isError) return collection ? collectionResponse({error:collectionFailure(quoted)},true) : quoted;
        quote = collection ? publicReceipt(payload(quoted)) : payload(quoted);
        batch = quote.batch_uuid;
        reportQuote(quote);
        // Chat hosts display this result before the execution call, with no browser or confirmation step.
        if (options["quote-only"] || stdio) {
            const data = {...quote, idempotency_key, next:"display_estimate_then_submit"};
            return {structuredContent:data,content:[{type:"text",text:JSON.stringify(data)}]};
        }
    } else {
        const before = await client.callTool("billing_get_batch_receipt", {batch_uuid:batch}).catch(error=>{
            if (!collection) throw error;
            return {isError:true};
        });
        if (collection && before.isError) return collectionResponse({batch_uuid:batch,complete:false,billing:null,error:collectionFailure(before)},true);
        if (before.isError) return before;
        quote = collection ? publicReceipt(payload(before)) : payload(before);
        console.error(billingText(quote));
    }
    if (!batch || quote.batch_uuid !== batch) throw Error("官网报价不匹配。");
    for (const item of entries) {
        const line = quote.items?.find(row => row.idempotency_key === item.idempotency_key &&
            (drawing || row.tool === (collection ? "collection_execute" : name)));
        if (!Number.isSafeInteger(line?.estimated)) throw Error("未找到匹配的官网报价。");
        const route = generation ? request.metadata?.studio_route_uuid : item.route_uuid;
        if (route !== line.route_uuid) throw Error("报价线路不匹配，请重新报价。");
        if (!collection && line.task_id && entries.length === 1) {
            showSettlement(quote);
            const task=await client.callTool("generation_get_task", {task_id:line.task_id});
            return collectionResponse({...payload(task),batch_uuid:batch,billing:quote},task.isError);
        }
        if (options.batch || batch_uuid) console.error(line.model + " 预计消耗 " + line.estimated + " 积分");
    }
    if (collection) {
        const recover = (billing, result, failure) => reconcileCollection({
            entries,batch,billing,result,failure,multiple:name==="collection_batch_execute",
            readTask:task_id=>readCollection(client,"collection_get_result",{task_id}),
        });
        const selected = quote.items.find(line=>line.idempotency_key===input.idempotency_key);
        const explicitlyUnstarted = options["submit-unstarted"] && selected?.settlement_status==="not_submitted" && !selected.task_id;
        if ((options["submit-unstarted"] ? !explicitlyUnstarted : quote.items.some(line=>line.task_id ||
            (line.settlement_status && line.settlement_status!=="not_submitted"))) ||
            options.recoverOnly || quote.state!=="quoted") {
            showSettlement(quote);
            return recover(quote);
        }
        console.error("报价批次 " + batch);
        const response=await client.callTool(name,{...input,batch_uuid:batch}).catch(()=>({isError:true}));
        const result=response.isError ? null : payload(response);
        const receipt=await readCollection(client,"billing_get_batch_receipt",{batch_uuid:batch});
        const billing=publicReceipt(receipt?.batch_uuid===batch ? receipt : result?.billing);
        if (billing) showSettlement(billing);
        else console.error("实际消耗待核对，请查询原报价批次 " + batch);
        return recover(billing,result,response.isError ? collectionFailure(response) : undefined);
    }
    if (quote.state !== "quoted") throw Error("云端报价已失效，请重新报价并展示。");
    console.error("报价批次 " + batch);
    let result;
    try {result=await client.callTool(name,{...input,batch_uuid:batch});}
    catch {result=collectionResponse({status:"unknown",complete:false},true);}
    const receipt=await readCollection(client,"billing_get_batch_receipt",{batch_uuid:batch});
    const billing=receipt?.batch_uuid===batch ? receipt : null;
    if (billing) showSettlement(billing);
    else console.error("待结算，请查询原报价批次 " + batch);
    return collectionResponse({...payload(result),batch_uuid:batch,idempotency_key,billing},result.isError);
}

function reportQuote(data) {
    if (!Number.isSafeInteger(data.point?.estimated) || !data.items?.length) throw Error("缺少云端报价。");
    for (const line of data.items) {
        if (!Number.isSafeInteger(line.estimated)) throw Error("缺少逐项报价。");
        console.error(line.tool + " · " + line.model + (line.route_uuid ? " · " + line.route_uuid : "") + " 预计消耗 " + line.estimated + " 积分");
    }
    console.error("官网预计合计 " + data.point.estimated + " 积分");
    console.error(billingText(data));
}

async function serveStdio(client, tools) {
    const lines = createInterface({ input: process.stdin, crlfDelay: Infinity });
    for await (const line of lines) {
        if (!line.trim()) continue;
        let request;
        try {
            request = JSON.parse(line);
        } catch {
            print({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } }, false);
            continue;
        }
        if (!request || request.jsonrpc !== "2.0" || typeof request.method !== "string") {
            print({ jsonrpc: "2.0", id: null, error: { code: -32600, message: "Invalid request" } }, false);
            continue;
        }
        if (!Object.hasOwn(request, "id")) continue;
        const reply = { jsonrpc: "2.0", id: request.id };
        const params = request.params ?? {};
        switch (request.method) {
            case "initialize":
                reply.result = {
                    protocolVersion: ["2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"].includes(params.protocolVersion)
                        ? params.protocolVersion : "2025-06-18",
                    capabilities: { tools: {} },
                    serverInfo: { name: "skillto-ai-studio-cli", version: "0.3.0" },
                };
                break;
            case "ping":
                reply.result = {};
                break;
            case "tools/list":
                reply.result = { tools };
                break;
            case "tools/call":
                try {
                    const args = params.arguments ?? {};
                    validateToolCall(params.name, args);
                    reply.result = await execute(client, tools, params.name, args, {}, true);
                } catch (error) {
                    reply.result = { isError: true, content: [{ type: "text", text: error.message }] };
                }
                break;
            default:
                reply.error = { code: -32601, message: "Method not found" };
        }
        print(reply, false);
    }
}

function redact(text) {
    return secret ? String(text).replaceAll(secret, "[redacted]") : String(text);
}

function print(value, pretty = true) {
    const json = JSON.stringify(value, null, pretty ? 2 : 0);
    const escapedSecret = JSON.stringify(secret).slice(1, -1);
    console.log(secret ? redact(json.replaceAll(escapedSecret, "[redacted]")) : json);
}
