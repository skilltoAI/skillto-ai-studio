import { setTimeout as delay } from "node:timers/promises";
// Adapted from skillto-ai-skill packages/creator-mcp/src/client.ts (dda4d02 working tree).
const CREATOR_MCP_CONTRACT_VERSION = "creator-mcp-v0.3.0";
const CREATOR_MCP_PACKAGE_VERSION = "0.3.0";
const CREATOR_MCP_PROTOCOL_VERSION = "2025-06-18";
const CREATOR_MCP_MODERN_PROTOCOL_VERSION = "2026-07-28";
export const isGenerationTool = (name) => typeof name === "string" && name.startsWith("generation_");

export class CreatorMCPError extends Error {
    code;
    status;
    constructor(message, options = {}) {
        super(message);
        this.name = "CreatorMCPError";
        this.code = options.code;
        this.status = options.status;
    }
}
export class CreatorMCPClient {
    config;
    expectedContractVersion;
    #nextId = 1;
    #modern = true;
    constructor(options, expectedContractVersion = CREATOR_MCP_CONTRACT_VERSION) {
        this.config = options;
        this.expectedContractVersion = expectedContractVersion;
    }
    async initialize() {
        let result;
        try {
            const discovered = await this.request("server/discover", {});
            if (!discovered.supportedVersions?.includes(CREATOR_MCP_MODERN_PROTOCOL_VERSION)) {
                throw new CreatorMCPError("Creator MCP server does not support the requested protocol version", { code: -32601 });
            }
            result = { ...discovered, protocolVersion: CREATOR_MCP_MODERN_PROTOCOL_VERSION };
        }
        catch (error) {
            if (!(error instanceof CreatorMCPError) || (error.code !== -32601 && error.status !== 404))
                throw error;
            this.#modern = false;
            result = await this.request("initialize", {
                protocolVersion: CREATOR_MCP_PROTOCOL_VERSION,
                clientInfo: { name: "@skilltoai/creator-mcp", version: CREATOR_MCP_PACKAGE_VERSION },
                capabilities: {}
            });
        }
        if (result.ready !== true) {
            const message = result.error?.message || "Creator MCP server did not report ready=true";
            throw new CreatorMCPError(sanitizeMessage(message, this.config.apiKey));
        }
        const serverContract = result.contract?.version;
        if (serverContract && serverContract !== this.expectedContractVersion) {
            throw new CreatorMCPError(`Creator MCP contract mismatch: server=${serverContract}, package=${this.expectedContractVersion}`);
        }
        return result;
    }
    async listTools() {
        const result = await this.request("tools/list");
        return result.tools;
    }
    async callTool(name, args = {}) {
        return this.request("tools/call", {
            name,
            arguments: args
        });
    }
    async request(method, params) {
        const id = this.#nextId++;
        const controller = new AbortController();
        const timeout = delay(this.config.timeoutMs, undefined, { signal: controller.signal }).then(() => controller.abort()).catch(() => undefined);
        const modern = this.#modern;
        const args = typeof params === "object" && params !== null && !Array.isArray(params) ? params : {};
        const wireParams = modern ? {
            ...args,
            _meta: {
                "io.modelcontextprotocol/protocolVersion": CREATOR_MCP_MODERN_PROTOCOL_VERSION,
                "io.modelcontextprotocol/clientCapabilities": {},
                "io.modelcontextprotocol/clientInfo": { name: "@skilltoai/creator-mcp", version: CREATOR_MCP_PACKAGE_VERSION }
            }
        } : params;
        const headers = { ...this.config.headers };
        if (modern) {
            headers.Accept = "application/json, text/event-stream";
            headers["MCP-Protocol-Version"] = CREATOR_MCP_MODERN_PROTOCOL_VERSION;
            headers["Mcp-Method"] = method;
            if (method === "tools/call" && typeof args.name === "string")
                headers["Mcp-Name"] = args.name;
        }
        try {
            const response = await fetch(this.config.endpoint, {
                method: "POST", headers,
                redirect: "error", body: JSON.stringify({ jsonrpc: "2.0", id, method, params: wireParams }), signal: controller.signal
            });
            const body = await response.text();
            let payload;
            try {
                if (response.headers.get("content-type")?.includes("text/event-stream")) {
                    const frames = body.split(/\r?\n\r?\n/).map((frame) => frame.split(/\r?\n/).filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart()).join("\n"));
                    const messages = frames.filter((frame) => frame && frame !== "[DONE]").map((frame) => JSON.parse(frame));
                    const matching = messages.reverse().find((message) => message.id === id && ("result" in message || "error" in message));
                    if (!matching)
                        throw new Error("SSE response did not complete this request");
                    payload = matching;
                }
                else {
                    payload = JSON.parse(body);
                }
            }
            catch {
                if (!response.ok)
                    throw new CreatorMCPError(sanitizeMessage(`Creator MCP HTTP ${response.status}: ${body || response.statusText}`, this.config.apiKey), { status: response.status });
                throw new CreatorMCPError("Creator MCP returned invalid JSON or SSE");
            }
            if (payload.error) {
                const error = new CreatorMCPError(sanitizeMessage(payload.error.message, this.config.apiKey), { code: payload.error.code, status: response.status });
                error.business = payload.error.data && typeof payload.error.data==="object"
                    ? {...payload.error, ...payload.error.data} : payload.error;
                throw error;
            }
            if (!response.ok)
                throw new CreatorMCPError(`Creator MCP HTTP ${response.status}`, { status: response.status });
            if (payload.id !== id)
                throw new CreatorMCPError("Creator MCP response ID does not match the request");
            if (!("result" in payload))
                throw new CreatorMCPError("Creator MCP response is missing result");
            return payload.result;
        }
        catch (error) {
            if (error instanceof CreatorMCPError)
                throw error;
            if (error instanceof Error && error.name === "AbortError")
                throw new CreatorMCPError(`Creator MCP request timed out after ${this.config.timeoutMs}ms`);
            throw new CreatorMCPError(sanitizeMessage(error instanceof Error ? error.message : String(error), this.config.apiKey));
        }
        finally {
            controller.abort();
            void timeout;
        }
    }
}
function sanitizeMessage(message, apiKey) {
    return String(message || "").replaceAll(apiKey, "[redacted]");
}
//# sourceMappingURL=client.js.map
