import test from "node:test";
import assert from "node:assert/strict";
import {mkdtemp} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {configureSearch,rankRecords} from "../skills/skillto-ai-studio-cli/scripts/douyin-search.mjs";
import {collectPages} from "../skills/skillto-ai-studio-cli/scripts/collection-pages.mjs";

const query=()=>({platform:"douyin",operation:"search",params:{keyword:"SeedAudio 1.5"}});
const now=1796900000;
const video=(id,days,likes)=>({id,create_time:now-days*86400,statistics:{digg_count:likes}});
test("weekly and monthly select explicit algorithms and filter by publication time",()=>{
    for(const [ranking,mode,publish,days] of [["weekly","video_v2","7",7],["monthly","experience","180",30]]){
        const args=query();
        const window=configureSearch(args,{ranking},now);
        assert.deepEqual(args.params,{keyword:"SeedAudio 1.5",search_mode:mode,sort_type:"1",publish_time:publish});
        const records=[video("old",days+1,5000),video("a",days,10),video("b",1,20),video("b",1,20),video("future",-1,50),{id:"unknown"}];
        assert.deepEqual(rankRecords(records,window).map(x=>x.id),["b","a"]);
    }
    const raw=query();
    assert.equal(configureSearch(raw,{"search-mode":"experience"}),undefined);
    assert.deepEqual(raw.params,{keyword:"SeedAudio 1.5",search_mode:"experience"});
    assert.throws(()=>configureSearch(query(),{ranking:"monthly","search-mode":"video_v2"}));
    assert.throws(()=>configureSearch(query(),{ranking:"weekly",since:"0"}));
    assert.throws(()=>configureSearch({...query(),platform:"xhs"},{ranking:"weekly"}));
    assert.throws(()=>configureSearch({...query(),params:{keyword:"x",publish_time:"30"}},{ranking:"monthly"}));
});
test("resume retains mode, original window, cursor, and ranks before limiting",async()=>{
    const args=query();
    const rankWindow=configureSearch(args,{ranking:"monthly"},now);
    const output=join(await mkdtemp(join(tmpdir(),"rank-")),"state.json");
    const call=async (a,o)=>{
        assert.equal(a.params.search_mode,"experience");
        if(o["quote-only"])return {batch_uuid:a.idempotency_key,point:{estimated:8,reserved:8}};
        const page2=a.params.cursor===12;
        if(page2) assert.equal(a.params.search_id,"session");
        return {status:"succeeded",billing:{batch_uuid:o.batch,point:{charged:7}},
            records:page2?[video("later",12,400),video("old",32,1000)]:[video("first",1,100)],
            next_params:page2?null:{cursor:12,search_id:"session",search_mode:"experience"},
            pagination_status:page2?"end":"more"};
    };
    const r=await collectPages(args,{rankWindow,limit:"1",output},call);
    assert.equal(r.complete,false);
    const s=await collectPages({operation:"search"},{resume:output,"max-pages":"2","max-points":"15"},call);
    assert.equal(s.complete,true);
    assert.equal(s.charged,14);
    assert.deepEqual(s.records.map(x=>x.id),["later"]);
    assert.deepEqual(s.window,rankWindow);
});
