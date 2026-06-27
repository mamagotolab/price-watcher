"""price-watcher ロジックテスト。

ネットワーク不要・高速。requests はモックして外部I/Oを切り離す。
実行:
    python -m pytest test_logic.py -v
    （または）python test_logic.py
"""
import csv
import os
import tempfile
import unittest
from unittest.mock import patch

import watch


SAMPLE_HTML = """
<html><body>
  <article class="product_main">
    <h1>A Light in the Attic</h1>
    <p class="price_color">£51.77</p>
  </article>
</body></html>
"""


class TestExtractValue(unittest.TestCase):
    def test_selector_hit(self):
        self.assertEqual(watch.extract_value(SAMPLE_HTML, "p.price_color"), "£51.77")

    def test_selector_miss_returns_none(self):
        self.assertIsNone(watch.extract_value(SAMPLE_HTML, ".does-not-exist"))


class TestDetectChange(unittest.TestCase):
    def test_first_time_is_not_a_change(self):
        self.assertFalse(watch.detect_change(None, "£51.77"))

    def test_same_value_is_not_a_change(self):
        self.assertFalse(watch.detect_change("£51.77", "£51.77"))

    def test_different_value_is_a_change(self):
        self.assertTrue(watch.detect_change("£51.77", "£45.00"))

    def test_failed_fetch_is_not_a_change(self):
        self.assertFalse(watch.detect_change("£51.77", None))


class TestLoadLastValues(unittest.TestCase):
    def test_missing_file_is_empty(self):
        self.assertEqual(watch.load_last_values("/no/such/file.csv"), {})

    def test_returns_last_value_per_name(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "history.csv")
            with open(path, "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["timestamp", "name", "url", "value", "changed"])
                w.writeheader()
                w.writerow({"timestamp": "t1", "name": "本A", "url": "u", "value": "£51.77", "changed": False})
                w.writerow({"timestamp": "t2", "name": "本A", "url": "u", "value": "£45.00", "changed": True})
            self.assertEqual(watch.load_last_values(path), {"本A": "£45.00"})


class TestBuildNotification(unittest.TestCase):
    def test_empty_changes_is_empty_string(self):
        self.assertEqual(watch.build_notification([]), "")

    def test_message_contains_values_and_url(self):
        msg = watch.build_notification([
            {"name": "本A", "url": "https://example.com/a", "previous": "£51.77", "current": "£45.00"},
        ])
        self.assertIn("本A", msg)
        self.assertIn("£51.77", msg)
        self.assertIn("£45.00", msg)
        self.assertIn("https://example.com/a", msg)


class TestRunControlFlow(unittest.TestCase):
    """run() の制御フロー：取得→差分検知→履歴追記→通知 を、HTTPをモックして検証。"""

    def _config(self, d, webhook=""):
        return {
            "interval_seconds": 0,            # テストは待たない
            "respect_robots": False,          # robots取得（ネット）を回避
            "history_csv": "history.csv",
            "targets": [{"name": "本A", "url": "https://example.com/a", "selector": "p.price_color"}],
            "notify": {"webhook_url": webhook},
        }

    def test_change_triggers_webhook_and_history(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(watch, "HERE", d), \
                 patch.object(watch, "fetch") as mock_fetch, \
                 patch.object(watch, "send_webhook") as mock_send:
                # 1回目：£51.77（初回なので変化なし）
                mock_fetch.return_value = SAMPLE_HTML
                changes = watch.run(self._config(d, webhook="https://hooks.example/x"), quiet=True)
                self.assertEqual(changes, [])
                mock_send.assert_not_called()

                # 2回目：£45.00（変化あり → 通知が飛ぶ）
                mock_fetch.return_value = SAMPLE_HTML.replace("£51.77", "£45.00")
                changes = watch.run(self._config(d, webhook="https://hooks.example/x"), quiet=True)
                self.assertEqual(len(changes), 1)
                self.assertEqual(changes[0]["previous"], "£51.77")
                self.assertEqual(changes[0]["current"], "£45.00")
                mock_send.assert_called_once()

            # 履歴CSVに2行記録されている
            with open(os.path.join(d, "history.csv"), encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)

    def test_no_webhook_means_no_send(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(watch, "HERE", d), \
                 patch.object(watch, "fetch", return_value=SAMPLE_HTML), \
                 patch.object(watch, "send_webhook") as mock_send:
                watch.run(self._config(d, webhook=""), quiet=True)
                mock_send.assert_not_called()

    def test_one_failure_does_not_stop_others(self):
        cfg = {
            "interval_seconds": 0, "respect_robots": False, "history_csv": "history.csv",
            "targets": [
                {"name": "落ちる", "url": "https://example.com/x", "selector": "p.price_color"},
                {"name": "本A", "url": "https://example.com/a", "selector": "p.price_color"},
            ],
            "notify": {"webhook_url": ""},
        }
        with tempfile.TemporaryDirectory() as d:
            def fake_fetch(url, timeout=15):
                if url.endswith("/x"):
                    raise RuntimeError("接続失敗")
                return SAMPLE_HTML
            with patch.object(watch, "HERE", d), \
                 patch.object(watch, "fetch", side_effect=fake_fetch):
                watch.run(cfg, quiet=True)
            with open(os.path.join(d, "history.csv"), encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            # 落ちた1件は記録されず、生き残った1件だけ記録される
            self.assertEqual([r["name"] for r in rows], ["本A"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
