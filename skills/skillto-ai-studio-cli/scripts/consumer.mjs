import {requestBrowser} from "./device.mjs";
import {publicUUID} from "./collection-alternatives.mjs";

export const consumerTools = new Set([
    "marketplace_search_products", "marketplace_get_product", "marketplace_get_access",
    "marketplace_list_purchases", "marketplace_get_skill_guide", "marketplace_download_skill",
    "ai_assets_list_topics", "ai_assets_search", "ai_assets_get", "ai_assets_list_product_items",
    "ai_assets_get_access", "ai_assets_download", "ai_assets_prepare_import",
]);
const ordinary = new Set([
    "account_get_summary","account_get_usage","billing_get_receipt","billing_get_batch_receipt","billing_quote_batch",
    "capability_list_routes","generation_list_models","generation_quote","generation_get_task","generation_cancel_task",
    "generation_image","generation_audio","generation_text","generation_video",
    "collection_list_capabilities","collection_list_platforms","collection_list_alternatives","collection_quote",
    "collection_execute","collection_batch_execute","collection_get_task","collection_get_result","collection_cancel_task",
]);
export function permitted(name) {
    if (ordinary.has(name) || consumerTools.has(name)) return true;
    // Personal resources, drafts and canvas nodes only. Avoid a generic product/admin prefix fallback.
    return /^(drawing|workflow|asset)_(get|list|create|add|edit|update|move|patch|save|delete|remove|archive|clone|copy|connect|disconnect|validate|prepare|start|cancel|run|quote|upload|begin|append|finish|abort|search|import|export|attach|bind|set|read|download)_(projects?|canvas(?:es)?|nodes?|edges?|connections?|drafts?|runs?|tasks?|models?|node_options|node_types|resources?|assets?|upload|local_file|files?|folders?|groups?|layers?|snapshots?|versions?|history|outputs?|results?|media|templates?|references?)$/.test(name);
}

export function consumerAlias(group,op) {
    return ({
        marketplace:{search:"marketplace_search_products",get:"marketplace_get_product",access:"marketplace_get_access",
            purchases:"marketplace_list_purchases",guide:"marketplace_get_skill_guide",download:"marketplace_download_skill"},
        assets:{list:"ai_assets_search",search:"ai_assets_search",topics:"ai_assets_list_topics",get:"ai_assets_get",
            items:"ai_assets_list_product_items",access:"ai_assets_get_access",download:"ai_assets_download",
            prepare:"ai_assets_prepare_import",import:"ai_assets_prepare_import"},
        skill:{install:"marketplace_download_skill",guide:"marketplace_get_skill_guide",download:"marketplace_download_skill"},
        stcomp:{import:"ai_assets_prepare_import"},
    })[group]?.[op];
}

