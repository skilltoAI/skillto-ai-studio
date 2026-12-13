// Never forward raw provider errors, even when recovering an older batch.
const reasons = {
    route_unavailable: ["当前没有可用的采集线路。", true, "稍后检查自动线路可用性，已有批次先查回执。"],
    upstream_rejected: ["已选路，上游拒绝了本次采集。", false, "核对原回执和采集参数，持续失败时提供任务编号。"],
    upstream_unavailable: ["上游暂时不可用。", true],
    timeout: ["采集超时。", true],
    rate_limited: ["采集请求受到限流。", true],
    collection_interrupted: ["采集中断，结果待核对。", false],
    collection_failed: ["官网未返回可公开的具体失败原因。", false],
};

export function diagnostic(error, fallback = "collection_failed") {
    let code = Object.hasOwn(reasons, error?.code) ? error.code : fallback;
    const text = error?.message ?? (typeof error === "string" ? error : "");
    if (/^no enabled published (backend route supports|BMS route has)|^compatible backend model route is temporarily unavailable/.test(text)) code = "route_unavailable";
    if (/^collection interrupted;/.test(text)) code = "collection_interrupted";
    const [message, retryable, suggestion = "核对原批次回执，保留覆盖缺口，不要重复提交。"] = reasons[code];
    const result = {code, message, retryable, suggestion};
    for (const field of ["request_id", "operation_uuid", "trace_id"]) {
        if (typeof error?.[field] === "string" && /^[a-zA-Z0-9_-]{1,128}$/.test(error[field])) result[field] = error[field];
    }
    return result;
}

export function collectionResponse(data, isError = false) {
    return {structuredContent:data, content:[{type:"text",text:JSON.stringify(data)}], ...(isError ? {isError:true} : {})};
}

export function collectionRow(data, line = {}, failure) {
    const status = data?.status ?? line.status ?? (line.settlement_status === "not_submitted" ? "not_submitted" : "unknown");
    const row = {status};
    for (const field of ["task_id","trace_id","request_id","batch_uuid","route_uuid","route_mode","idempotency_key","settlement_status"]) {
        const value = data?.[field] ?? line[field];
        if (value != null) row[field] = value;
    }
    if (data?.billing) row.billing = data.billing;
    if (status === "succeeded" && Array.isArray(data?.records)) {
        for (const field of ["records","cursor","next_params","pagination_status","search_mode"]) {
            if (Object.hasOwn(data,field)) row[field] = data[field];
        }
        if (data.complete === false || ["unknown","repeated_cursor"].includes(row.pagination_status) ||
            (line.model === "douyin.posts" && Object.hasOwn(data,"pagination_status") && data.pagination_status == null)) row.complete = false;
        return row;
    }
    row.complete = false;
    row.records = null;
    const error = data?.error ?? line.error ?? failure;
    if (error || ["failed","unknown","succeeded"].includes(status)) {
        row.error = diagnostic(error, status === "failed" ? "collection_failed" : "collection_interrupted");
    }
    return row;
}

// Recovery is read-only, including mixed batches and expired quotes.
export async function reconcileCollection({entries, batch, billing, result, readTask, multiple, failure}) {
    const rows = [];
    for (const [index, item] of entries.entries()) {
        const key = item.idempotency_key;
        const line = billing?.items?.find(x => x.idempotency_key === key);
        let data = multiple ? result?.items?.find(x => x.idempotency_key === key) : result;
        if (!data && multiple && !result?.items?.[index]?.idempotency_key) data = result?.items?.[index];
        if (line?.task_id && ((!data || data.status === "unknown") || (data.task_id && data.task_id !== line.task_id))) {
            data = await readTask(line.task_id);
        }
        const row = collectionRow(data, line, line?.settlement_status === "not_submitted" && multiple ? undefined : failure);
        row.batch_uuid = batch;
        row.idempotency_key = key;
        row.route_mode = line?.route_uuid || item.route_uuid ? "pinned" : "auto";
        if (item.route_uuid) row.route_uuid = item.route_uuid;
        rows.push(row);
    }
    const incomplete = rows.some(row => row.complete === false);
    const output = multiple ? {items:rows, batch_uuid:batch} : rows[0];
    if (incomplete) output.complete = false;
    output.billing = billing ?? result?.billing ?? null;
    if (failure && incomplete) output.error ??= diagnostic(failure, "collection_interrupted");
    return collectionResponse(output, incomplete);
}
