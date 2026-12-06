"""Normalize a single authorized Douyin capture without network or upload.

Local normalization adapted from the SkillTo AI Creator Douyin client.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
import uuid

SCHEMA = "douyin-v2"
UUID_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "skillto.ai/douyin-import")


def stable_uuid(*parts: object) -> str:
    return str(uuid.uuid5(UUID_NAMESPACE, "|".join(str(part) for part in parts)))


def rate(value: object) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number / 100 if number > 1 else number


def read_json(path: Path, default):
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_display_text(value: object) -> str:
    text = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    return re.sub(r"\s+", " ", text)


def parse_srt_time(value: str) -> float:
    value = value.strip().replace(",", ".")
    match = re.fullmatch(r"(\d+):(\d+):(\d+)\.(\d+)", value)
    if not match:
        return 0.0
    hours, minutes, seconds, millis = (int(match.group(i)) for i in range(1, 5))
    return hours * 3600 + minutes * 60 + seconds + millis / 1000


def parse_srt_blocks(text: str) -> list[tuple[float, float, str]]:
    blocks: list[tuple[float, float, str]] = []
    for raw_block in re.split(r"\r?\n\r?\n+", text.strip()):
        lines = [line.strip() for line in raw_block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        time_line = lines[1] if "-->" in lines[1] else lines[0]
        if "-->" not in time_line:
            continue
        match = re.search(r"(.+?)\s*-->\s*(.+)", time_line)
        if not match:
            continue
        start = parse_srt_time(match.group(1))
        end = parse_srt_time(match.group(2))
        body_lines = lines[2:] if time_line == lines[1] else lines[1:]
        body = normalize_display_text(" ".join(body_lines))
        if body:
            blocks.append((start, end, body))
    return blocks


def transcript_rows_from_srt(path: Path, source: str) -> list[dict]:
    rows: list[dict] = []
    content = path.read_text(encoding="utf-8-sig").strip()
    if not content:
        return rows
    for index, (start_s, end_s, text) in enumerate(parse_srt_blocks(content), 1):
        rows.append(
            {
                "source": source,
                "line_index": index,
                "start_s": start_s,
                "end_s": end_s,
                "text": text,
            }
        )
    return rows


def collect_transcript_mutations(source_root: Path, account_uuid: str, video_uuid_by_source: dict[str, str], collected_at: int) -> list[dict]:
    transcripts_root = source_root / "transcripts"
    mutations: list[dict] = []
    for path in sorted(transcripts_root.glob("*.srt")):
        source_video_id = path.stem.strip()
        video_uuid = video_uuid_by_source.get(source_video_id)
        if not video_uuid:
            continue
        for row in transcript_rows_from_srt(path, "asr_srt"):
            entity_uuid = stable_uuid("transcript", account_uuid, source_video_id, row["source"], row["line_index"])
            mutations.append(
                {
                    "mutation_uuid": stable_uuid("mutation", "transcript_line", entity_uuid, "upsert"),
                    "entity_uuid": entity_uuid,
                    "entity_type": "transcript_line",
                    "operation": "upsert",
                    "row_version": 1,
                    "occurred_at": collected_at,
                    "payload": {
                        "video_uuid": video_uuid,
                        "source": row["source"],
                        "line_index": int(row["line_index"]),
                        "start_s": row["start_s"],
                        "end_s": row["end_s"],
                        "text": row["text"],
                    },
                }
            )
    return mutations


def extract_works(source_root: Path):
    works_path = source_root / "api-capture" / "works_list_xhr.json"
    detail_path = source_root / "api-capture" / "work_detail_xhr.json"
    all_item_mget_path = source_root / "api-capture" / "all_item_mget.json"
    trend_path = source_root / "api-capture" / "all_metric_trends.json"
    curve_path = source_root / "api-capture" / "all_diagnostic_curves.json"

    works = read_json(works_path, [])
    detail = read_json(detail_path, [])
    detail += read_json(all_item_mget_path, [])
    trends = read_json(trend_path, [])
    curves = read_json(curve_path, [])

    payload_candidates = [
        row["body"]
        for row in works
        if isinstance(row, dict) and isinstance(row.get("body"), dict)
        and "/janus/douyin/creator/pc/work_list" in row.get("url", "")
    ]
    if not payload_candidates:
        raise RuntimeError(f"no work_list payload found in {works_path}")

    detail_items: dict[str, dict] = {}
    for row in detail:
        if not isinstance(row, dict):
            continue
        body = row.get("body") or {}
        for item in body.get("items", []) if isinstance(body, dict) else []:
            if isinstance(item, dict) and item.get("id"):
                detail_items[str(item["id"])] = item

    return [work for page in payload_candidates for work in page.get("aweme_list", [])], detail_items, trends, curves


def pick_cover_url(work: dict, detail_item: dict) -> str:
    candidates = [
        (detail_item.get("cover") if isinstance(detail_item, dict) else None),
        work.get("cover"),
        work.get("Cover"),
        (detail_item.get("origin_cover") if isinstance(detail_item, dict) else None),
    ]
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        urls = candidate.get("url_list") or []
        for url in urls:
            if isinstance(url, str) and url.strip():
                return url.strip()
    return ""


def pick_title(work: dict, detail_item: dict) -> str:
    candidates = [
        detail_item.get("description") if isinstance(detail_item, dict) else None,
        detail_item.get("title") if isinstance(detail_item, dict) else None,
        work.get("item_title"),
        work.get("desc"),
        work.get("description"),
    ]
    for candidate in candidates:
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip().replace("\n", " ")[:200]
    return "未命名作品"


def epoch_seconds(value: object) -> int:
    if value is None:
        return 0
    try:
        number = float(value)
        return int(number / 1000 if number > 10_000_000_000 else number)
    except (TypeError, ValueError):
        text = str(value).strip()
        if not text:
            return 0
        try:
            return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())
        except ValueError:
            return 0


def build_sqlite_batch(source_root: Path, account_uuid: str, douyin_account_id: str):
    """Build the full UUID-keyed batch from the source project's SQLite store."""
    db_path = source_root / "short_video_data.sqlite3"
    uri = db_path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        videos = conn.execute("select * from video where deleted_at is null order by published_at desc").fetchall()
        snapshots = conn.execute("select * from video_metric_snapshot where deleted_at is null").fetchall()
        curves = conn.execute("select * from curve").fetchall()
        curve_points = conn.execute("select * from curve_point").fetchall()
        trends = conn.execute("select * from metric_trend").fetchall()
        trend_points = conn.execute("select * from metric_trend_point").fetchall()
        transcript_lines = conn.execute("select * from video_transcript_line").fetchall()
    finally:
        conn.close()

    batch_uuid = stable_uuid("batch", source_root.as_posix(), douyin_account_id)
    device_uuid = stable_uuid("device", source_root.as_posix(), douyin_account_id)
    mutations: list[dict] = []
    video_rows: list[dict] = []
    video_uuid_by_source = {str(row["video_id"]): stable_uuid("video", account_uuid, row["source_video_id"]) for row in videos}
    curve_points_by_id: dict[str, list[dict]] = {}
    for point in curve_points:
        curve_points_by_id.setdefault(str(point["curve_id"]), []).append({"time_s": int(point["time_s"]), "metric_value": point["metric_value"]})
    trend_points_by_id: dict[str, list[dict]] = {}
    for point in trend_points:
        trend_points_by_id.setdefault(str(point["trend_id"]), []).append({"point_time": point["point_time"], "metric_value": point["metric_value"]})

    for row in videos:
        source_video_id = str(row["source_video_id"] or "").strip()
        if not source_video_id:
            continue
        video_uuid = video_uuid_by_source[str(row["video_id"])]
        cover_url = str(row["cover_url"] or "")
        video_rows.append({"source_video_id": source_video_id, "video_uuid": video_uuid, "cover_url": cover_url, "title": row["title"] or "未命名作品"})
        mutations.append({
            "mutation_uuid": stable_uuid("mutation", "video", video_uuid, "upsert"),
            "entity_uuid": video_uuid, "entity_type": "video", "operation": "upsert", "row_version": int(row["row_version"] or 1), "occurred_at": epoch_seconds(row["updated_at"]),
            "payload": {"video_uuid": video_uuid, "account_uuid": account_uuid, "source_video_id": source_video_id, "title": row["title"] or "未命名作品", "duration_ms": int(row["duration_ms"] or 0), "published_at": epoch_seconds(row["published_at"]), "cover_url": cover_url},
        })

    for row in snapshots:
        video_uuid = video_uuid_by_source.get(str(row["video_id"]))
        if not video_uuid:
            continue
        snapshot_uuid = stable_uuid("snapshot", account_uuid, row["snapshot_id"])
        mutations.append({
            "mutation_uuid": stable_uuid("mutation", "metric_snapshot", snapshot_uuid, "upsert"), "entity_uuid": snapshot_uuid, "entity_type": "metric_snapshot", "operation": "upsert", "row_version": int(row["row_version"] or 1), "occurred_at": epoch_seconds(row["updated_at"]),
            "payload": {"snapshot_uuid": snapshot_uuid, "account_uuid": account_uuid, "video_uuid": video_uuid, "collected_at": epoch_seconds(row["collected_at"]), "granularity": row["granularity"] or "total", "views": row["views"], "bounce_2s_rate": row["bounce_2s_rate"], "completion_rate": row["complete_5s_rate"], "follow_rate": row["follow_rate"], "engagement_rate": row["engagement_rate"], "favorite_rate": row["favorite_rate"], "like_rate": row["like_rate"], "share_rate": row["share_rate"], "comment_rate": row["comment_rate"]},
        })

    for row in curves:
        video_uuid = video_uuid_by_source.get(str(row["video_id"]))
        if not video_uuid:
            continue
        curve_uuid = stable_uuid("curve", account_uuid, row["curve_id"])
        mutations.append({"mutation_uuid": stable_uuid("mutation", "curve", curve_uuid, "upsert"), "entity_uuid": curve_uuid, "entity_type": "curve", "operation": "upsert", "row_version": 1, "occurred_at": epoch_seconds(row["collected_at"]), "payload": {"curve_uuid": curve_uuid, "account_uuid": account_uuid, "video_uuid": video_uuid, "metric_type": row["metric_type"], "collected_at": epoch_seconds(row["collected_at"]), "duration_ms": int(row["duration_ms"] or 0), "points": curve_points_by_id.get(str(row["curve_id"]), [])}})

    for row in trends:
        video_uuid = video_uuid_by_source.get(str(row["video_id"]))
        if not video_uuid:
            continue
        trend_uuid = stable_uuid("trend", account_uuid, row["trend_id"])
        mutations.append({"mutation_uuid": stable_uuid("mutation", "trend", trend_uuid, "upsert"), "entity_uuid": trend_uuid, "entity_type": "trend", "operation": "upsert", "row_version": 1, "occurred_at": epoch_seconds(row["collected_at"]), "payload": {"trend_uuid": trend_uuid, "account_uuid": account_uuid, "video_uuid": video_uuid, "metric_type": row["metric_type"], "collected_at": epoch_seconds(row["collected_at"]), "points": trend_points_by_id.get(str(row["trend_id"]), [])}})

    for row in transcript_lines:
        video_uuid = video_uuid_by_source.get(str(row["video_id"]))
        if not video_uuid:
            continue
        entity_uuid = stable_uuid("transcript", account_uuid, row["video_id"], row["source"], row["line_index"])
        mutations.append({"mutation_uuid": stable_uuid("mutation", "transcript_line", entity_uuid, "upsert"), "entity_uuid": entity_uuid, "entity_type": "transcript_line", "operation": "upsert", "row_version": 1, "occurred_at": epoch_seconds(row["updated_at"]), "payload": {"video_uuid": video_uuid, "source": row["source"], "line_index": int(row["line_index"]), "start_s": row["start_s"], "end_s": row["end_s"], "text": row["text"]}})

    return {"batch_uuid": batch_uuid, "client_device_uuid": device_uuid, "schema_version": SCHEMA, "base_cursor": source_root.name, "mutations": mutations}, video_rows

