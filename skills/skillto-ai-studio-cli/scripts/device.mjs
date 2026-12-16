import { execFileSync, spawn } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";

export const supportsDeviceLogin = () => ["win32", "darwin"].includes(process.platform);
const creatorKeyPattern = /^skap_[a-zA-Z0-9_-]+$/;
const pendingPattern = /^[A-Za-z0-9_-]+$/;

export function vault(mode, operation, key = "", pending = false) {
  const resource = "SkillTo.ai-Studio-" + mode + (pending ? "-pending" : "");
  if (operation === "write" && !(pending ? pendingPattern : creatorKeyPattern).test(key)) {
    throw Error("Invalid device credential.");
  }
  try {
    const opts = { windowsHide: true, encoding: "utf8", stdio: ["pipe","pipe","pipe"] };
    if (process.platform === "win32") {
      const script = `
        $ErrorActionPreference="Stop"
        $vault = [Windows.Security.Credentials.PasswordVault,Windows.Security.Credentials,ContentType=WindowsRuntime]::new()
        $resource = $env:SKILLTO_VAULT
        $old = $null
        try {
          $old = $vault.Retrieve($resource,"Studio")
        } catch {
          $exception = $_.Exception
          while ($exception -and $exception.HResult -ne -2147023728) { $exception = $exception.InnerException }
          if (!$exception) { throw }
        }
        if ($env:SKILLTO_OP -eq "read") {
          if ($old) { $old.RetrievePassword(); [Console]::Write($old.Password) }
        } elseif ($env:SKILLTO_OP -eq "write") {
          $credential = [Windows.Security.Credentials.PasswordCredential,Windows.Security.Credentials,ContentType=WindowsRuntime]::new($resource,"Studio",[Console]::In.ReadToEnd())
          $vault.Add($credential)
        } elseif ($old) { $vault.Remove($old) }
        exit 0`;
      return execFileSync("powershell.exe", ["-NoProfile","-NonInteractive","-Command",script],
        {...opts, input:key,env:{...process.env,SKILLTO_VAULT:resource,SKILLTO_OP:operation}}).trim();
    }
    if (process.platform === "darwin") {
      if (operation === "write") return execFileSync("/usr/bin/security",["-i"],{...opts,input:"add-generic-password -U -a Studio -s "+resource+" -w "+key+"\n"});
      return execFileSync("/usr/bin/security",[operation==="read"?"find-generic-password":"delete-generic-password","-a","Studio","-s",resource,...(operation==="read"?["-w"]:[])],opts).trim();
    }
  } catch (e) {
    if (operation !== "read" && e.status !== 44) throw Error("无法访问系统凭据库。");
  }
  if (operation === "write") throw Error("设备登录需要系统凭据库，请改用 Creator Key 环境变量。");
  return "";
}
const deviceID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const deviceCode = /^[0-9a-f]{8}$/i;
const exchangeSecret = /^[0-9a-f]{64}$/i;

export function authLinks(endpoint = "https://www.skillto.ai") {
  return {
    connect_url: new URL("/studio/connect", endpoint).href,
    api_keys_url: new URL("/account/creator/api-keys", endpoint).href,
  };
}

export function requestBrowser(url) {
  if (!supportsDeviceLogin()) return false;
  const args = process.platform === "win32" ? ["url.dll,FileProtocolHandler", url] : [url];
  try {
    const child = spawn(process.platform === "win32" ? "rundll32.exe" : "/usr/bin/open", args, {
      windowsHide: true, stdio: "ignore", detached: true,
    });
    child.on("error", () => console.error("无法启动浏览器，请使用提示中的官网链接。"));
    child.unref();
    return true;
  } catch {
    return false;
  }
}

function validSession(session, now, origin) {
  return session && session.origin === origin && deviceID.test(session.uuid ?? "") &&
    deviceCode.test(session.code ?? "") && exchangeSecret.test(session.secret ?? "") &&
    Number.isSafeInteger(session.expires_at) && session.expires_at > now() / 1000 &&
    session.expires_at <= now() / 1000 + 900;
}

