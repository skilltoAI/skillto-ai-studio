# 自有作品数据映射

提供一个仓库外的私有目录。自有身份须从创作者中心或明确授权的单一账号导出中核验。混合账号的数据应先划分成相互独立的捕获。

- `api-capture/works_list_xhr.json` 为授权账号作品列表。
- `api-capture/all_item_mget.json` 或 `work_detail_xhr.json` 为作品详情。由作品 ID 关联。
- `transcripts/<作品ID>.srt` 为获授权、已准备好的文稿。原始媒体、Cookie、浏览器状态、完整请求留在原环境。
- `short_video_data.sqlite3` 为旧技能的规范化单账号库。读取作品、快照、诊断曲线及点列、趋势及点列和字幕行。若仅提供原始曲线/趋势 JSON，按实际平台字段与时间单位核对后另行整理，脚本直接转换的是规范化 SQLite 曲线与趋势。

```text
python -B <本技能目录>/scripts/normalize_capture.py --source <捕获目录> --account-id <已核对平台ID> --account-uuid <目标账号UUID> --collected-at <UTC采集时间> --output <私有批次JSON>
```

该命令输出 Creator 规范批次。使用明确的原始采集时间重试，保持文件和批次 UUID；不同采集视为不同快照。没有作品或身份来源无法核实，应先排查来源。SQLite 模式原样使用历史采集时间。保留 null 和真实零值，图区分 5 秒指标与完整播放指标。
