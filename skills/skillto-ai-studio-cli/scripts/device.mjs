import { execFileSync, spawn } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";

export function vault(mode, operation, key = "") {
  const resource = "SkillTo.ai-Studio-" + mode;
  if (operation === "write" && !/^skap_[a-zA-Z0-9_-]+$/.test(key)) throw Error("Invalid device credential.");
  try {
    const opts = { windowsHide: true, encoding: "utf8", stdio: ["pipe","pipe","pipe"] };
    if (process.platform === "win32") {
      const script = `
        $ErrorActionPreference="Stop"
        $vault = [Windows.Security.Credentials.PasswordVault,Windows.Security.Credentials,ContentType=WindowsRuntime]::new()
        $resource = $env:SKILLTO_VAULT
        $old = $null
        try { $old = $vault.Retrieve($resource,"Studio") } catch { if ($_.Exception.HResult -ne -2147023728 -and $_.Exception.InnerException.HResult -ne -2147023728) { throw } }
        if ($env:SKILLTO_OP -eq "read") {
          if ($old) { $old.RetrievePassword(); [Console]::Write($old.Password) }
        } elseif ($env:SKILLTO_OP -eq "write") {
          $credential = [Windows.Security.Credentials.PasswordCredential,Windows.Security.Credentials,ContentType=WindowsRuntime]::new($resource,"Studio",[Console]::In.ReadToEnd())
          $vault.Add($credential)
        } elseif ($old) { $vault.Remove($old) }`;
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
function openStudio(endpoint, id) {
  if (!/^[a-f0-9-]{36}$/i.test(id)) throw Error("Invalid Studio session.");
  const url = new URL("/studio/connect",endpoint);
  url.searchParams.set("device",id);
  console.error(url.href);
  if (process.stderr.isTTY && ["win32","darwin"].includes(process.platform)) {
    const child=spawn(process.platform==="win32"?"rundll32.exe":"/usr/bin/open",
      process.platform==="win32"?["url.dll,FileProtocolHandler",url.href]:[url.href],
      {windowsHide:true,stdio:"ignore",detached:true});
    child.on("error",()=>console.error("请在浏览器中打开上述地址。"));child.unref();
  }
  return url.href;
}
export async function login(endpoint,mode) {
  async function post(action,body) {
    const res = await fetch(new URL("/api/skillto-v2/studio/"+action,endpoint), {
      method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body),
      redirect:"error",signal:AbortSignal.timeout(15000)
    });
    if (!res.ok) throw Error("设备授权服务不可用 HTTP "+res.status);
    const result=await res.json();
    if(!result.success||!result.data)throw Error("设备会话已失效，请重新登录。");
    return result.data;
  }
  // Read only the local STASS health identity. No local pairing token or workspace data leaves this machine.
  let workstation_uuid;
  try {
    const health=await fetch("http://127.0.0.1:8080/STASS/health",{redirect:"error",signal:AbortSignal.timeout(1500)}).then(r=>r.json());
    if(health.service==="STASS" && health.protocol===1 && /^[a-f0-9-]{36}$/i.test(health.instanceId))workstation_uuid=health.instanceId;
  } catch { /* A standalone Skills installation can still sign in. */ }
  const {device,secret}=await post("devices",{workstation_uuid});
  console.error("请核对官网设备验证码 "+device.code.toUpperCase());
  openStudio(endpoint,device.uuid);
  while(Date.now()<device.expires_at*1000){
    await delay(4000);
    const result=await post("exchange",{uuid:device.uuid,secret});
    if(result.state==="pending")continue;
    if(result.state!=="exchanged")throw Error("设备授权已取消。");
    vault(mode,"write",result.api_key);
    if(vault(mode,"read")!==result.api_key)throw Error("未能验证系统凭据，请到官网撤销本次授权。");
    return {connected:true,environment:mode};
  }
  throw Error("验证码已过期。");
}
