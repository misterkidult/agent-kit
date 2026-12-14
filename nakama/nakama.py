"""Validate and summarize Nakama JSON work orders using only the standard library."""

import argparse
import json
from pathlib import Path
import sys


STATUSES = ("待指派", "待做", "在做", "待驗收", "等人", "完成")
DOORS = ("", "對外", "不可逆", "花錢", "缺資訊")
SEATS = ("", "manager", "crew")
REQUIRED = ("title", "owner", "done_when", "status", "next_step", "return_to")


def validate(orders):
    """Return validated orders, or raise ValueError with an actionable message."""
    if not isinstance(orders, list) or not orders:
        raise ValueError("工作單必須是非空 JSON 陣列。")
    for index, order in enumerate(orders, start=1):
        if not isinstance(order, dict):
            raise ValueError(f"第 {index} 張工作單必須是 JSON 物件。")
        for field in REQUIRED:
            value = order.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"第 {index} 張工作單的 {field} 必須是非空文字。")
        if order["status"] not in STATUSES:
            raise ValueError(f"第 {index} 張工作單的 status 不在支援的狀態中。")
        result = order.get("result", "")
        if not isinstance(result, str):
            raise ValueError(f"第 {index} 張工作單的 result 必須是文字。")
        if order["status"] in ("待驗收", "完成") and not result.strip():
            raise ValueError(f"第 {index} 張工作單待驗收或完成時必須提供 result。")
        door = order.get("door", "")
        if not isinstance(door, str) or door not in DOORS:
            raise ValueError(f"第 {index} 張工作單的 door 不在支援的決定類型中。")
        seat = order.get("seat", "")
        if not isinstance(seat, str) or seat not in SEATS:
            raise ValueError(f"第 {index} 張工作單的 seat 不在支援的位子類型中（留空、manager 或 crew）。")
    return orders


def main(argv=None):
    parser = argparse.ArgumentParser(description="驗證並列出 Nakama JSON 工作單狀態。")
    parser.add_argument("file", type=Path, help="JSON 工作單檔案")
    args = parser.parse_args(argv)
    try:
        orders = validate(json.loads(args.file.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        print(f"Nakama：{error}", file=sys.stderr)
        return 1

    print(f"Nakama：{len(orders)} 張工作單，格式驗證通過。")
    for status in STATUSES:
        count = sum(order["status"] == status for order in orders)
        if count:
            print(f"{status}：{count}")
    for order in orders:
        print(f"- {order['title']}｜執行者：{order['owner']}｜交還：{order['return_to']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
