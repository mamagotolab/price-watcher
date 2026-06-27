#!/usr/bin/env python3
"""price-watcher: 指定したWebページの値（価格・見出しなど）を見張り、変化したら通知する。

使い方:
    python watch.py            # config.yaml を読んで1回チェックする
    python watch.py --quiet    # 変化があったときだけ出力する（cron向け）

定期実行は cron / Windowsのタスクスケジューラ で「1日1回」などで回す想定。
コードは触らず config.yaml だけ編集すれば動く。
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
import time
import urllib.robotparser
from datetime import datetime
from urllib.parse import urlparse

import requests
import yaml
from bs4 import BeautifulSoup

USER_AGENT = "price-watcher/1.0 (+https://github.com/mamagotolab/price-watcher)"
HERE = os.path.dirname(os.path.abspath(__file__))


# --- 純粋ロジック（test_logic.py でテストする部分）-------------------------

def extract_value(html: str, selector: str) -> str | None:
    """HTMLからCSSセレクタで最初の要素のテキストを取り出す。無ければ None。"""
    el = BeautifulSoup(html, "html.parser").select_one(selector)
    return el.get_text(strip=True) if el else None


def load_last_values(csv_path: str) -> dict[str, str]:
    """履歴CSVから「対象名 → 最後に記録した値」を作る。ファイルが無ければ空。"""
    last: dict[str, str] = {}
    if not os.path.exists(csv_path):
        return last
    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            last[row["name"]] = row["value"]
    return last


def detect_change(previous: str | None, current: str | None) -> bool:
    """前回値があり、今回値があり、両者が違うときだけ「変化した」とみなす。

    初回（previous=None）は変化扱いしない。取得失敗（current=None）も変化扱いしない。
    """
    if previous is None or current is None:
        return False
    return previous != current


def build_notification(changes: list[dict]) -> str:
    """変化リストを人が読める通知文にする。changes が空なら空文字。"""
    if not changes:
        return ""
    lines = ["[変化あり] 監視ページに変化がありました"]
    for c in changes:
        lines.append(f"・{c['name']}: {c['previous']} → {c['current']}")
        lines.append(f"  {c['url']}")
    return "\n".join(lines)


# --- 外部I/O（ネットワーク・ファイル）--------------------------------------

def is_allowed(url: str, respect_robots: bool) -> bool:
    """robots.txt を確認し、このUAでの取得が許可されているか返す。

    respect_robots=False なら常に True。robots.txt が読めないときは安全側で許可。
    """
    if not respect_robots:
        return True
    parts = urlparse(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)
    try:
        rp.read()
    except Exception:
        return True
    return rp.can_fetch(USER_AGENT, url)


def fetch(url: str, timeout: int = 15) -> str:
    """ページのHTMLを取得する。"""
    res = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    res.raise_for_status()
    # requestsはcharset未指定のtext応答をISO-8859-1と誤推測し「£」等が文字化けする（RFC2616既定）。
    # その誤推測のときだけ実バイト列からの推定に切り替える。
    # （Shift_JIS等を正しく宣言している日本語サイトはそのまま尊重する）
    if (res.encoding or "").lower() in ("iso-8859-1", "ascii"):
        res.encoding = res.apparent_encoding or res.encoding
    return res.text


def append_history(csv_path: str, rows: list[dict]) -> None:
    """取得結果を履歴CSVに追記する（無ければヘッダーごと作成）。"""
    is_new = not os.path.exists(csv_path)
    with open(csv_path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["timestamp", "name", "url", "value", "changed"])
        if is_new:
            writer.writeheader()
        writer.writerows(rows)


def send_webhook(webhook_url: str, text: str) -> None:
    """Slack / Discord 互換の Incoming Webhook にテキストを送る。"""
    requests.post(webhook_url, json={"text": text, "content": text}, timeout=15)


# --- 実行 ------------------------------------------------------------------

def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def run(config: dict, quiet: bool = False) -> list[dict]:
    history_csv = os.path.join(HERE, config.get("history_csv", "history.csv"))
    last_values = load_last_values(history_csv)
    interval = float(config.get("interval_seconds", 2))
    respect_robots = bool(config.get("respect_robots", True))

    rows, changes = [], []
    targets = config.get("targets", [])
    for i, target in enumerate(targets):
        name, url, selector = target["name"], target["url"], target["selector"]

        if not is_allowed(url, respect_robots):
            print(f"[skip] robots.txt が取得を許可していません: {url}")
            continue

        try:
            value = extract_value(fetch(url), selector)
        except Exception as e:  # 1件失敗しても他は続ける
            print(f"[error] {name}: {e}")
            continue

        if value is None:
            print(f"[warn] セレクタに一致する要素がありません: {name} ({selector})")
            continue

        previous = last_values.get(name)
        changed = detect_change(previous, value)
        if changed:
            changes.append({"name": name, "url": url, "previous": previous, "current": value})

        rows.append({
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "name": name, "url": url, "value": value, "changed": changed,
        })
        if not quiet:
            print(f"{'[変化]' if changed else '  -  '} {name}: {value}" + (f"（前回: {previous}）" if changed else ""))

        if i < len(targets) - 1:
            time.sleep(interval)  # サーバに優しく

    if rows:
        append_history(history_csv, rows)

    message = build_notification(changes)
    if message:
        webhook = (config.get("notify") or {}).get("webhook_url", "")
        if webhook:
            try:
                send_webhook(webhook, message)
            except Exception as e:
                print(f"[error] 通知の送信に失敗: {e}")
        if quiet:  # quietでも変化だけは出す
            print(message)

    return changes


def main() -> int:
    parser = argparse.ArgumentParser(description="指定したWebページの値を見張って変化を通知する")
    parser.add_argument("--config", default=os.path.join(HERE, "config.yaml"))
    parser.add_argument("--quiet", action="store_true", help="変化があったときだけ出力する")
    args = parser.parse_args()

    if not os.path.exists(args.config):
        print(f"設定ファイルが見つかりません: {args.config}")
        return 1

    run(load_config(args.config), quiet=args.quiet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