export function productURL(raw,slug) {
    if (typeof raw!=="string") return null;
    const match=/^https:\/\/www\.skillto\.ai\/s\/([a-zA-Z0-9_-]{1,120})\/?(?:#what-you-get)?$/.exec(raw);
    if (!match || (slug && match[1]!==slug)) return null;
    return "https://www.skillto.ai/s/"+match[1];
}

export function isGranted(value) {
    const access=value?.access ?? value;
    if (!access || access.locked===true || value?.locked===true || access.allowed===false || access.owned===false ||
        access.has_access===false || value?.has_access===false || typeof access!=="object") return false;
    if (access.state) return ["granted","owned","purchased","free","unlocked"].includes(access.state);
    return access.allowed===true || access.has_access===true || access.purchased===true || access.entitled===true ||
        access.owned===true || (access.locked===false && !!access.asset_uuid);
}

// Mirror SkillCardPublicMetadata. Never pass through publisher identifiers or review evidence.
function publicSpecs(row) {
    const view={};
    if (typeof row.public_summary==="string" && row.public_summary) view.public_summary=row.public_summary;
    const source=row.metadata;
    if (!source || typeof source!=="object") return view;
    const fields={};
    for (const key of ["width","height","fps","duration_seconds","rating"])
        if (Number.isFinite(source[key]) && source[key]>=0) fields[key]=source[key];
    for (const key of ["style","aspect_ratio","version","media_slots_summary"])
        if (typeof source[key]==="string") fields[key]=source[key];
    for (const key of ["tags","semantics","themes"])
        if (Array.isArray(source[key])) fields[key]=source[key].filter(text=>typeof text==="string");
    if (typeof source.overlay==="boolean") fields.overlay=source.overlay;
    if (Object.keys(fields).length) view.metadata=fields;
    return view;
}

function addOwnedStComp(card,row) {
    // Preserve frame order only when every URL belongs to this exact delivery.
    const frames=row.keyframe_urls;
    const prefix="https://www.skillto.ai/api/skillto-v2/products/"+card.slug+"/deliverables/"+card.asset_uuid+"/frame-";
    if (Array.isArray(frames) && frames.length>0 && frames.length<=24 &&
        frames.every((url,index)=>url===prefix+index)) card.keyframe_urls=[...frames];

    for (const field of ["media_slots","palette"]) {
        const entries=row.metadata?.[field];
        if (!Array.isArray(entries) || entries.length>32) continue;
        const projected=[];
        for (const entry of entries) {
            if (!entry || typeof entry.key!=="string" || !entry.key) continue;
            const item={key:entry.key};
            if (typeof entry.label==="string") item.label=entry.label;
            if (field==="palette") {
                for (const key of ["usage","default"])
                    if (typeof entry[key]==="string") item[key]=entry[key];
            } else {
                for (const key of ["min","max","min_width","min_height"])
                    if (Number.isSafeInteger(entry[key]) && entry[key]>=0) item[key]=entry[key];
                for (const key of ["types","aspect_ratios"])
                    if (Array.isArray(entry[key])) item[key]=entry[key].filter(value=>typeof value==="string");
            }
            projected.push(item);
        }
        if (projected.length) (card.metadata??={})[field]=projected;
    }
}

function cardView(row,slug) {
    if (slug && !/^[a-zA-Z0-9_-]{1,120}$/.test(slug)) throw Error("无效的商品标识。");
    const library=({red_white_video:"red-white",stcomp_package:"stcomp"})[row.asset_type]??row.library;
    const locked=!isGranted(row);
    const card={...publicSpecs(row),slug,asset_uuid:row.asset_uuid,asset_type:row.asset_type,library,title:row.title,
        cover_url:row.cover_url,serial:row.serial,locked,access:{state:locked?"locked":"owned",
            product_slug:slug,product_url:slug ? "https://www.skillto.ai/s/"+slug : productURL(row.access?.product_url??row.product_url)}};
    if (!locked) Object.assign(card,{prompt:row.prompt,description:row.description});
    if (!locked && row.locked===false && row.asset_type==="stcomp_package" && slug && publicUUID(row.asset_uuid))
        addOwnedStComp(card,row);
    return card;
}

export function productCards(data,slug,{asset_uuid,library,query}={}) {
    if (!/^[a-zA-Z0-9_-]{1,120}$/.test(slug??"") || !Array.isArray(data.items))
        throw Error("需要有效的商品 slug 和卡片目录。");
    const items=[];
    for (const row of data.items) {
        if (asset_uuid && row.asset_uuid!==asset_uuid) continue;
        if (row.product_slug && row.product_slug!==slug) throw Error("卡片商品不匹配。");
        const card=cardView(row,slug);
        if (library && card.library!==library) continue;
        if (query && !String(row.title??"").toLowerCase().includes(query.toLowerCase())) continue;
        items.push(card);
    }
    return {items};
}

export function productView(name,data) {
    const viewCard=row=>cardView(row,row.product_slug??row.access?.product_slug??row.slug);
    if (name==="ai_assets_search") return {items:data.items.map(viewCard),has_more:data.has_more};
    if (["ai_assets_get","ai_assets_get_access"].includes(name)) return viewCard(data);
    if (name==="ai_assets_list_topics") {
        return {items:data.items.map(row=>{
            if (row.source==="official" && row.library==="red-white" &&
                /^sto_[0-9a-f-]{36}$/i.test(row.id) && row.product_url==="https://www.skillto.ai/red-white/topics/"+row.id)
                return {id:row.id,title:row.title,source:row.source,library:row.library,
                    access:row.access,product_url:row.product_url};
            return {id:row.id,title:row.title,slug:row.slug,item_count:row.item_count,
                locked:row.locked!==false,product_url:productURL(row.product_url,row.slug)};
        })};
    }
    const fields=["slug","title","product_type","public_slug","product_uuid","cover_image_url","target_url",
        "state","order_no","currency","charged_cents","revision","event_at","price_currency","list_price_cents",
        "sale_price_cents","has_skill_guide","has_skill_package","subtitle","revision_version"];
    const pick=row=>Object.fromEntries(fields.filter(k=>["string","number","boolean"].includes(typeof row[k]))
        .map(k=>[k,row[k]]));
    if (name==="marketplace_get_product") return pick(data);
    if (["marketplace_search_products","marketplace_list_purchases"].includes(name))
        return {items:data.items.map(pick)};
    return publicView(data);
}

export function publicView(data) {
    if (Array.isArray(data)) return data.map(publicView);
    if (!data || typeof data!=="object") return data;
    // Do not return raw text blocks alongside a filtered structured response.
    const card=data.asset_uuid || data.asset_type || data.product_slug || data.slug || data.product_uuid ||
        data.state==="locked" || data.has_access===false || data.allowed===false;
    if ((card || data.locked===true || data.access) && !isGranted(data)) {
        const view={locked:true};
        for (const k of ["asset_uuid","asset_type","title","name","slug","product_slug","library","serial","category","cover_url","product_uuid"])
            if (typeof data[k]==="string") view[k]=data[k];
        const access=data.access??data;
        const slug=access.product_slug??data.product_slug??data.slug;
        view.access={state:access.state??"locked",reason:access.reason,product_slug:slug,
            product_url:productURL(access.product_url??data.product_url,slug)};
        for (const key of ["items","assets","products","topics","deliverables"]) {
            if (Array.isArray(data[key])) view[key]=data[key].map(publicView);
        }
        return view;
    }
    return Object.fromEntries(Object.entries(data).map(([k,v])=>[k,publicView(v)]));
}

export function businessError(data, args, open=requestBrowser, opened=new Set()) {
    const err=typeof data?.error==="object" && data.error ? data.error : data;
    const code=String(err?.code??err?.error??"").trim().toUpperCase();
    if (!["PURCHASE_REQUIRED","INSUFFICIENT_POINTS","ENTITLEMENT_REVOKED","ASSET_BLOCKED","PRODUCT_UNAVAILABLE"].includes(code))
        return null;
    const action=err.action??data.action;
    const url=code==="PURCHASE_REQUIRED" ? productURL(action?.url,args.slug??err.product_slug) :
        code==="INSUFFICIENT_POINTS" ? "https://www.skillto.ai/pricing#recharge" : null;
    let requested=false;
    if (url && !opened.has(url)) {
        opened.add(url);
        try { requested=!!open(url); } catch { /* The verified URL remains available. */ }
    }
    let message=({
        PURCHASE_REQUIRED:url?"当前账号尚未购买，请在官网商品页完成购买后重新核对权益。":"需要购买，未获得有效的官网商品链接，请重新查询该商品。",
        INSUFFICIENT_POINTS:"积分不足，请在官网充值后重新查询原任务与报价。",
        ENTITLEMENT_REVOKED:"当前权益已失效，已停止交付。",
        ASSET_BLOCKED:"该资产已停止交付。",
        PRODUCT_UNAVAILABLE:"该商品暂不可购买。",
    })[code];
    const points={};
    if (code==="INSUFFICIENT_POINTS") {
        const detail=Array.isArray(err.details) ? err.details.find(row=>
            row?.path==="point" && row.code==="INSUFFICIENT_POINTS") : undefined;
        const fields={required:detail?.expected,available:detail?.actual};
        for (const [key,label] of [["required","所需"],["available","可用"],["shortfall","缺口"]]) {
            const value=err[key]??err[key+"_points"]??data[key]??data[key+"_points"]??fields[key];
            if (Number.isSafeInteger(value)) {
                points[key]=value;
                message+=" "+label+" "+value+" 积分。";
            }
        }
    }
    if (requested) message+=" 已请求系统打开官网页面。";
    const error={code,message,...points,...(url?{action:{url},browser_open_requested:requested}:{})};
    for (const key of ["required","available","shortfall","required_points","available_points","shortfall_points"]) {
        if(Number.isSafeInteger(err[key])) error[key]=err[key];
    }
    const result={error};
    for (const k of ["point","reference_amount","task_id","batch_uuid","settlement_status","idempotency_key"]) {
        if ((data[k]??err[k])!=null) result[k]=data[k]??err[k];
    }
    return result;
}

export function billingText(data, final=false) {
    const point=data.point??{};
    const ref=data.reference_amount??point.reference_amount??{};
    const value=x=>Number.isSafeInteger(x)?x+" 积分":"未知";
    const cash=x=>/^[A-Z]{3}$/.test(ref.currency) && /^(0|[1-9]\d*)(\.\d+)?$/.test(String(x))
        ? ref.currency+" "+x:"未知";
    const parts=["预计消耗 "+value(point.estimated),"预扣 "+value(point.reserved),"预扣约 "+cash(ref.reserved),
        "可用余额 "+value(point.available_before),"预扣后 "+value(point.available_after_reserve)];
    if (data.expires_at!=null && !final) parts.push("报价有效期至 "+data.expires_at);
    if (final) {
        parts.push("实际消耗 "+value(point.actual_consumed),"实际扣除 "+value(point.charged),
            "实扣约 "+cash(ref.charged),"退回 "+value(point.refunded),"补扣 "+value(point.additional_charged),
            "结算后 "+value(point.available_after));
        if (data.settlement_status) parts.push("结算状态 "+data.settlement_status);
        if (point.undercharged!=null || data.settlement_status==="undercharged")
            parts.push("欠扣 "+value(point.undercharged));
        if (!Number.isSafeInteger(point.charged) || ["awaiting_cost","pending","unsettled"].includes(data.settlement_status))
            parts.push("待结算，请查询原任务");
    }
    return parts.join(" · ");
}
