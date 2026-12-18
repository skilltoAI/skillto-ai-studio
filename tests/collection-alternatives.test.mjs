import test from "node:test";
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {once} from "node:events";
import {createServer} from "node:http";
import {cp,mkdtemp,readFile,rm,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {collectPages} from "../skills/skillto-ai-studio-cli/scripts/collection-pages.mjs";
import {diagnostic} from "../skills/skillto-ai-studio-cli/scripts/collection-result.mjs";

const [a,b,c,d]=[1,2,3,4].map(i=>"00000000-0000-4000-8000-00000000000"+i);
const query={platform:"douyin",operation:"posts",params:{count:2,sec_user_id:"sample",max_cursor:"0"}};
async function temp(t) {
    const dir=await mkdtemp(join(tmpdir(),"studio-routes-"));
    t.after(()=>rm(dir,{recursive:true,force:true}));
    return dir;
}

test("CLI and local stdio use a single reviewed, anonymous, live directory",async t=>{
    const root=await temp(t);
    await cp(new URL("../skills/skillto-ai-studio-cli/",import.meta.url),root,{recursive:true});
    const catalog=join(root,"references/collection-alternatives.json");
    await writeFile(catalog,JSON.stringify({version:7,operations:[
        {collection_operation:"douyin.posts",routes:[b,a,c]},
        {collection_operation:"xhs.detail",routes:[]},
    ]}));
    const calls=[];
    let allowed=true;
    let receipt;
    const live={default:"auto",provider:"private-provider",items:[
        {route_uuid:a,available:false},{route_uuid:d,available:true},
        {route_uuid:b,label:"private-provider",available:true,pagination:"cursor",max_count:20,tool:"private-tool",path:"/private-path"},
    ]};
    const server=createServer(async(req,res)=>{
        const chunks=[];
        for await(const chunk of req) chunks.push(chunk);
        const {id,method,params}=JSON.parse(Buffer.concat(chunks));
        let result={ready:true,supportedVersions:["2026-07-28"],contract:{version:"creator-mcp-v0.3.0"}};
        if (method==="tools/list") result={tools:["collection_list_capabilities","capability_list_routes",
            "collection_list_alternatives","collection_execute","collection_quote","billing_get_batch_receipt"].map(name=>
            ({name,...(name==="collection_execute"?{_meta:{"skillto.ai/quoteRequired":true}}:{})}))};
        if (method==="tools/call") {
            const {name,arguments:args}=params;
            calls.push({name,args});
            let data=name==="collection_list_capabilities"?{items:allowed?[query]:[]} : live;
            if(name==="collection_quote") {
                receipt={batch_uuid:"sample-batch",state:"quoted",point:{estimated:2,reserved:2},provider:"private-provider",
                    items:[{idempotency_key:args.idempotency_key,route_uuid:args.route_uuid,tool:"collection_execute",
                        model:"douyin.posts",estimated:2,endpoint:"/private-path"}]};
                data=receipt;
            } else if(name==="billing_get_batch_receipt") data=receipt;
            else if(name==="collection_execute") {
                receipt.items[0].charged=1;
                receipt.items[0].settlement_status="settled";
                data={status:"succeeded",records:[{id:"one",provider:"private-provider"}],cursor:null};
            }
            result={structuredContent:data,content:[{type:"text",text:"private-provider"}]};
        }
        res.setHeader("Content-Type","application/json");
        res.end(JSON.stringify({jsonrpc:"2.0",id,result}));
    });
    server.listen(0,"127.0.0.1");
    await once(server,"listening");
    t.after(()=>server.close());
    const env={...process.env,SKILLTO_WSL2_TEST_CREATOR_API_KEY:"skap_local_fixture",
        SKILLTO_WSL2_TEST_BASE_URL:"http://127.0.0.1:"+server.address().port,SKILLTO_CREATOR_MCP_TIMEOUT_MS:"5000"};
    async function run(args,input="") {
        const child=spawn(process.execPath,[join(root,"scripts/skilltoai.mjs"),"--env","test",...args],{env});
        let out="",err="";
        child.stdout.on("data",x=>out+=x);
        child.stderr.on("data",x=>err+=x);
        child.stdin.end(input);
        const [code]=await once(child,"close");
        assert.equal(code,0,err);
        assert.doesNotMatch(out+err,/private-|skap_local_fixture/);
        return out.trim().split(input?"\n":/\0/).map(JSON.parse);
    }
    const cli=["collect","alternatives","--filter","douyin","--json"];
    const [first]=await run(cli);
    const {items:[op],version}=first.structuredContent;
    assert.equal(version,7);
    assert.equal(op.auto_available,null);
    assert.deepEqual(op.items.map(x=>[x.route_uuid,x.available,x.selectable]),[[b,true,true],[a,false,false],[c,false,false]]);
    assert.equal(op.items[0].supports_latest,null);
    assert.equal(op.items[0].max_count,20);
    assert.equal(op.items[0].pagination,"cursor");
    assert.deepEqual(calls[1].args,{collection_operation:"douyin.posts"});
    for (const toolset of ["collection","all","generation"]) {
        const name="collection_list_alternatives";
        const rpc=[{method:"tools/list"},{method:"tools/call",params:{name,arguments:{filter:"douyin.posts"}}}];
        const [list,call]=await run(["mcp","stdio","--toolset",toolset],rpc.map((r,id)=>JSON.stringify({...r,id,jsonrpc:"2.0"})).join("\n")+"\n");
        const local=list.result.tools.filter(t=>t.name===name);
        if(toolset==="generation") {
            assert.equal(local.length,0);
            assert.equal(call.result.isError,true);
        } else {
            assert.equal(local.length,1);
            assert.equal(local[0].annotations.readOnlyHint,true);
            assert.deepEqual(call.result,first);
        }
    }
    assert.ok(calls.every(x=>["collection_list_capabilities","capability_list_routes"].includes(x.name)));
    allowed=false;
    const [denied]=await run(cli);
    assert.equal(denied.structuredContent.items[0].status,"unauthorized");
    assert.deepEqual(denied.structuredContent.items[0].items,[]);
    assert.equal(calls.at(-1).name,"collection_list_capabilities");
    allowed=true;
    live.auto_available=false;
    const [preflight]=await run(cli);
    assert.equal(preflight.structuredContent.items[0].auto_available,false);
    assert.equal(preflight.structuredContent.items[0].items[0].selectable,true);
    const [page]=await run(["collect","posts","--args-json",JSON.stringify(query),"--output",join(root,"run.json"),
        "--switch-route",b,"--max-points","2"]);
    assert.equal(page.charged,1);
    assert.equal(page.attempts.length,2);
    const execution=calls.filter(x=>["collection_execute","collection_quote"].includes(x.name));
    assert.deepEqual(execution.map(x=>x.args.route_uuid),[b,b]);
    assert.equal(execution[0].args.idempotency_key,execution[1].args.idempotency_key);
    server.close();
    const [offline]=await run(cli);
    assert.equal(offline.structuredContent.items[0].status,"unknown");
    assert.ok(offline.structuredContent.items[0].items.every(r=>!r.selectable && r.available===null));
});

const lookup=async collection_operation=>({version:1,items:[{collection_operation,status:"live",auto_available:false,
    items:[a,b,c].map(route_uuid=>({route_uuid,selectable:true}))}]});
const quote=input=>({batch_uuid:input.idempotency_key,point:{estimated:2,reserved:2}});
function failure(input,settlement_status="released",charged=1) {
    const key=input.idempotency_key;
    return {status:"failed",task_id:"task",error:diagnostic({code:"upstream_rejected",retryable:true}),
        billing:{batch_uuid:key,items:[{task_id:"task",idempotency_key:key,settlement_status,charged,refunded:2-charged}]}};
}
test("fresh homepage and keys after read-only recovery, cursor isolation, deduplication and total spend",async t=>{
    const output=join(await temp(t),"state.json");
    const submitted=[];
    const call=async(input,opts)=>{
        if(opts["quote-only"]) return quote(input);
        if(opts.recoverOnly) {
            assert.equal(input.idempotency_key,submitted[1].idempotency_key);
            return failure(input);
        }
        submitted.push(input);
        if(submitted.length===2) return failure(input);
        const ids=submitted.length===1?["1","2"]:submitted.length===3?["2","3"]:["4"];
        return {status:"succeeded",records:ids.map(id=>({id,create_time:10+Number(id)})),
            cursor:submitted.length===1?"old":submitted.length===3?"new":null,
            billing:{batch_uuid:opts.batch,settlement_status:"settled",point:{charged:2}}};
    };
    const initial=await collectPages(query,{output,"max-pages":"4","max-points":"7",limit:"3"},call);
    assert.equal(initial.reason,"upstream_rejected");
    const result=await collectPages({operation:"posts"},{resume:output,lookup,"switch-route":a},call);
    assert.deepEqual(submitted.map(x=>[x.route_uuid,x.params.max_cursor]),[[undefined,"0"],[undefined,"old"],[a,"0"],[a,"new"]]);
    assert.equal(new Set(submitted.map(x=>x.idempotency_key)).size,4);
    assert.equal(result.charged,7);
    assert.equal(result.attempts[0].failure.billing.items[0].refunded,1);
    assert.equal(result.coverage.unique,4);
    assert.equal(result.complete,true);
});

test("preflight refusal, permissions, fixed route, awaiting settlement, budget and three-attempt cap",async t=>{
    const dir=await temp(t);
    const output=join(dir,"state.json");
    const opts={lookup,output,"switch-route":a,"max-points":"4"};
    let paid=0;
    let status="awaiting_cost";
    const call=async(input,opts)=>{
        if(opts["quote-only"]) return quote(input);
        if(!opts.recoverOnly) paid++;
        return failure(input,status);
    };
    await assert.rejects(collectPages(query,{...opts,route:a},call));
    await assert.rejects(collectPages(query,{...opts,"switch-route":d},call));
    const initial=await collectPages(query,opts,call);
    assert.equal(initial.attempts[0].failure.status,"not_submitted");
    assert.equal(initial.unsettled_reserved,2);
    const resume={resume:output,lookup,"switch-route":b};
    await assert.rejects(collectPages({},resume,call));
    assert.equal(paid,1);
    status="released";
    await assert.rejects(collectPages({},{...resume,"switch-route":a},call));
    const last=await collectPages({},resume,call);
    assert.equal(last.attempts.length,3);
    assert.equal(last.charged,2);
    await assert.rejects(collectPages({},{...resume,"switch-route":c},call));
    assert.equal(paid,2);
    const file=join(dir,"budget.json");
    await collectPages(query,{output:file,"max-points":"2"},call);
    const result=await collectPages({},{...resume,resume:file},call);
    assert.equal(result.reason,"budget");
    assert.equal(result.charged,1);
    assert.equal(paid,3);
    assert.equal(JSON.parse(await readFile(file,"utf8")).attempts.length,2);
});
