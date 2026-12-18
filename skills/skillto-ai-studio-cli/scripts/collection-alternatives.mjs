import {readFile} from "node:fs/promises";

export const alternativesTool = {
    name: "collection_list_alternatives",
    description: "按 Studio 评审顺序查询匿名采集线路和当前可用性。只读，不报价、不提交。",
    annotations: {readOnlyHint:true, destructiveHint:false, idempotentHint:true, openWorldHint:true},
    inputSchema: {type:"object", additionalProperties:false, properties:{
        filter:{type:"string", description:"平台或完整操作名，如 douyin 或 douyin.posts"},
    }},
};

export const publicUUID = value => typeof value === "string" &&
    /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value);
const operationName = /^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){1,2}$/;
const flag = value => typeof value === "boolean" ? value : null;
export const operationOf = ({platform,surface,operation}) => [platform,surface,operation].filter(Boolean).join(".");

async function loadCatalog() {
    const file = new URL("../references/collection-alternatives.json", import.meta.url);
    const catalog = JSON.parse(await readFile(file,"utf8"));
    const names = new Set();
    if (!Number.isSafeInteger(catalog.version) || catalog.version < 1 || !Array.isArray(catalog.operations))
        throw Error("采集备选目录版本无效。");
    for (const {collection_operation:name, routes} of catalog.operations) {
        if (!operationName.test(name) || names.has(name) || !Array.isArray(routes) ||
            !routes.every(publicUUID) || new Set(routes.map(id=>id.toLowerCase())).size !== routes.length)
            throw Error("采集备选目录存在无效或重复条目。");
        names.add(name);
    }
    return catalog;
}

// Build a new public projection. Never copy free-form upstream labels or diagnostics.
export function routeView(data, routes, status = "live") {
    const live = status === "live" && Array.isArray(data?.items);
    const rows = live ? data.items.filter(row=>publicUUID(row?.route_uuid)) : [];
    const ids = routes ?? [...new Set(rows.map(row=>row.route_uuid.toLowerCase()))];
    const items = ids.map((id,index)=>{
        const route_uuid = id.toLowerCase();
        const matches = rows.filter(row=>row.route_uuid.toLowerCase()===route_uuid);
        const row = matches.length === 1 ? matches[0] : null;
        const available = live && !matches.length ? false : flag(row?.available);
        const pagination = row?.pagination;
        return {
            route_uuid, label:"线路 " + (index+1), available,
            ...(routes ? {selectable:available === true} : {}),
            pagination: ["cursor","offset","page","none","next_params","max_cursor"].includes(pagination)
                ? pagination : flag(pagination),
            supports_latest:flag(row?.supports_latest),
            max_count:Number.isSafeInteger(row?.max_count) && row.max_count>0 ? row.max_count : null,
        };
    });
    return {default:"auto", auto_available:live ? flag(data.auto_available) : null, items};
}

export async function listAlternatives(args, read) {
    const {filter=""} = args;
    if (Object.keys(args).some(k=>k!=="filter") || typeof filter!=="string" ||
        !/^(?:[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){0,2})?$/i.test(filter.trim()))
        throw Error("仅接受平台或完整操作名 filter。");
    const match = filter.trim().toLowerCase();
    const {version,operations} = await loadCatalog();
    if (operationName.test(match) && !operations.some(op=>op.collection_operation===match))
        operations.push({collection_operation:match,routes:[]});
    const selected = operations.filter(({collection_operation:name})=>
        !match || name===match || name.startsWith(match+"."));
    const caps = selected.length ? await read("collection_list_capabilities",{}) : null;
    const allowed = Array.isArray(caps?.items) ? new Set(caps.items.filter(Boolean).map(operationOf)) : null;
    const items = [];
    for (const {collection_operation,routes} of selected) {
        const denied = allowed && !allowed.has(collection_operation);
        const data = allowed && !denied ? await read("capability_list_routes",{collection_operation}) : null;
        const status = denied ? "unauthorized" : Array.isArray(data?.items) ? "live" : "unknown";
        items.push({collection_operation,status,...routeView(data,denied ? [] : routes,status)});
    }
    return {version,items};
}
