import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {once} from "node:events";
import {createServer} from "node:http";
import {fileURLToPath} from "node:url";
import test from "node:test";

const cli=fileURLToPath(new URL("../skills/skillto-ai-studio-cli/scripts/skilltoai.mjs",import.meta.url));
test("chat estimate precedes submission, no approval page, zero and unknown are distinct",async t=>{
  const calls=[];
  const batch_uuid="00000000-0000-4000-8000-000000000008";
  let mode="ready";
  const server=createServer(async (req,res)=>{
    const chunks=[];
    for await(const chunk of req) chunks.push(chunk);
    const {id,method,params}=JSON.parse(Buffer.concat(chunks));
    let result={ready:true,supportedVersions:["2026-07-28"],contract:{version:"creator-mcp-v0.3.0"}};
    if(method==="tools/list")result={tools:["generation_video","billing_quote_batch","billing_get_batch_receipt","collection_list_capabilities"].map(name=>({name,_meta:{"skillto.ai/quoteRequired":true}}))};
    if(method==="tools/call"){
      calls.push(params.name);
      const item={tool:"generation_video",model:"studio-test",estimated:5,idempotency_key:"job1"};
      if (mode==="pinned") item.route_uuid=batch_uuid;
      if(params.name==="billing_quote_batch" && mode==="pinned") assert.equal(params.arguments.items[0].request.metadata.studio_route_uuid,batch_uuid);
      const row={batch_uuid,state:"quoted",items:[item],point:{estimated:5,reserved:5}};
      if(mode==="invalid")delete row.point.estimated;
      if(params.name==="billing_get_batch_receipt"&&mode==="ready"){
        row.point.charged=0;item.charged=0;row.settlement_status="settled";
      }
      const data=params.name==="collection_list_capabilities"?{items:[]}:
        params.name==="generation_video"?{task_id:"bms_local"}:row;
      result={content:[{type:"text",text:JSON.stringify(data)}]};
    }
    res.setHeader("Content-Type","application/json");
    res.end(JSON.stringify({jsonrpc:"2.0",id,result}));
  });
  server.listen(0,"127.0.0.1");await once(server,"listening");t.after(()=>server.close());
  async function run(...extra){
    const command = extra[0] === "collect" ? extra :
      ["video","generate","--args-json",JSON.stringify({idempotency_key:"job1",request:{frontend_model_id:"studio-test"}}),...extra];
    const child=spawn(process.execPath,[cli,...command,"--env","test"],{env:{...process.env,SKILLTO_WSL2_TEST_CREATOR_API_KEY:"skap_fixture",SKILLTO_WSL2_TEST_BASE_URL:"http://127.0.0.1:"+server.address().port,SKILLTO_CREATOR_MCP_TIMEOUT_MS:"15000"}});
    let out="",err="";child.stdout.setEncoding("utf8").on("data",c=>out+=c);child.stderr.setEncoding("utf8").on("data",c=>err+=c);
    const [code]=await once(child,"close");
    assert.doesNotMatch(out+err,/studio\/connect|approval_url|skap_fixture/);
    return {out,err,code};
  }
  const catalog = await run("collect", "capabilities");
  assert.equal(catalog.code, 0, catalog.err);
  assert.deepEqual(JSON.parse(catalog.out), {items: []});
  assert.match(catalog.err, /官网当前未向此凭据开放采集操作/);
  assert.deepEqual(calls.splice(0), ["collection_list_capabilities"]);
  const preview=await run("--quote-only");
  assert.equal(preview.code,0,preview.err);assert.deepEqual(calls.splice(0),["billing_quote_batch"]);
  const complete=await run();assert.equal(complete.code,0,complete.err);
  assert.match(complete.err,/预计消耗 5 积分[\s\S]*实际扣除 0 积分/);
  assert.deepEqual(calls.splice(0),["billing_quote_batch","generation_video","billing_get_batch_receipt"]);
  mode="pending";const pending=await run();assert.match(pending.err,/待结算/);assert.doesNotMatch(pending.err,/实际扣除 0/);calls.length=0;
  mode="pinned";const pinned=await run("--route",batch_uuid);assert.equal(pinned.code,0,pinned.err);
  assert.deepEqual(calls.splice(0),["billing_quote_batch","generation_video","billing_get_batch_receipt"]);
  mode="ready";const mismatch=await run("--route",batch_uuid);assert.notEqual(mismatch.code,0);
  assert.deepEqual(calls.splice(0),["billing_quote_batch"]);
  mode="invalid";const invalid=await run();assert.notEqual(invalid.code,0);assert.deepEqual(calls,["billing_quote_batch"]);
});
