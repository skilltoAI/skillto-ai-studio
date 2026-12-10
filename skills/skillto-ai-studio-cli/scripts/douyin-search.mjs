const presets = {
    weekly: { mode: "video_v2", publish: "7", days: 7 },
    monthly: { mode: "experience", publish: "180", days: 30 },
};

// Keep the official quote input independent of the local observation time.
export function configureSearch(args, options, now = Math.floor(Date.now()/1000)) {
    const ranking = options.ranking;
    const requested = options["search-mode"];
    if (ranking === undefined && requested === undefined) return;
    if (args.platform !== "douyin" || args.operation !== "search" || args.surface || args.items || options.resume)
        throw Error("抖音搜索选项仅用于新建 douyin.search 查询。续采直接使用 --resume。");
    if (ranking !== undefined && !Object.hasOwn(presets, ranking)) throw Error("--ranking 仅支持 weekly 或 monthly。");
    const preset = ranking === undefined ? null : presets[ranking];
    const mode = requested ?? preset.mode;
    if (!["video_v2","experience"].includes(mode) || (preset && preset.mode !== mode))
        throw Error("搜索模式不匹配。周榜用 V2，月榜用经验搜索。");
    const params = args.params;
    if (!params || typeof params.keyword !== "string" || !params.keyword.trim() || params.page != null || params.offset != null)
        throw Error("请传 params.keyword，用 cursor、search_id 和 backtrace 续页。");
    const required = {search_mode:mode};
    if (preset) Object.assign(required, {sort_type:"1",publish_time:preset.publish});
    for (const [key,value] of Object.entries(required)) {
        if (Object.hasOwn(params,key) && params[key]!==value) throw Error("搜索选项与 params."+key+" 冲突。");
    }
    Object.assign(params,required);
    if (!preset) return;
    if (options.since!==undefined || options.until!==undefined) throw Error("自定义窗口请用 --search-mode，榜单已固定时间范围。");
    return {ranking, search_mode:mode, since:now-preset.days*86400, until:now};
}

export function rankRecords(records, window) {
    const seen = new Map();
    for (const row of records) {
        const id = row.aweme_id ?? row.id;
        if (id && Number.isSafeInteger(row.create_time) && row.create_time>=window.since && row.create_time<=window.until)
            seen.set(String(id), row);
    }
    return [...seen.values()].sort((a,b) =>
        (b.statistics?.digg_count ?? -1)-(a.statistics?.digg_count ?? -1) || b.create_time-a.create_time);
}
