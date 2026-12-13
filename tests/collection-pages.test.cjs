const {test}=require("node:test");
const assert=require("node:assert/strict");
const {mkdtemp,readFile}=require("node:fs/promises");
const {tmpdir}=require("node:os");
const {join}=require("node:path");
const load=()=>import("../skills/skillto-ai-studio-cli/scripts/collection-pages.mjs");
const req={platform:"douyin",operation:"posts",params:{sec_user_id:"abc"}};
const file=async()=>join(await mkdtemp(join(tmpdir(),"studio-pages-")),"state.json");
test("unknown pagination and failed pages do not complete the window",async()=>{
    const {collectPages}=await load();
    for(const failure of [true,false]) {
        const output=await file();
        const r=await collectPages(req,{output,since:"3"},async (a,o)=>{
            if(o["quote-only"])return {batch_uuid:"b",point:{estimated:2,reserved:2}};
            const billing={batch_uuid:"b",items:[{idempotency_key:a.idempotency_key,charged:0,refunded:2}]};
            return failure ? {billing,status:"failed",task_id:"t",error:{code:"upstream_rejected"},records:null,cursor:null} :
                {billing,status:"succeeded",records:[{id:"1",create_time:1}],cursor:null,pagination_status:"unknown"};
        });
        assert.equal(r.complete,false);
        if(failure) {
            assert.equal(r.coverage.unique,null);
            assert.equal(r.pending.refunded,2);
            assert.equal(r.pending.error.code,"upstream_rejected");
            assert.equal(r.pending.task_id,"t");
        } else assert.equal(r.reason,"unknown");
    }
});
test("pinned works, long cursor, budget and resume", async()=>{
    const {collectPages}=await load(), output=await file();
    let calls=0;
    const call=async(a,opts)=>{
        if (opts["quote-only"]) return {batch_uuid:a.idempotency_key,point:{estimated:3,reserved:4}};
        assert.equal(opts.batch,a.idempotency_key);
        calls++;
        if(calls===2) assert.equal(a.params.max_cursor,"9007199254740993");
        return {status:"succeeded",task_id:"task",billing:{batch_uuid:opts.batch,point:{charged:3}},
            records:calls===1?[{id:"1",is_top:true,create_time:1},{id:"2",create_time:6}]:
                [{id:"2",create_time:6},{id:"3",create_time:5},{id:"4",create_time:2}],
            next_params:{max_cursor:"9007199254740993"},pagination_status:"more"};
    };
    const r=await collectPages(req,{output,limit:"2",since:"3","max-pages":"3","max-points":"6"},call);
    assert.equal(r.reason,"budget");
    assert.equal(calls,1);
    const s=await collectPages({operation:"posts"},{resume:output,"max-points":"7"},call);
    assert.deepEqual(s.records.map(r=>r.id),["2","3"]);
    assert.equal(s.complete,true);
    assert.equal(s.charged,6);
    assert.equal(calls,2);
});
test("a disconnected page reuses its original quote and key",async()=>{
    const {collectPages}=await load(), output=await file();
    let key;
    const a=await collectPages(req,{output},async(input,opts)=>{
        if(opts["quote-only"]){key=input.idempotency_key;return {batch_uuid:"old",point:{estimated:3,reserved:4}};}
        throw Error("offline");
    });
    assert.equal(a.unsettled_reserved,4);
    assert.equal(JSON.parse(await readFile(output)).pending.key,key);
    const r=await collectPages({operation:"posts"},{resume:output},async(input,opts)=>{
        if(opts.receipt) return {batch_uuid:"old",point:{charged:2}};
        assert.equal(opts.batch,"old");
        assert.equal(input.idempotency_key,key);
        return {status:"succeeded",task_id:"t",records:[],cursor:null};
    });
    assert.equal(r.charged,2);
    assert.equal(r.complete,true);
});
test("repeated cursors stop and unbounded calls are rejected",async()=>{
    const {collectPages}=await load(), output=await file();
    await assert.rejects(collectPages(req,{"max-pages":"3"},()=>{}));
    const r=await collectPages(req,{output,"max-pages":"3","max-points":"9"},async(_,opts)=>
        opts["quote-only"]?{batch_uuid:"b",point:{estimated:2,reserved:2}}:
        {status:"succeeded",records:[],next_params:{max_cursor:"123"},billing:{batch_uuid:"b"}});
    assert.equal(r.reason,"repeated_cursor");
    assert.equal(r.complete,false);
    assert.equal(r.unsettled_reserved,4);
});
