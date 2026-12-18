import test from "node:test";
import assert from "node:assert/strict";
import {once} from "node:events";
import {execFileSync,spawn} from "node:child_process";
import {createServer} from "node:http";
import {createHash} from "node:crypto";
import {mkdtemp,rm,readFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {consumerTools,businessError,billingText,permitted,productCards,productView,publicView} from "../skills/skillto-ai-studio-cli/scripts/consumer.mjs";
import {publicReceipt} from "../skills/skillto-ai-studio-cli/scripts/collection-result.mjs";
import {download,pythonExecutable} from "../skills/skillto-ai-studio-cli/scripts/delivery.mjs";

const cli=fileURLToPath(new URL("../skills/skillto-ai-studio-cli/scripts/skilltoai.mjs",import.meta.url));
const asset_uuid="c1017d4d-c79e-4e69-8b36-80a8eec518be";
const url="https://www.skillto.ai/s/px49yc";
const denied=["asset_approve_product","marketplace_create_order","ai_assets_publish","billing_adjust_balance","skill_product_get_recording_view",
    "account_admin","workflow_approve","drawing_manage_products","generation_admin","collection_ops"];
test("user permissions, exact URL origin, one open per operation and fallback",()=>{
    for (const name of denied) assert.equal(permitted(name),false);
    for (const name of ["drawing_run_node","asset_upload_resource","drawing_create_canvas","workflow_validate_draft",
        "collection_execute","generation_video",...consumerTools]) assert.equal(permitted(name),true,name);
    const opened=new Set(),urls=[];
    const issue=(raw,code="PURCHASE_REQUIRED")=>businessError({error:{code,action:{url:raw}}},{slug:"px49yc"},
        u=>urls.push(u),opened).error;
    for(const raw of [url+"/x",url+"?next=foo",url+"2","https://www.skillto.ai.evil/s/px49yc",
        "http://www.skillto.ai/s/px49yc","https://user@www.skillto.ai/s/px49yc"]) assert.equal(issue(raw).action,undefined);
    assert.equal(issue(url).browser_open_requested,true);
    assert.equal(issue(url).browser_open_requested,false);
    assert.match(issue("https://evil","insufficient_points").message,/积分不足/);
    assert.deepEqual(urls,[url,"https://www.skillto.ai/pricing#recharge"]);
    assert.equal(publicView({asset_uuid,access:{state:"revoked"},prompt:"forbidden"}).prompt,undefined);
});

test("public specs stay visible, restricted content and review metadata never ride along",()=>{
    const specs={width:1920,height:1080,duration_seconds:8.5,fps:30,version:"1.0",overlay:false,
        tags:["motion"],semantics:["route"],themes:["sports"],rating:4.5,style:"flat",
        aspect_ratio:"16:9",media_slots_summary:"two slots"};
    const row={asset_uuid,product_slug:"px49yc",asset_type:"stcomp_package",locked:true,title:"Demo",
        cover_url:"https://www.skillto.ai/cover",public_summary:"Public",prompt:"Private text",
        description:"Private description",video_url:"Private video",package_url:"Private zip",
        source_asset_uuid:"Private source",metadata:{...specs,rating_source:"Private review",
            acceptance_sha256:"Private digest",tags:["motion",{name:"Private"}],debug:"Private"}};
    for(const card of [productCards({items:[row]},"px49yc").items[0],
        productView("ai_assets_search",{items:[row]}).items[0],productView("ai_assets_get",row),
        productView("ai_assets_get_access",row)]) {
        assert.deepEqual(card.metadata,specs);
        assert.equal(card.title,"Demo");
        assert.equal(card.cover_url,row.cover_url);
        assert.equal(card.public_summary,"Public");
        assert.doesNotMatch(JSON.stringify(card),/Private/);
    }
    const owned=productView("ai_assets_get",{...row,locked:false});
    assert.equal(owned.prompt,row.prompt);
    assert.doesNotMatch(JSON.stringify(owned),/Private (review|digest|source|video|zip)/);
});

test("only entitled StComp cards retain scoped frames and typed slot and color details",()=>{
    const slug="px49yc";
    const frames=Array.from({length:24},(_,i)=>"https://www.skillto.ai/api/skillto-v2/products/"+slug+
        "/deliverables/"+asset_uuid+"/frame-"+i);
    const slot={key:"intro",label:"Opening",types:["video"],min:0,max:3,min_width:1920,min_height:1080,aspect_ratios:["16:9"]};
    const color={key:"accent",label:"Accent",usage:"Titles",default:"#008877"};
    const row={asset_uuid,product_slug:slug,asset_type:"stcomp_package",locked:false,keyframe_urls:frames,
        keyframe_file_uuids:["hidden"],source_card_uuid:"hidden",metadata:{media_slots_summary:"1 slot",
            media_slots:[{...slot,types:["video",{debug:"hidden"}],internal:"hidden"}],
            palette:[{...color,source:"hidden"}]}};
    const views=r=>[productCards({items:[r]},slug).items[0],productView("ai_assets_search",{items:[r]}).items[0],
        productView("ai_assets_get",r),productView("ai_assets_get_access",r)];
    for (const card of views(row)) {
        assert.deepEqual(card.keyframe_urls,frames);
        assert.deepEqual(card.metadata,{media_slots_summary:"1 slot",media_slots:[slot],palette:[color]});
        assert.doesNotMatch(JSON.stringify(card),/hidden/);
    }
    for (const patch of [{locked:true},{locked:undefined},{access:{state:"revoked"}},{asset_type:"red_white_video"}]) {
        for (const card of views({...row,...patch})) {
            assert.deepEqual(card.metadata,{media_slots_summary:"1 slot"});
            assert.equal(card.keyframe_urls,undefined);
        }
    }
    for (const bad of [frames[1],frames[0]+"?preview=1",frames[0].replace(slug,"other"),
        frames[0].replace(asset_uuid,"other"),frames[0].replace("www.skillto.ai","example.org")]) {
        assert.equal(productView("ai_assets_get",{...row,keyframe_urls:[bad]}).keyframe_urls,undefined);
    }
    const over=productView("ai_assets_get",{...row,keyframe_urls:[...frames,frames[0].slice(0,-1)+"24"],
        metadata:{media_slots:Array(33).fill(slot),palette:Array(33).fill(color)}});
    assert.equal(over.keyframe_urls,undefined);
    assert.equal(over.metadata,undefined);
});

test("point error details preserve server values and never infer a shortfall",()=>{
    const code="INSUFFICIENT_POINTS";
    const details=[{code,path:"other",expected:99,actual:88},{code,path:"point",expected:6,actual:0}];
    const issue=error=>businessError({error},{},()=>false).error;
    const result=issue({code,details});
    assert.match(result.message,/所需 6 积分.*可用 0 积分/);
    assert.deepEqual([result.required,result.available,result.shortfall],[6,0,undefined]);
    assert.equal(issue({code,details,available_points:2}).available,2);
    assert.equal(issue({code,details:[details[0]]}).required,undefined);
});

test("cloud figures are preserved, unknown and zero differ",()=>{
    const point={estimated:5,reserved:6,available_before:21,available_after_reserve:15,actual_consumed:7,
        charged:7,additional_charged:1,refunded:0,available_after:14};
    const reference_amount={currency:"CNY",reserved:"0.12",charged:"0.14"};
    const receipt=publicReceipt({point,reference_amount,provider:"hidden"});
    assert.deepEqual(receipt,{point,reference_amount});
    const text=billingText(receipt,true);
    for(const value of ["预扣后 15","实际消耗 7","退回 0","补扣 1","结算后 14","CNY 0.12","CNY 0.14"]) assert.ok(text.includes(value));
    assert.match(billingText({point:{reserved:100}},true),/预扣约 未知.*实际扣除 未知.*待结算/);
});

test("ordinary CLI, stdio and verified, non-overwriting delivery via loopback only",async t=>{
    const dir=await mkdtemp(join(tmpdir(),"studio-test-"));
    t.after(()=>rm(dir,{recursive:true,force:true}));
    const python=pythonExecutable();
    const zip=path=>execFileSync(python,["-c",String.raw`import zipfile,sys,io
b=io.BytesIO()
with zipfile.ZipFile(b,'w') as z:
 z.writestr('demo/SKILL.md','---\nname: demo\ndescription: Example\n---\nDemo')
 z.writestr('demo/README.md','No dependencies')
 z.writestr(sys.argv[1], 'raise Exception()')
sys.stdout.buffer.write(b.getvalue())`,path]);
    let archive=zip("demo/noexec.py"), calls=[], v1=false, modern=false;
    const skillPath="/api/skillto-v2/downloads/test_token";
    const assetPath="/api/skillto-v2/products/px49yc/deliverables/"+asset_uuid+"/video?download=1";
    const media=Buffer.from("AAAAAGZ0eXBpc29t","base64");
    const server=createServer(async (req,res)=>{
        if([skillPath,assetPath].includes(req.url)) {
            assert.equal(req.headers.authorization,"Bearer skap_fixture");
            res.end(req.url===assetPath?media:archive);
            return;
        }
        const chunks=[];
        for await(const chunk of req)chunks.push(chunk);
        const {id,method,params}=JSON.parse(Buffer.concat(chunks));
        let result={ready:true,supportedVersions:["2026-07-28"],contract:{version:"creator-mcp-v0.3.0"}};
        if(method==="tools/list")result={tools:[...consumerTools,...denied,"drawing_run_node","asset_upload_resource",
            "drawing_quote_node","billing_get_batch_receipt","collection_execute","collection_quote"].map(name=>({
            name,_meta:{"skillto.ai/quoteRequired":["drawing_run_node","collection_execute"].includes(name)}}))};
        if(v1 && method==="tools/list")result.tools=result.tools.filter(({name})=>name.startsWith("marketplace_") ||
            ["ai_assets_download","ai_assets_list_product_items"].includes(name));
        if(method==="tools/call"){
            calls.push(params.name);
            const locked={asset_uuid,title:"演示",prompt:"NOLEAK",download_url:"NOLEAK",
                access:{state:"locked",reason:"purchase_required",product_url:url,product_slug:"px49yc"}};
            const receipt={batch_uuid:asset_uuid,state:"quoted",point:{estimated:3,reserved:4,available_before:11,
                available_after_reserve:7},reference_amount:{currency:"USD",reserved:"0.30"},
                items:[{idempotency_key:"node1",tool:"drawing_run_node",estimated:3,model:"demo"}]};
            if(params.name==="billing_get_batch_receipt" && calls.includes("drawing_run_node")) {
                Object.assign(receipt.point,{actual_consumed:3,charged:3,refunded:1,additional_charged:0,available_after:8});
                receipt.reference_amount.charged="0.20";
                receipt.settlement_status="settled";
            }
            const data=({
                drawing_quote_node:receipt,billing_get_batch_receipt:receipt,drawing_run_node:{task_id:"job"},
                collection_quote:{error:{code:"INSUFFICIENT_POINTS",required:5,available:1,shortfall:4}},
                ai_assets_search:{items:[locked,{title:"OK",asset_uuid,access:{state:"granted"},prompt:"allowed"}]},
                ai_assets_get_access:locked,
                marketplace_get_access:{slug:params.arguments.slug,
                    access:{state:params.arguments.slug==="revoked"?"revoked":"granted"}},
                marketplace_download_skill:{url:base+skillPath,filename:"demo.zip",size_bytes:archive.length,
                    sha256:createHash("sha256").update(archive).digest("hex")},
                marketplace_search_products:{items:[{slug:"px49yc",title:"Demo",product_type:"skill"}]},
                ai_assets_list_product_items:{items:[{asset_uuid,asset_type:"red_white_video",locked:false,
                    title:"Video",prompt:"paid prompt"}]},
                ai_assets_download:{url:base+assetPath,filename:"clip.mp4",size_bytes:media.length,
                    sha256:createHash("sha256").update(media).digest("hex")},
            })[params.name];
            if(v1 && params.name==="marketplace_get_access")
                Object.assign(data,{state:"owned",owned:true,access:undefined});
            if(v1 && params.name==="ai_assets_download")assert.deepEqual(params.arguments,{asset_uuid,slug:"px49yc"});
            if(v1 && params.name==="ai_assets_list_product_items")assert.deepEqual(params.arguments,{slug:"px49yc"});
            if(modern) {
                const owned={asset_uuid,asset_type:"red_white_video",product_slug:"px49yc",product_url:url,
                    title:"Sample",locked:false,prompt:"paid prompt"};
                if(params.name==="ai_assets_get_access") {
                    assert.deepEqual(params.arguments,{slug:"px49yc",asset_uuid});
                    Object.assign(data,owned,{access:undefined});
                }
                if(params.name==="ai_assets_search") Object.assign(data,{items:[owned],has_more:true});
                if(params.name==="ai_assets_download") {
                    assert.deepEqual(params.arguments,{slug:"px49yc",asset_uuid});
                    data.url="https://www.skillto.ai"+assetPath;
                }
            }
            result={structuredContent:data,content:[{type:"text",text:"NOLEAK"}]};
        }
        res.setHeader("Content-Type","application/json");
        if (params?.name==="marketplace_get_access" && params.arguments.slug==="buy") {
            res.end(JSON.stringify({jsonrpc:"2.0",id,error:{code:-32000,message:"NOT PUBLIC",
                data:{code:"PURCHASE_REQUIRED",action:{url:"https://www.skillto.ai/s/buy"}}}}));
        } else res.end(JSON.stringify({jsonrpc:"2.0",id,result}));
    });
    server.listen(0,"127.0.0.1");await once(server,"listening");t.after(()=>server.close());
    const base="http://127.0.0.1:"+server.address().port;
    async function run(args,requests=[]){
        const child=spawn(process.execPath,[cli,...args,"--env","test","--json"],{env:{...process.env,
            SKILLTO_WSL2_TEST_CREATOR_API_KEY:"skap_fixture",SKILLTO_WSL2_TEST_BASE_URL:base,SKILLTO_CREATOR_MCP_TIMEOUT_MS:"15000"}});
        let out="",err="";
        child.stdout.setEncoding("utf8").on("data",c=>out+=c);
        child.stderr.setEncoding("utf8").on("data",c=>err+=c);
        child.stdin.end(requests.map((r,i)=>JSON.stringify({jsonrpc:"2.0",id:i+1,...r})+"\n").join(""));
        const [code]=await once(child,"close");
        assert.doesNotMatch(out+err,/NOLEAK|skap_fixture/);
        return {out,err,code};
    }
    const listed=await run(["tools:list"]);
    assert.equal(listed.code,0,listed.err);
    for(const name of consumerTools) assert.ok(listed.out.includes(name));
    for(const name of denied)assert.ok(!listed.out.includes(name));
    assert.notEqual((await run(["tools:call",denied[0]])).code,0);
    const remote=await run(["mcp","stdio"],[{method:"tools/list"},{method:"tools/call",params:{name:denied[1]}},
        {method:"tools/call",params:{name:"ai_assets_search",arguments:{library:"stcomp"}}},
        {method:"tools/call",params:{name:"ai_assets_list_product_items",arguments:{slug:"px49yc",recording:1}}},
        {method:"tools/call",params:{name:"ai_assets_get",arguments:{asset_uuid,preview:1}}}]);
    assert.equal(remote.code,0,remote.err);
    const replies=remote.out.trim().split("\n").map(s=>JSON.parse(s).result);
    assert.ok(!replies[0].tools.some(tool=>denied.includes(tool.name)));
    assert.equal(replies[1].isError,true);
    assert.equal(replies[2].structuredContent.items[0].locked,true);
    assert.equal(replies[3].isError,true);
    assert.equal(replies[4].isError,true);
    const rows=await run(["assets","list","--library","red-white","--query","demo"]);
    assert.equal(rows.code,0,rows.err);
    assert.match(rows.out,/allowed/);
    const locked=await run(["assets","download","--asset-uuid",asset_uuid]);
    assert.match(locked.err,/尚未购买.*px49yc/);
    assert.deepEqual(calls,["ai_assets_search","ai_assets_search","ai_assets_get_access"]);
    const charged=await run(["mcp","stdio"],[["drawing_run_node",{idempotency_key:"node1"}],
        ["drawing_run_node",{idempotency_key:"node1",batch_uuid:asset_uuid}],
        ["collection_execute",{idempotency_key:"post1"}]].map(([name,args])=>({method:"tools/call",params:{name,arguments:args}})));
    assert.equal(charged.code,0,charged.err);
    assert.match(charged.err,/USD 0.30.*预扣后 7[\s\S]*USD 0.20.*退回 1.*结算后 8/);
    assert.match(charged.err,/缺口 4 积分.*pricing#recharge/);
    assert.deepEqual(calls.slice(3),["drawing_quote_node","billing_get_batch_receipt","drawing_run_node",
        "billing_get_batch_receipt","collection_quote"]);
    const install=["skill","install","--slug","px49yc","--skills-dir",join(dir,"skills")];
    const guide=await run(["skill","guide","--slug","buy"]);
    assert.match(guide.err,/尚未购买.*\/s\/buy/);
    assert.doesNotMatch(guide.out+guide.err,/NOT PUBLIC/);
    assert.match((await run(["skill","guide","--slug","revoked"])).out,/ENTITLEMENT_REVOKED/);
    assert.ok(!calls.includes("marketplace_get_skill_guide"));
    const installed=await run(install);
    assert.equal(installed.code,0,installed.err);
    assert.equal(JSON.parse(installed.out).structuredContent.installation.verified,true);
    assert.match((await run(install)).err,/同名技能/);
    archive=zip("../escape");
    assert.match((await run(install)).err,/不安全/);
    assert.match(await readFile(join(dir,"skills/demo/SKILL.md"),"utf8"),/name: demo/);
    const file={url:"https://evil.invalid/file",size:3,sha256:"0".repeat(64)};
    await assert.rejects(download(file,join(dir,"file"),base,()=>assert.fail()),/来源/);
    await assert.rejects(download({...file,url:base+"/zip"},join(dir,"file"),base,async()=>new Response("abc")),/摘要/);
    const binding={slug:"other",asset_uuid,library:"red-white",authorization:"Bearer skap_fixture"};
    await assert.rejects(download({...file,url:base+assetPath},join(dir,"wrong"),base,()=>assert.fail(),binding),/用途/);
    v1=true;
    const limited=await run(["tools:list"]);
    assert.doesNotMatch(limited.out,/ai_assets_search|ai_assets_prepare_import|ai_assets_get_access/);
    const products=await run(["assets","list","--library","red-white","--query","Demo"]);
    assert.equal(JSON.parse(products.out).structuredContent.kind,"products");
    const byId=await run(["assets","get","--slug","px49yc","--asset-uuid",asset_uuid]);
    assert.match(byId.out,/paid prompt/);
    const dest=join(dir,"clip.mp4");
    const save=["assets","download","--asset-uuid",asset_uuid,"--save",dest];
    assert.match((await run(save)).err,/--slug/);
    const result=await run([...save,"--slug","px49yc"]);
    assert.equal(result.code,0,result.err);
    assert.deepEqual(await readFile(dest),media);
    assert.deepEqual(calls.slice(-3),["marketplace_get_access","ai_assets_list_product_items","ai_assets_download"]);
    v1=false;modern=true;
    const search=await run(["assets","list","--library","red-white"]);
    const page=JSON.parse(search.out).structuredContent;
    assert.equal(page.items[0].access.state,"owned");
    assert.equal(page.items[0].slug,"px49yc");
    assert.equal(page.has_more,true);
    const second=join(dir,"second.mp4");
    const saved=await run(["assets","download","--slug","px49yc","--asset-uuid",asset_uuid,
        "--library","red-white","--save",second]);
    assert.equal(saved.code,0,saved.err);
    assert.deepEqual(await readFile(second),media);
    assert.deepEqual(calls.slice(-2),["ai_assets_get_access","ai_assets_download"]);
});