def first_metric(metrics, *names):
    return next((metrics[name] for name in names if metrics.get(name) is not None), None)


def make_mutation(entity, identity, row_version, collected_at, payload):
    return {
        "mutation_uuid": stable_uuid("mutation", entity, identity, collected_at),
        "entity_uuid": identity,
        "entity_type": entity,
        "operation": "upsert",
        "row_version": row_version,
        "occurred_at": collected_at,
        "payload": payload,
    }


def build_capture_batch(source, account_uuid, account_id, collected_at):
    works, details, _, _ = extract_works(source)
    mutations = []
    video_ids = {}
    for work in works:
        if not isinstance(work, dict):
            continue
        source_id = str(work.get("aweme_id") or work.get("id") or "")
        if not source_id or source_id in video_ids:
            continue
        detail = details.get(source_id, {})
        metrics = detail.get("metrics") or work.get("statistics") or work.get("metrics") or {}
        video_id = stable_uuid("video", account_uuid, source_id)
        video_ids[source_id] = video_id
        mutations.append(make_mutation("video", video_id, 1, collected_at, {
            "video_uuid": video_id,
            "account_uuid": account_uuid,
            "source_video_id": source_id,
            "title": pick_title(work, detail),
            "duration_ms": int(float(work.get("duration") or 0)),
            "published_at": epoch_seconds(work.get("create_time")),
            "cover_url": pick_cover_url(work, detail),
        }))
        snapshot = stable_uuid("snapshot", account_uuid, source_id, collected_at)
        duration = first_metric(metrics, "avg_view_second")
        mutations.append(make_mutation("metric_snapshot", snapshot, 1, collected_at, {
            "snapshot_uuid": snapshot,
            "account_uuid": account_uuid,
            "video_uuid": video_id,
            "collected_at": collected_at,
            "granularity": "total",
            "views": first_metric(metrics, "view_count", "play_count"),
            "average_play_duration_ms": None if duration is None else int(float(duration) * 1000),
            "completion_rate": rate(metrics.get("completion_rate")),
            "bounce_2s_rate": rate(metrics.get("bounce_rate_2s")),
            "like_rate": rate(metrics.get("like_rate")),
            "comment_rate": rate(metrics.get("comment_rate")),
            "share_rate": rate(metrics.get("share_rate")),
            "favorite_rate": rate(metrics.get("favorite_rate")),
            "follow_rate": rate(metrics.get("subscribe_rate")),
            "engagement_rate": rate(metrics.get("engagement_rate")),
        }))
    mutations.extend(collect_transcript_mutations(source, account_uuid, video_ids, collected_at))
    return {
        "batch_uuid": stable_uuid("batch", account_uuid, collected_at),
        "client_device_uuid": stable_uuid("device", account_id),
        "schema_version": SCHEMA,
        "base_cursor": "",
        "mutations": mutations,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--account-id", required=True)
    parser.add_argument("--account-uuid", type=uuid.UUID, required=True)
    parser.add_argument("--collected-at", required=True, help="ISO 8601 with timezone")
    parser.add_argument("--base-cursor", default="")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    when = datetime.fromisoformat(args.collected_at.replace("Z", "+00:00"))
    if when.tzinfo is None:
        parser.error("--collected-at requires a timezone")
    collected_at = int(when.timestamp())
    account_uuid = str(args.account_uuid)
    if (args.source / "short_video_data.sqlite3").is_file():
        batch, _ = build_sqlite_batch(args.source, account_uuid, args.account_id)
        batch["batch_uuid"] = stable_uuid("batch", account_uuid, collected_at)
    else:
        batch = build_capture_batch(args.source, account_uuid, args.account_id, collected_at)
    if not batch["mutations"]:
        parser.error("no works found in the selected capture")
    batch["base_cursor"] = args.base_cursor
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(batch, output, ensure_ascii=False, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
