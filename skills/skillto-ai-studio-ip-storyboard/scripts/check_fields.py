"""Check local STASS storyboard write arguments or a full table_query result."""
import argparse
import json
from pathlib import Path


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"重复键 {key}")
        result[key] = value
    return result


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)


SCHEMA = load(Path(__file__).resolve().parents[1] / "references" / "fields.json")
KEYS = {field["name"] for field in SCHEMA}


def check_schema(fields):
    if len(KEYS) != 13 or len(SCHEMA) != 13 or fields != SCHEMA:
        raise ValueError("字段定义必须与 fields.json 的 13 列及顺序完全一致")


def check_keys(fields, *, complete):
    if not isinstance(fields, dict):
        raise ValueError("行字段必须是对象")
    extra = sorted(fields.keys() - KEYS)
    missing = sorted(KEYS - fields.keys()) if complete else []
    if extra or missing:
        raise ValueError(f"多余字段 {extra}，缺少字段 {missing}")
    if (complete or "shot" in fields) and not (isinstance(fields["shot"], str) and fields["shot"].strip()):
        raise ValueError("镜号不能为空")


def check_write(args):
    if not args.get("tableId"):
        raise ValueError("缺少 tableId")
    if "action" not in args and isinstance(args.get("fields"), list):
        check_schema(args["fields"])
        return
    fields = args["fields"]
    if args.get("action") == "create":
        check_keys(fields, complete=True)
    elif args.get("action") == "update":
        check_keys(fields, complete=False)
        if not args.get("rowId") or fields.keys() != args["expectedFields"].keys():
            raise ValueError("更新需含 rowId，expectedFields 要与变更字段同键")
    else:
        raise ValueError("仅支持完整定义、create 和 update 参数")


def check_result(result, before=None):
    check_schema(result["table"]["fields"])
    previous = {}
    if before is not None:
        if before["table"]["id"] != result["table"]["id"]:
            raise ValueError("前后表 ID 不一致")
        previous = {row["id"]: row["fields"] for row in before["rows"]}
    if len(result["rows"]) != result["count"]:
        raise ValueError("回读行数不匹配")
    preserved = set()
    for row in result["rows"]:
        old = previous.get(row["id"])
        fields = row["fields"]
        if old is None:
            check_keys(fields, complete=True)
            continue
        # STASS merges patches. Legacy keys may remain, but must never be written back.
        legacy = {key: value for key, value in old.items() if key not in KEYS}
        if legacy != {key: value for key, value in fields.items() if key not in KEYS}:
            raise ValueError(f'{row["id"]} 的历史字段发生变化')
        preserved.update(legacy)
        if "shot" not in fields or old.keys() - fields.keys():
            raise ValueError(f'{row["id"]} 缺少镜号或丢失原有字段')
        check_keys({k: v for k, v in fields.items() if k in KEYS}, complete=False)
    return preserved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["write", "read"])
    parser.add_argument("file")
    parser.add_argument("--before", help="同表写入前 table_query 的完整结果，仅用于存量行")
    args = parser.parse_args()
    try:
        check_schema(SCHEMA)
        data = load(args.file)
        if args.mode == "write":
            batch = data if isinstance(data, list) else [data]
            if not batch or args.before:
                raise ValueError("写入需提供非空参数，不能使用 --before")
            for item in batch:
                check_write(item)
            print(f"13 列写入检查通过，共 {len(batch)} 项")
        else:
            legacy = check_result(data, load(args.before) if args.before else None)
            print(f'13 列定义，{data["count"]} 行，未改动的历史键 {len(legacy)} 个')
    except (KeyError, TypeError, AttributeError, ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
