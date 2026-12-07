import { randomUUID } from "node:crypto";
import { readFile, writeFile, rename } from "node:fs/promises";

function integer(v, fallback) {
    if (v === undefined) return fallback;
    if (!/^\d+$/.test(v) || !Number.isSafeInteger(+v) || +v < 1) throw Error("分页上限必须为正整数。");
    return +v;
}

function stamp(v) {
    if (v == null) return null;
    const n = /^\d+$/.test(v) ? Number(v) : Math.floor(Date.parse(v)/1000);
    if (!Number.isSafeInteger(n) || n < 0 || n > 9999999999) throw Error("时间请使用 Unix 秒或 ISO 日期。");
    return n;
}

export async function collectPages(args, options, call) {
    if (options.batch || args.batch_uuid || args.items || options["quote-only"]) throw Error("单页报价、指定批次或批量调用请单独执行。");
    const path = options.resume || options.output;
    if (options.resume && (options.output || options.route || options["args-file"] || options["args-json"] ||
        options.limit || options.since || options.until)) throw Error("续采沿用原查询和输出文件。");
    const state = options.resume ? JSON.parse(await readFile(path,"utf8")) : {
        version:1, environment:options.env || "production", run:randomUUID(), query:{...args,params:args.params ?? {}},
        limit:integer(options.limit,null), since:stamp(options.since), until:stamp(options.until),
        pages:[], seen:[], records:[], next:{}, pending:null, complete:false,
    };
    if (state.version !== 1 || state.environment !== (options.env || "production") ||
        !["posts","search","comments"].includes(state.query.operation) ||
        (args.operation && args.operation !== state.query.operation) ||
        (state.since != null && state.until != null && state.since > state.until)) throw Error("分页查询或恢复环境不匹配。");
    if (options.route) state.query.route_uuid=options.route;
    state.max_pages=integer(options["max-pages"],state.max_pages ?? 1);
    state.max_points=integer(options["max-points"],state.max_points);
    if (state.max_pages > 1 && (!state.max_points || !path)) throw Error("多页执行需要 --max-points 和 --output 或 --resume。");
    async function save() {
        if (!path) return;
        const tmp=path+"."+randomUUID()+".tmp";
        await writeFile(tmp,JSON.stringify(state),{flag:"wx",mode:0o600});
        await rename(tmp,path);
    }
    if (path && !options.resume) await writeFile(path,JSON.stringify(state),{flag:"wx",mode:0o600});
    const byId=new Map(state.records.map(r=>[r.platform+"|"+r.id,r]));
    const stampKnown=r=>Number.isSafeInteger(r.create_time) && r.create_time>0;
    const eligible=r=>(state.since==null && state.until==null) || (stampKnown(r) &&
        (state.since==null || r.create_time>=state.since) && (state.until==null || r.create_time<=state.until));
    const fingerprint=p=>JSON.stringify(Object.entries(p).sort(([a],[b])=>a.localeCompare(b)));
    const spent=()=>state.pages.reduce((n,p)=>n+(p.charged ?? p.reserved),0);
    while (!state.complete && state.next && state.pages.length<state.max_pages) {
        const params={...state.query.params,...state.next};
        const mark=fingerprint(params);
        if (state.seen.includes(mark)) {state.reason="repeated_cursor";break;}
        const input={...state.query,params,idempotency_key:state.pending?.key ?? state.run+"-"+state.pages.length};
        if (!state.pending) {
            const quote=await call(input,{"quote-only":true});
            const reserved=quote.point?.reserved;
            if (!quote.batch_uuid || !Number.isSafeInteger(reserved) || reserved<0 || reserved<quote.point.estimated)
                throw Error("缺少该页的官网预留积分。");
            if (state.max_points && spent()+reserved>state.max_points) {state.reason="budget";break;}
            state.pending={batch_uuid:quote.batch_uuid,key:input.idempotency_key,estimated:quote.point.estimated,reserved};
            state.reason="pending";
            await save();
        }
        if (state.max_points && spent()+state.pending.reserved>state.max_points) {state.reason="budget";break;}
        let result;
        try {
            result=await call(input,{batch:state.pending.batch_uuid});
            const receipt=result.billing ?? await call({batch_uuid:state.pending.batch_uuid},{receipt:true});
            if (receipt.batch_uuid!==state.pending.batch_uuid) throw Error("回执批次不符。");
            state.pending.charged=receipt.point?.charged ?? null;
            state.pending.task_id=result.task_id;
            state.pending.settlement_status=receipt.settlement_status ?? null;
        } catch (error) {
            console.error(error.message);
            state.reason="check_receipt";
            break;
        }
        if (result.status!=="succeeded" || !Array.isArray(result.records)) {state.reason="check_receipt";break;}
        state.pages.push({...state.pending,count:result.records.length});
        state.pending=null;
        state.seen.push(mark);
        for (const record of result.records) {
            const id=record.id ?? record.aweme_id ?? record.note_id ?? record.comment_id;
            if (!id) {state.missing_id=true;continue;}
            const platform=record.platform ?? state.query.platform;
            byId.set(platform+"|"+id,{...record,id:String(id),platform});
        }
        state.records=[...byId.values()].sort((a,b)=>(b.create_time??0)-(a.create_time??0));
        const chronological=state.query.platform==="douyin" && state.query.operation==="posts";
        const normal=state.records.filter(r=>!r.is_top && stampKnown(r));
        state.next=result.next_params ?? (chronological && result.cursor ? {max_cursor:result.cursor} : null);
        const end=result.pagination_status==="end" || (chronological && result.pagination_status==null && result.cursor===null);
        const enough=chronological && state.limit && normal.filter(eligible).length>=state.limit;
        const covered=chronological && state.since!=null && normal.some(r=>r.create_time<state.since);
        const missing=state.missing_id || ((state.since!=null || state.until!=null || state.limit) && state.records.some(r=>!stampKnown(r)));
        state.complete=!!((end || enough || covered) && !missing);
        state.reason=missing?"missing_fields":end?"end":enough?"limit":covered?"since":state.next?"page_limit":result.pagination_status || "unknown";
        if (end) state.next=null;
        await save();
    }
    await save();
    return {...state,records:state.records.filter(eligible).slice(0,state.limit??undefined),
        charged:state.pages.reduce((n,p)=>n+(p.charged??0),0)+(state.pending?.charged??0),
        unsettled_reserved:[...state.pages,state.pending].reduce((n,p)=>n+(p && p.charged==null?p.reserved:0),0)};
}