function pendingView(session, endpoint, mode) {
  const links = authLinks(endpoint);
  const url = new URL(links.connect_url);
  url.searchParams.set("device", session.uuid);
  return {
    status: "authorization_pending",
    environment: mode,
    ...links,
    connect_url: url.href,
    verification_code: session.code.toUpperCase(),
    expires_at: session.expires_at,
    next: "auth resume",
  };
}

export function createDeviceLogin(endpoint, mode, {
  credentialStore = vault, http = fetch, openBrowser = requestBrowser,
  now = Date.now, sleep = delay,
} = {}) {
  const origin = new URL(endpoint).origin;

  async function post(action, body) {
    const response = await http(new URL("/api/skillto-v2/studio/" + action, endpoint), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      redirect: "error",
      signal: AbortSignal.timeout(15000),
    });
    if (!response.ok) throw Error("设备授权服务返回 HTTP " + response.status);
    const result = await response.json();
    if (!result.success || !result.data) throw Error("设备会话已失效，请重新登录。");
    return result.data;
  }

  function pending() {
    const stored = credentialStore(mode, "read", "", true);
    if (!stored) return null;
    try {
      const session = JSON.parse(Buffer.from(stored, "base64url").toString("utf8"));
      return validSession(session, now, origin) ? session : null;
    } catch {
      return null;
    }
  }

  async function begin({ open = true, wait = false } = {}) {
    let session = pending();
    if (!session) {
      // Use the public workstation identity only. Standalone installations
      // can authorize when the local workbench is absent.
      let workstation_uuid;
      try {
        const response = await http("http://127.0.0.1:8080/STASS/health", {
          redirect: "error", signal: AbortSignal.timeout(1500),
        });
        const health = await response.json();
        if (health.service === "STASS" && health.protocol === 1 &&
            deviceID.test(health.instanceId ?? "")) workstation_uuid = health.instanceId;
      } catch {
        // The workbench is optional.
      }
      const { device, secret } = await post("devices", { workstation_uuid });
      session = { uuid: device?.uuid, code: device?.code, expires_at: device?.expires_at, secret, origin };
      if (!validSession(session, now, origin)) throw Error("官网返回的设备会话无效。");
      credentialStore(mode, "write", Buffer.from(JSON.stringify(session)).toString("base64url"), true);
    }

    const view = pendingView(session, endpoint, mode);
    console.error("请打开官网登录或注册并绑定工作台 " + view.connect_url);
    console.error("请核对验证码 " + view.verification_code + "。绑定后运行 auth resume。");
    console.error("手动创建 Creator API Key " + view.api_keys_url);
    const browserOpenRequested = open && openBrowser(view.connect_url);
    if (!wait) return { ...view, browser_open_requested: browserOpenRequested };
    while (now() < session.expires_at * 1000) {
      await sleep(4000);
      const result = await resume();
      if (result.status !== "authorization_pending") return result;
    }
    return { status: "auth_required", environment: mode, ...authLinks(endpoint), next: "auth login" };
  }

  async function resume() {
    const session = pending();
    if (!session) {
      if (creatorKeyPattern.test(credentialStore(mode, "read"))) {
        return { status: "connected", connected: true, environment: mode };
      }
      return { status: "auth_required", environment: mode, ...authLinks(endpoint), next: "auth login" };
    }
    const result = await post("exchange", { uuid: session.uuid, secret: session.secret });
    if (result.state === "pending") return pendingView(session, endpoint, mode);
    if (result.state !== "exchanged") {
      credentialStore(mode, "delete", "", true);
      return { status: "auth_required", environment: mode, ...authLinks(endpoint), next: "auth login" };
    }
    credentialStore(mode, "write", result.api_key);
    if (credentialStore(mode, "read") !== result.api_key) {
      throw Error("未能验证系统凭据，请到官网 API Key 页面检查本次授权。");
    }
    credentialStore(mode, "delete", "", true);
    return { status: "connected", connected: true, environment: mode };
  }

  return { begin, resume };
}
