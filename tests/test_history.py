import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import history

DEMO = ROOT / "examples/demo.json"
BASE = ["--chat", "演示群", "--since", "2026-01-01", "--until", "2026-01-02"]


def run(*args, path=DEMO, ok=True):
    p = subprocess.run([sys.executable, str(ROOT/"scripts/history.py"),
                        "--file", str(path), *BASE, *args], capture_output=True)
    if (p.returncode == 0) != ok:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout) if ok else p.stderr


class TestHistory(unittest.TestCase):
    def test_partial_cli_and_identity(self):
        payload = {"chat": "Demo", "username": "unique", "offset": 0,
                   "messages": ["[2026-01-01 10:00] Sam: Demo asks Sam"],
                   "failures": ["private failure"]}
        with patch.object(history, "external", return_value=payload), \
                patch.object(history, "cli_command", return_value="wechat-cli"):
            args = history.argparse.Namespace(file=None, chat="unique", mask=[],
                since="2026-01-01", until="2026-01-02", limit=1, offset=0,
                self_id="Sam", keyword=None, excerpts=1)
            result = history.summarize(args)
            self.assertTrue(result["partial"] and result["more_possible"])
            self.assertEqual(result["senders"], {"label1": 1})
            for value in ["private failure", "Sam", "Demo"]:
                self.assertNotIn(value, str(result))
            args.until = "2025-12-31"
            with self.assertRaises(history.RequestError):
                history.summarize(args)

    def test_default(self):
        result = run("--self-id", "a")
        self.assertEqual(result["senders"]["self"], 1)
        self.assertEqual(result["adjacent_sender_changes"], 2)
        self.assertEqual(result["active_days"], 2)
        self.assertNotIn("redacted_excerpts", result)
        self.assertNotIn("小甲", str(result))

    def test_bounds(self):
        self.assertEqual(run("--keyword", "公园")["count"], 2)
        self.assertEqual(run("--keyword", "never")["count"], 0)
        self.assertEqual(run("--offset", "9")["count"], 0)
        self.assertTrue(run("--limit", "1")["more_possible"])
        self.assertEqual(run("--until", "2026-01-01")["count"], 2)
        run("--since", "2027-01-02", ok=False)
        run("--limit", "-1", ok=False)
        run("--chat", "other", ok=False)

    def test_privacy(self):
        run("--excerpts", "1", ok=False)
        result = run("--consent", "--excerpts", "3", "--mask", "公园")
        self.assertNotIn("小乙", str(result))
        self.assertNotIn("公园", str(result))
        for secret in ["12345678901", "a@example.net", "wxid_demo", "https://example.org"]:
            self.assertNotIn(secret, history.redact(secret, []))

    def test_redaction_placeholders_are_not_remasked(self):
        text = "a@example.net https://example.org wxid_demo 12345678901"
        self.assertEqual(history.redact(text, ["a", "wxid_demo"]),
                         "[private] [private] [private] [number]")

    def test_identity_and_query_metadata(self):
        payload = {"chat": "Demo", "username": "unique", "offset": 0,
                   "messages": ["[2026-01-01 10:00] Sam: hello",
                                "[2026-01-01 10:01] Lee: hi"]}
        with patch.object(history, "external", return_value=payload), \
                patch.object(history, "cli_command", return_value="wechat-cli"):
            args = history.argparse.Namespace(file=None, chat="unique", mask=[],
                since="2026-01-01", until="2026-01-02", limit=2, offset=0,
                self_id="missing", keyword="hello", excerpts=0)
            result = history.summarize(args)
        self.assertEqual(result["identity_mode"], "display_labels")
        self.assertEqual(result["query"]["source"], "wechat-cli")
        self.assertIn("unverified_sender_labels", result["warnings"])
        self.assertIn("self_id_unmatched", result["warnings"])
        self.assertIn("keyword_scoped_to_page", result["warnings"])
        self.assertEqual(result["next_offset"], 2)
        self.assertIn("more_pages", result["warnings"])

    def test_doctor_reports_file_mode_without_cli(self):
        with patch.object(history, "cli_command", return_value=None):
            result = history.doctor_status()
        self.assertTrue(result["python_supported"])
        self.assertFalse(result["cli_detected"])
        self.assertTrue(result["files_supported"])
        self.assertIn("wechat_cli_not_found", result["warnings"])

    def test_cli_timeout_has_recovery_message(self):
        with patch.object(history.subprocess, "run",
                          side_effect=subprocess.TimeoutExpired("wechat-cli", 120)):
            with self.assertRaisesRegex(history.RequestError, "timed out"):
                history.external("Demo", "2026-01-01", "2026-01-02", 2, 0, "wechat-cli")

    def test_consent_allows_large_excerpt_request(self):
        result = run("--consent", "--excerpts", "101")
        self.assertEqual(len(result["redacted_excerpts"]), 3)
        run("--consent", "--excerpts", "200001", ok=False)

    def test_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"in.csv"
            p.write_text("time,sender,content\n2026-01-02 09:00,,secret\n", encoding="utf-8-sig")
            self.assertEqual(run(path=p)["senders"], {"unverified": 1})
            p.write_text("time,sender,content\nbad,t,secret\n", encoding="utf-8")
            self.assertNotIn(b"secret", run(path=p, ok=False))

    def test_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"out.html"
            run("--report", str(path), "--excerpts", "1", "--consent")
            report = path.read_text(encoding="utf-8")
            self.assertNotIn("我带水", report)
            self.assertIn("时间范围", report)
            self.assertIn("身份状态", report)
            self.assertIn("scope=\"row\"", report)
            self.assertIn(b"Report already exists", run("--report", str(path), ok=False))

    def test_cli_contract(self):
        payload = {"chat":"Demo", "is_group":False, "count":2, "offset":0,
                   "messages":["[2026-01-01 08:00] Sam: hi\nok", "[2026-01-01 08:01] hello"],
                   "failures":["sensitive"]}
        with patch.object(history.subprocess, "run") as proc:
            proc.return_value = subprocess.CompletedProcess([], 0, json.dumps(payload).encode())
            got = history.external("Demo","2026-01-01","2026-01-02",2,0,"wechat-cli")
            self.assertEqual(proc.call_args.args[0][-2:], ["--","Demo"])
            self.assertFalse(proc.call_args.kwargs.get("shell"))
            data, group, partial = history.unpack(got,"Demo")
            self.assertTrue(partial)
            self.assertFalse(group)
            self.assertEqual(history.parse(data[0])[1:], ("Sam","hi\nok",False,""))
            self.assertEqual(history.parse(data[1])[1],"")
            with self.assertRaises(ValueError):
                history.unpack(got, "Elsewhere")
            proc.return_value.returncode = 2
            with self.assertRaises(ValueError):
                history.external("Demo","2026-01-01","2026-01-02",2,0,"wechat-cli")

    def test_structured_cli_messages_are_preferred(self):
        payload = {"chat": "Demo", "username": "Demo", "offset": 0,
                   "count": 1,
                   "messages": ["[2026-01-01 10:00] Wrong: text"],
                   "messages_structured": [{"time": "2026-01-01 10:00",
                                             "sender_id": "wxid_demo",
                                             "sender": "Sam", "content": "text"}]}
        with patch.object(history, "external", return_value=payload), \
                patch.object(history, "cli_command", return_value="wechat-cli"):
            args = history.argparse.Namespace(file=None, chat="Demo", mask=[],
                since="2026-01-01", until="2026-01-02", limit=1, offset=0,
                self_id="wxid_demo", keyword=None, excerpts=0)
            result = history.summarize(args)
        self.assertEqual(result["senders"], {"self": 1})
        self.assertEqual(result["identity_mode"], "stable_ids")
        self.assertTrue(result["self_id_matched"])

    def test_sender_names_are_opt_in(self):
        payload = {"chat": "Demo", "username": "Demo", "offset": 0,
                   "count": 1, "messages_structured": [{
                       "time": "2026-01-01 10:00", "sender_id": "wxid_demo",
                       "sender": "Sam", "content": "text"}]}
        with patch.object(history, "external", return_value=payload), \
                patch.object(history, "cli_command", return_value="wechat-cli"):
            args = history.argparse.Namespace(file=None, chat="Demo", mask=[],
                since="2026-01-01", until="2026-01-02", limit=1, offset=0,
                self_id="wxid_demo", keyword=None, excerpts=0, show_senders=True)
            result = history.summarize(args)
        self.assertEqual(result["senders"], {"Sam": 1})
        self.assertEqual(result["sender_legend"]["self"]["sender_id"], "wxid_demo")

    def test_media_paths_are_opt_in(self):
        payload = {"chat": "Demo", "username": "Demo", "offset": 0,
                   "count": 1, "messages_structured": [{
                       "time": "2026-01-01 10:00", "sender_id": "wxid_demo",
                       "sender": "Sam", "content": "[图片] C:\\private\\image.dat",
                       "media_path": "C:\\private\\image.dat"}]}
        with patch.object(history, "external", return_value=payload), \
                patch.object(history, "cli_command", return_value="wechat-cli"):
            args = history.argparse.Namespace(file=None, chat="Demo", mask=[],
                since="2026-01-01", until="2026-01-02", limit=1, offset=0,
                self_id=None, keyword=None, excerpts=0, show_senders=True,
                media=True, consent=True)
            result = history.summarize(args)
        self.assertTrue(result["query"]["media"])
        self.assertEqual(result["media_items"][0]["path"], "C:\\private\\image.dat")
