import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {copyFile, mkdtemp, open, rm} from "node:fs/promises";
import {constants} from "node:fs";
import {tmpdir} from "node:os";
import {basename, join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {isGranted,productCards} from "./consumer.mjs";
import {collectionResponse} from "./collection-result.mjs";

function payload(response) {
    try {return response.structuredContent ?? JSON.parse(response.content[0].text);}
    catch {throw Error("官网未返回结构化交付凭证。");}
}

export async function download(file, path, testOrigin, http=fetch, binding={}) {
    const sha=file.sha256, size=file.size_bytes??file.size;
    if(!Number.isSafeInteger(size) || size<=0 || size>512*1024*1024 || !/^[a-f0-9]{64}$/.test(sha))
        throw Error("交付文件大小或 SHA-256 缺失或无效。");
    let url=new URL(file.download_url??file.url);
    // Isolated servers may emit canonical URLs. Keep test credentials and all traffic on loopback.
    if (testOrigin && binding.authorization && url.origin==="https://www.skillto.ai" &&
        !url.username && !url.password && !url.hash && url.pathname.startsWith("/api/skillto-v2/"))
        url=new URL(url.pathname+url.search,testOrigin);
    const local=testOrigin && url.origin===testOrigin && ["127.0.0.1","localhost","[::1]"].includes(url.hostname);
    if ((testOrigin ? !local : url.origin!=="https://www.skillto.ai") || url.username || url.password || url.hash)
        throw Error("拒绝非官网交付来源。");
    const headers={};
    if (binding.authorization) {
        const prefix="/api/skillto-v2/products/"+binding.slug+"/deliverables/"+binding.asset_uuid+"/";
        const assetPath=({stcomp:"package","red-white":"video?download=1"})[binding.library];
        const valid=binding.skill ? /^\/api\/skillto-v2\/downloads\/[a-zA-Z0-9_-]+$/.test(url.pathname+url.search) :
            assetPath && url.pathname+url.search===prefix+assetPath;
        if (!valid) throw Error("官网交付地址与凭证用途不匹配。");
        headers.Authorization=binding.authorization;
    }
    const res=await http(url,{headers,redirect:"error",signal:AbortSignal.timeout(120000)});
    if (!res.ok || !res.body || res.redirected) throw Error("交付未成功，请重新查询权益。");
    const output=await open(path,"wx",0o600);
    const hash=createHash("sha256");
    let written=0;
    try {
        for await (const chunk of res.body) {
            written+=chunk.length;
            if(written>size) throw Error("文件超出声明大小。");
            hash.update(chunk);
            await output.writeFile(chunk);
        }
    } finally { await output.close(); }
    if(written!==size || hash.digest("hex")!==sha) throw Error("交付文件长度或摘要校验失败。");
    return {size,sha256:sha};
}

export function pythonExecutable(env=process.env) {
    if (env.STUDIO_CONSUMER_PYTHON) return env.STUDIO_CONSUMER_PYTHON;
    if (process.platform!=="win32") return "python3";
    // Resolve pyenv-win's .bat shim once. Never pass delivery paths or arguments through a shell.
    return execFileSync("powershell.exe",["-NoProfile","-NonInteractive","-Command",
        "python -I -c 'import sys;print(sys.executable.encode().hex())'"],{
        encoding:"utf8",windowsHide:true,env,timeout:60000,
    }).trim().replace(/^[0-9a-f]+$/i,hex=>Buffer.from(hex,"hex").toString("utf8"));
}

function runPython(script,args) {
    const env=Object.fromEntries(Object.entries(process.env).filter(([k])=>!/CREATOR_API_KEY|PYTHONPATH|PYTHONHOME/i.test(k)));
    try {
        const result=execFileSync(pythonExecutable(env),["-B","-X","utf8",script,...args],{
            encoding:"utf8",stdio:["ignore","pipe","pipe"],env,windowsHide:true,timeout:600000,
        });
        return JSON.parse(result);
    } catch(error) {
        const message=error.stderr?.trim().match(/^STUDIO: ([^\r\n]{1,180})$/u)?.[1];
        throw Error(message??"交付校验或导入失败，请检查 Python、目标客户端、配对和本机依赖。");
    }
}

export async function deliver(client,tools,name,args,options) {
    const skill=name.startsWith("marketplace_");
    const key=skill?"slug":"asset_uuid";
    if(!args[key]) throw Error("请提供明确的商品 slug 或资产 UUID。");
    if(options.localAction==="import" && (!options.profile || basename(options["studio-client"]??"")!=="client.py"))
        throw Error("导入需指定已配对的 --profile 和 Studio 的 --studio-client client.py。");
    const scoped=!skill && (!tools.some(t=>t.name==="ai_assets_get_access") ||
        tools.find(t=>t.name===name)?.inputSchema?.required?.includes("slug"));
    if (scoped && !args.slug) throw Error("当前平台需同时提供商品 --slug 与卡片 --asset-uuid。");
    const accessTool=skill||scoped?"marketplace_get_access":"ai_assets_get_access";
    async function read(tool,params) {
        const spec=tools.find(t=>t.name===tool);
        if(!spec || spec.annotations?.billingHint==="paid" || spec._meta?.["skillto.ai/quoteRequired"])
            throw Error("缺少普通用户交付能力 "+tool);
        return client.callTool(tool,params);
    }
    const identity=!skill && args.slug ? {slug:args.slug,asset_uuid:args.asset_uuid} : {[key]:args[key]};
    const check=await read(accessTool,scoped?{slug:args.slug}:identity);
    if(check.isError) return check;
    const access=payload(check);
    if ((access[key] && access[key]!==args[key]) || (scoped && access.slug!==args.slug) ||
        (args.slug && access.product_slug && access.product_slug!==args.slug))
        throw Error("权益对象不一致。");
    if(!isGranted(access)) {
        const state=access.access??access;
        const locked=state.reason==="purchase_required" || (!state.reason &&
            (state.state==="locked" || (!state.state && state.locked===true)));
        const hint=locked?(state.product_url??state.action?.url??access.action?.url):null;
        return collectionResponse({error:{code:locked?"PURCHASE_REQUIRED":"ENTITLEMENT_REVOKED",
            product_slug:state.product_slug,
            ...(hint?{action:{url:hint}}:{})}},true);
    }
    let card;
    if (scoped) {
        const list=await read("ai_assets_list_product_items",{slug:args.slug});
        if (list.isError) return list;
        const matches=productCards(payload(list),args.slug,identity).items;
        if (matches.length!==1 || matches[0].locked || !["red-white","stcomp"].includes(matches[0].library) ||
            (args.library && args.library!==matches[0].library))
            throw Error("商品卡片、类型或当前权益不匹配。");
        card=matches[0];
    } else if (!skill && access.product_slug) {
        if (access.asset_uuid!==args.asset_uuid) throw Error("权益卡片不匹配。");
        identity.slug=access.product_slug;
        card=productCards({items:[access]},identity.slug).items[0];
        if (!["red-white","stcomp"].includes(card.library) || (args.library && args.library!==card.library))
            throw Error("卡片类型与指定资产库不符。");
    }
    const response=await read(name,identity);
    if(response.isError) return response;
    const data={...card,...payload(response)};
    if((data.access || data.locked || data.has_access===false || data.allowed===false ||
        ["locked","revoked","blocked"].includes(data.state)) && !isGranted(data))
        return collectionResponse({error:{code:"ENTITLEMENT_REVOKED"}},true);
    if((data[key] && data[key]!==args[key]) || (card && (data.slug!==identity.slug ||
        (data.product_slug && data.product_slug!==identity.slug) || data.library!==card.library)) ||
        (access.revision_uuid && data.revision_uuid && access.revision_uuid!==data.revision_uuid))
        throw Error("权益与交付对象或修订不一致。");
    if (!options.localAction && !options.save) return collectionResponse(data);
    let file=data.download??data.file??data;
    if (name==="ai_assets_prepare_import" && !file.url && !file.download_url) {
        const fetched=await read("ai_assets_download",identity);
        if (fetched.isError) return fetched;
        const body=payload(fetched);
        const revision=data.revision_uuid??access.revision_uuid;
        if ((body.asset_uuid && body.asset_uuid!==args.asset_uuid) || (revision && body.revision_uuid!==revision) ||
            ((body.access || body.locked || body.has_access===false) && !isGranted(body)))
            throw Error("下载授权与导入凭证不一致。");
        file=body.download??body.file??body;
    }
    const dir=await mkdtemp(join(tmpdir(),"studio-delivery-"));
    try {
        const path=join(dir,"payload");
        const verified=await download(file,path,options.testOrigin,fetch,{
            ...identity,library:card?.library,skill,authorization:skill||card?client.authorization:undefined,
        });
        const result={...verified,...identity,revision_uuid:data.revision_uuid??access.revision_uuid};
        if(options.localAction==="install") {
            const script=fileURLToPath(new URL("./install_delivery.py",import.meta.url));
            const host=options.host??(process.env.CLAUDECODE?"claude":"codex");
            if(!["codex","claude"].includes(host)) throw Error("请选择 codex 或 claude。");
            result.installation=runPython(script,[path,verified.sha256,host,options["skills-dir"]??""]);
        } else if(options.localAction==="import") {
            const library=data.library??({red_white_video:"red-white",stcomp_package:"stcomp"})[data.asset_type]??args.library;
            if(!["red-white","stcomp"].includes(library) || (args.library && args.library!==library))
                throw Error("交付库不匹配。");
            if(library==="stcomp" && options["reviewed-sha256"]!==verified.sha256)
                throw Error("请先下载并审阅 StComp 包，再以 --reviewed-sha256 指定已审阅且获准执行的摘要。");
            const meta={...result,library,topic:options.topic,title:data.title,prompt:data.prompt,
                filename:file.filename,createProject:!!options["create-project"],reviewedSha256:options["reviewed-sha256"]};
            const json=join(dir,"metadata.json");
            const {writeFile}=await import("node:fs/promises");
            await writeFile(json,JSON.stringify(meta),{mode:0o600,flag:"wx"});
            result.imported=runPython(resolve(options["studio-client"]),["import-delivery","--profile",resolve(options.profile),
                "--file",path,"--arguments",json]);
        } else {
            await copyFile(path,resolve(options.save),constants.COPYFILE_EXCL);
            result.saved=resolve(options.save);
        }
        return collectionResponse(result);
    } finally { await rm(dir,{recursive:true,force:true}); }
}
