import { rankRecords } from "./douyin-search.mjs";
import { randomUUID } from "node:crypto";
import { readFile, writeFile, rename } from "node:fs/promises";
import { operationOf, publicUUID } from "./collection-alternatives.mjs";
import { publicReceipt } from "./collection-result.mjs";

const settled = page => Number.isSafeInteger(page.charged) && page.charged>=0 &&
    ["settled","released","refunded"].includes(page.settlement_status);
const outstanding = page => page.charged==null || (page.settlement_status && !settled(page));

// Called only on an explicit Agent selection. No retry loop or implicit choice.
async function switchAttempt(state, options, first) {
    const route = options["switch-route"].toLowerCase();
    const previous = state.attempts.at(-1);
    const failed = state.pending;
    if (!publicUUID(route) || state.fixed_route || state.attempts.length>=3 ||
        state.attempts.some(a=>a.route_uuid===route || a.failure?.route_uuid===route) ||
        failed?.route_uuid===route || state.complete || !state.max_points || state.pages.length>=state.max_pages)
        throw Error("固定线路、重复线路、超出尝试次数或缺少剩余预算和页数，不能切换。");
    if (state.pages.some(page=>!settled(page))) throw Error("已有页面结算未核实，先回读回执。");
    if (failed) {
        const line=failed.billing?.items?.find(item=>item.idempotency_key===failed.key);
        if (!failed.task_id || line?.task_id!==failed.task_id || failed.status!=="failed" || !settled(failed) ||
            !["upstream_rejected","upstream_unavailable","route_unavailable","timeout"].includes(failed.error?.code) ||
            failed.error.switchable===false || !(failed.error.switchable===true || failed.error.retryable===true))
            throw Error("未核实终态失败、结算或切换条件，保留原任务。");
    } else if (!first && (state.reason!=="quote_failed" || state.error?.code!=="route_unavailable")) {
        throw Error("仅明确无线路的未提交项可直接切换。");
    }
    const operation=operationOf(state.query);
    const {version,items}=await options.lookup(operation);
    const live=items.find(item=>item.collection_operation===operation && item.status==="live");
    const choice=live?.items.find(item=>item.route_uuid===route && item.selectable===true);
    if (!choice || (first && live.auto_available!==false)) throw Error("未核实原线路不可用或所选备选未开放。");
    if (choice.max_count && state.query.params.count>choice.max_count) throw Error("原请求超过备选线路单页上限。");
    if (state.max_pages-state.pages.length>1 && [false,"none"].includes(choice.pagination))
        throw Error("备选线路不支持分页。");
    previous.failure=failed ?? {status:"not_submitted",error:state.error ?? {code:"route_unavailable"}};
    state.attempts.push({route_uuid:route,catalog_version:version,start_page:state.pages.length});
    state.query.route_uuid=route;
    if (state.query.platform==="douyin" && state.query.operation==="posts") state.query.params.max_cursor="0";
    state.run=randomUUID();
    state.pending=null;
    state.next={};
    state.seen=[];
    state.reason="selected";
    delete state.error;
}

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
        limit:integer(options.limit,null), since:options.rankWindow?.since ?? stamp(options.since), until:options.rankWindow?.until ?? stamp(options.until),
        window:options.rankWindow,
        pages:[], seen:[], records:[], next:{}, pending:null, complete:false,
    };
    if (state.version !== 1 || state.environment !== (options.env || "production") ||
        !["posts","search","comments"].includes(state.query.operation) ||
        (args.operation && args.operation !== state.query.operation) ||
        (state.since != null && state.until != null && state.since > state.until)) throw Error("分页查询或恢复环境不匹配。");
    if (options.route && state.query.route_uuid && state.query.route_uuid!==options.route) throw Error("用户指定的线路不一致。");
    if (options.route) state.query.route_uuid=options.route;
    if (!state.attempts) {
        state.fixed_route=!!state.query.route_uuid;
        state.attempts=[{route_uuid:state.query.route_uuid ?? null,start_page:0}];
    }
    state.max_pages=integer(options["max-pages"],state.max_pages ?? 1);
    state.max_points=integer(options["max-points"],state.max_points);
    if (state.max_pages > 1 && (!state.max_points || !path)) throw Error("多页执行需要 --max-points 和 --output 或 --resume。");
    async function save() {
        if (!path) return;
        const tmp=path+"."+randomUUID()+".tmp";
        await writeFile(tmp,JSON.stringify(state),{flag:"wx",mode:0o600});
        await rename(tmp,path);
    }
    let switching=!!options["switch-route"];
    if (switching && (!path || state.fixed_route || state.attempts.length>=3))
        throw Error("请保留原断点、固定线路和三条线路上限。");
    function applyReceipt(page, receipt) {
        if (receipt.batch_uuid!==page.batch_uuid) throw Error("回执批次不符。");
        const line=receipt.items?.find(item=>item.idempotency_key===page.key);
        if (receipt.items && !line) throw Error("回执与原请求不匹配。");
        if (page.task_id && line?.task_id && line.task_id!==page.task_id) throw Error("任务与回执不匹配。");
        page.billing=publicReceipt(receipt);
        const paid=line?.charged ?? receipt.point?.charged;
        if (Number.isSafeInteger(paid) && paid>=0) page.charged=paid;
        else delete page.charged;
        page.task_id=line?.task_id ?? page.task_id;
        page.settlement_status=receipt.settlement_status==="awaiting_cost" ? "awaiting_cost" :
            line?.settlement_status ?? receipt.settlement_status ?? null;
        page.refunded=line?.refunded ?? null;
    }
    if (options.resume) {
        for (const page of state.pages.filter(page=>outstanding(page) || (switching && !settled(page)))) {
            try {applyReceipt(page,await call({batch_uuid:page.batch_uuid},{receipt:true}));}
            catch (error) {console.error("未能刷新回执，继续保留原预留额。",error.message);}
        }
    }
    if (switching && !state.pending) {
        await switchAttempt(state,options,!options.resume);
        switching=false;
        if (options.resume) await save();
    }
    if (path && !options.resume) await writeFile(path,JSON.stringify(state),{flag:"wx",mode:0o600});
    const byId=new Map(state.records.map(r=>[r.platform+"|"+r.id,r]));
    const stampKnown=r=>Number.isSafeInteger(r.create_time) && r.create_time>0;
    const eligible=r=>(state.since==null && state.until==null) || (stampKnown(r) &&
        (state.since==null || r.create_time>=state.since) && (state.until==null || r.create_time<=state.until));
    const fingerprint=p=>JSON.stringify(Object.entries(p).sort(([a],[b])=>a.localeCompare(b)));
    const history=()=>[...state.pages,...state.attempts.map(a=>a.failure).filter(p=>p?.batch_uuid)];
    const spent=()=>history().reduce((n,p)=>n+(outstanding(p)?Math.max(p.charged??0,p.reserved):p.charged),0);
    const recovering=options.resume && state.pending?.batch_uuid;
    while (!state.complete && state.next && state.pages.length<state.max_pages) {
        const params={...state.query.params,...state.next};
        const mark=fingerprint(params);
        if (state.seen.includes(mark)) {state.reason="repeated_cursor";break;}
        const input={...state.query,params,idempotency_key:state.pending?.key ?? state.run+"-"+state.pages.length};
        if (!state.pending) {
            let quote;
            try {quote=await call(input,{"quote-only":true});}
            catch(error) {
                console.error(error.message);
                state.error=error.diagnostic;
                state.reason="quote_failed";
                break;
            }
            const reserved=quote.point?.reserved;
            if (!quote.batch_uuid || !Number.isSafeInteger(reserved) || !Number.isSafeInteger(quote.point.estimated) || quote.point.estimated<0 || reserved<0 || reserved<quote.point.estimated)
                throw Error("缺少该页的官网预留积分。");
            if (state.max_points && spent()+reserved>state.max_points) {state.reason="budget";break;}
            state.pending={batch_uuid:quote.batch_uuid,key:input.idempotency_key,estimated:quote.point.estimated,reserved};
            state.reason="pending";
            await save();
        }
        if (recovering!==state.pending.batch_uuid && state.max_points && spent()+state.pending.reserved>state.max_points) {state.reason="budget";break;}
        let result;
        try {
            result=await call(input,{batch:state.pending.batch_uuid,recoverOnly:recovering===state.pending.batch_uuid});
            if (state.pending.task_id && result.task_id && state.pending.task_id!==result.task_id)
                throw Error("回读任务不匹配。");
            state.pending.status=result.status ?? "unknown";
            delete state.error;
            for (const field of ["error","trace_id","request_id","route_mode","route_uuid"]) {
                if (result[field]!=null) state.pending[field]=result[field];
                else if (field==="error") delete state.pending.error;
            }
            state.pending.task_id=result.task_id ?? state.pending.task_id;
            const receipt=result.billing ?? await call({batch_uuid:state.pending.batch_uuid},{receipt:true});
            applyReceipt(state.pending,receipt);
        } catch (error) {
            console.error(error.message);
            try {applyReceipt(state.pending,await call({batch_uuid:state.pending.batch_uuid},{receipt:true}));}
            catch { /* Keep the full reservation until an authoritative receipt is available. */ }
            state.reason="check_receipt";
            break;
        }
        if (result.status!=="succeeded" || !Array.isArray(result.records)) {
            state.reason=result.error?.code ?? "check_receipt";
            if (!switching) break;
            await save();
            await switchAttempt(state,options,false);
            switching=false;
            await save();
            continue;
        }
        const before=byId.size;
        state.pages.push({...state.pending,attempt:state.attempts.length,count:result.records.length,received_at:new Date().toISOString()});
        state.pending=null;
        state.seen.push(mark);
        const attempt=state.attempts.at(-1);
        const currentIds=new Set(attempt.ids);
        for (const record of result.records) {
            const id=record.id ?? record.aweme_id ?? record.note_id ?? record.comment_id;
            if (!id) {state.missing_id=true;continue;}
            const platform=record.platform ?? state.query.platform;
            currentIds.add(platform+"|"+id);
            byId.set(platform+"|"+id,{...record,id:String(id),platform});
        }
        attempt.ids=[...currentIds];
        state.pages.at(-1).new_records=byId.size-before;
        state.records=[...byId.values()].sort((a,b)=>(b.create_time??0)-(a.create_time??0));
        const chronological=state.query.platform==="douyin" && state.query.operation==="posts";
        const normal=state.records.filter(r=>!r.is_top && stampKnown(r) &&
            (state.attempts.length===1 || currentIds.has(r.platform+"|"+r.id)));
        state.next=result.next_params ?? (chronological && result.cursor ? {max_cursor:result.cursor} : null);
        if (result.complete===false || (Object.hasOwn(result,"pagination_status") && !["end","more"].includes(result.pagination_status))) {
            state.reason=result.pagination_status ?? "unknown";
            state.next=null;
            break;
        }
        const end=result.pagination_status==="end" || (chronological && result.pagination_status==null && result.cursor===null);
        const enough=chronological && state.limit && normal.filter(eligible).length>=state.limit;
        const covered=chronological && state.since!=null && normal.some(r=>r.create_time<state.since);
        const missing=state.missing_id || ((state.since!=null || state.until!=null || state.limit) && state.records.some(r=>!stampKnown(r)));
        state.complete=!!((end || enough || covered) && !missing);
        state.reason=missing?"missing_fields":end?"end":enough?"limit":covered?"since":state.next?"page_limit":result.pagination_status || "unknown";
        if (end) state.next=null;
        await save();
        if (switching) break; // Recovery found a success. Do not switch or submit another page.
    }
    await save();
    const dated=state.records.filter(stampKnown);
    return {...state,coverage:{unique:state.pages.length?state.records.length:null,newest:dated.at(0)?.create_time??null,
            oldest:dated.at(-1)?.create_time??null,undated:state.records.length-dated.length},
        records:(state.window ? rankRecords(state.records,state.window) : state.records.filter(eligible)).slice(0,state.limit??undefined),
        charged:history().reduce((n,p)=>n+(p.charged??0),0)+(state.pending?.charged??0),
        unsettled_reserved:[...history(),state.pending].reduce((n,p)=>n+(p && outstanding(p)?p.reserved:0),0)};
}
