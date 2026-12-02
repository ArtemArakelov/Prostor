import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PROSTOR_HOME"] = tempfile.mkdtemp()
for _k in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY",
           "PROSTOR_PROVIDER", "PROSTOR_MODEL"):
    os.environ.pop(_k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from prostor import actions, agents, config as C, guard, llm, sandbox, scanner, service  # noqa: E402


def sha(p):
    return hashlib.sha1(Path(p).read_bytes()).hexdigest()


class Core(unittest.TestCase):
    def setUp(self):
        service.reset_demo()

    def test_fleet_is_tight_on_space(self):
        pcs = service.fleet_overview()["pcs"]
        self.assertEqual(len(pcs), 5)
        self.assertTrue(all(p["free_pct"] < 15 for p in pcs))
        self.assertTrue(any(p["status"] == "red" for p in pcs))

    def test_scan_never_proposes_protected_and_keeps_one_duplicate(self):
        for pc in service.fleet_meta():
            r = service.scan_pc(pc, use_ai=False)
            for p in r["proposals"]:
                self.assertFalse(agents.rules.is_protected(p["path"]), p["path"])
                self.assertGreaterEqual(p["confidence"], C.CONF_MIN)
        r = service.scan_pc("buh-02", use_ai=False)
        dups = [p for p in r["proposals"] if p["group"] == "duplicate"]
        self.assertEqual(len(dups), 3)  # 4 копий договора -> удаляем 3, оригинал в Documents остаётся
        self.assertFalse(any("Documents/Договоры/" in p["path"] for p in dups))

    def test_offline_hides_ambiguous_files(self):
        r = service.scan_pc("video-01", use_ai=True)  # ключа нет -> по правилам
        self.assertFalse(r["ai_used"])
        self.assertIn("нет ключа API", r["ai_note"])
        self.assertFalse(any(p["path"].endswith("stock_footage_pack.zip") for p in r["proposals"]))
        self.assertGreaterEqual(r["hidden_count"], 1)

    def test_apply_frees_space_and_archive_restores_intact(self):
        r = service.scan_pc("video-01", use_ai=False)
        free0 = r["stats"]["free_gb"]
        ids = [p["id"] for p in r["proposals"]]
        arch = next(p for p in r["proposals"] if p["action"] == "archive")
        orig = C.PCS_DIR / "video-01" / arch["path"]
        digest = sha(orig)
        out = service.apply_decisions("video-01", ids)
        self.assertEqual(out["blocked"], [])
        want = sum(p["size_gb"] for p in r["proposals"])
        self.assertAlmostEqual(out["freed_gb"], want, delta=0.5)
        self.assertGreater(out["stats"]["free_gb"], free0 + 50)
        stub = Path(str(orig) + C.STUB_SUFFIX)
        self.assertTrue(stub.exists() and not orig.exists())
        # возврат
        res = service.restore_item("video-01", stub.relative_to(C.PCS_DIR / "video-01").as_posix())
        self.assertEqual(res["result"]["status"], "ok")
        self.assertEqual(sha(orig), digest)
        self.assertFalse(stub.exists())

    def test_single_row_apply_keeps_other_proposals(self):
        r = service.scan_pc("buh-02", use_ai=False)
        one, other = r["proposals"][0], r["proposals"][1]
        out = service.apply_decisions("buh-02", [one["id"]], partial=True)
        self.assertEqual(out["blocked"], [])
        self.assertFalse((C.PCS_DIR / "buh-02" / one["path"]).exists())
        self.assertTrue((C.PCS_DIR / "buh-02" / other["path"]).exists())
        out2 = service.apply_decisions("buh-02", [other["id"]], partial=True)  # предложения живы
        self.assertEqual(out2["blocked"], [])
        self.assertEqual(service.totals()["declined"], 0)

    def test_declined_items_are_untouched_and_logged(self):
        r = service.scan_pc("sekr-04", use_ai=False)
        keep = r["proposals"][0]
        path = C.PCS_DIR / "sekr-04" / keep["path"]
        service.apply_decisions("sekr-04", [p["id"] for p in r["proposals"][1:]])
        self.assertTrue(path.exists())
        self.assertGreaterEqual(service.totals()["declined"], 1)

    def test_client_cannot_inject_unknown_ids_or_paths(self):
        service.scan_pc("buh-02", use_ai=False)
        out = service.apply_decisions("buh-02", ["../../etc/passwd", "deadbeef00"])
        self.assertEqual(len(out["blocked"]), 2)
        with self.assertRaises(ValueError):
            service.apply_decisions("buh-02", [])  # предложения уже использованы

    def test_guard_blocks_protected_outside_recent_symlink(self):
        root = C.PCS_DIR / "buh-02"
        self.assertFalse(guard.check(root, "Windows/Logs/CBS.log", "delete")[0])
        self.assertFalse(guard.check(root, "../dev-03/Windows/Logs/CBS.log", "delete")[0])
        self.assertFalse(guard.check(root, "Users/anna/Documents/Договоры_подписанные/Договор_Петров.pdf", "archive")[0])
        fresh = root / "Users/anna/Documents/new.txt"
        fresh.write_text("x")
        self.assertFalse(guard.check(root, "Users/anna/Documents/new.txt", "delete")[0])
        try:
            link = root / "Users/anna/Documents/link.bin"
            os.symlink(root / "Windows/Logs/CBS.log", link)
            self.assertFalse(guard.check(root, "Users/anna/Documents/link.bin", "delete")[0])
        except (OSError, NotImplementedError):
            pass

    def test_restore_blocked_without_free_space(self):
        r = service.scan_pc("video-01", use_ai=False)
        service.apply_decisions("video-01", [p["id"] for p in r["proposals"]])
        stub = service.archived_list("video-01")[0]["stub"]
        res = actions.restore("video-01", "Влад", C.PCS_DIR / "video-01", stub, free_gb=0.1)
        self.assertEqual(res["status"], "blocked")
        self.assertIn("не хватает места", res["note"])

    def test_ai_refine_can_skip_and_never_delete(self):
        orig = agents._refine_with_ai
        os.environ["ANTHROPIC_API_KEY"] = "test"
        try:
            def fake(items):
                out = {}
                for i, f in enumerate(items):
                    if f["path"].endswith("stock_footage_pack.zip"):
                        out[i] = {"decision": "propose", "confidence": 0.8, "reason": "Старый набор стоковых видео"}
                    elif f["path"].endswith("b-roll_city.mov"):
                        out[i] = {"decision": "skip", "confidence": 0.9, "reason": "нужен"}
                return out
            agents._refine_with_ai = fake
            r = service.scan_pc("video-01", use_ai=True)
            self.assertTrue(r["ai_used"])
            stock = next(p for p in r["proposals"] if p["path"].endswith("stock_footage_pack.zip"))
            self.assertEqual(stock["action"], "archive")
            self.assertFalse(any(p["path"].endswith("b-roll_city.mov") for p in r["proposals"]))
            self.assertTrue(all(p["action"] == "archive" for p in r["proposals"] if p["source"] == "ai"
                                and p["category"] == "ai_found"))
        finally:
            agents._refine_with_ai = orig
            os.environ.pop("ANTHROPIC_API_KEY", None)

    def test_ai_failure_falls_back(self):
        orig = agents._refine_with_ai
        os.environ["ANTHROPIC_API_KEY"] = "test"
        try:
            def boom(items):
                raise RuntimeError("нет связи с API")
            agents._refine_with_ai = boom
            r = service.scan_pc("video-01", use_ai=True)
            self.assertFalse(r["ai_used"])
            self.assertIn("ИИ недоступен", r["ai_note"])
            self.assertTrue(r["proposals"])
        finally:
            agents._refine_with_ai = orig
            os.environ.pop("ANTHROPIC_API_KEY", None)

    def test_free_provider_openai_compatible_call(self):
        import json as _j
        calls = {}

        class Resp:
            def __init__(self, b):
                self.b = b

            def read(self):
                return self.b

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=0):
            calls["url"], calls["auth"] = req.full_url, req.get_header("Authorization")
            calls["ua"], calls["body"] = req.get_header("User-agent"), _j.loads(req.data)
            return Resp(_j.dumps({"choices": [{"message": {"content": "привет"}}]}).encode())

        orig = llm.urllib.request.urlopen
        llm.urllib.request.urlopen = fake_urlopen
        try:
            os.environ["GROQ_API_KEY"] = "k1"
            self.assertTrue(llm.enabled())
            self.assertTrue(llm.describe().startswith("groq"))
            self.assertEqual(llm.ask("s", "u", max_tokens=300), "привет")
            self.assertIn("api.groq.com", calls["url"])
            self.assertEqual(calls["auth"], "Bearer k1")
            self.assertEqual(calls["body"]["messages"][0]["role"], "system")
            self.assertGreaterEqual(calls["body"]["max_tokens"], 2000)
            self.assertTrue(calls["ua"].startswith("prostor"))
            os.environ["GEMINI_API_KEY"] = "k2"          # Gemini приоритетнее Groq по порядку списка
            self.assertTrue(llm.describe().startswith("groq") is False)
            llm.ask("s", "u")
            self.assertIn("generativelanguage.googleapis.com", calls["url"])
            os.environ["PROSTOR_PROVIDER"] = "groq"       # принудительный выбор
            self.assertTrue(llm.describe().startswith("groq"))
        finally:
            llm.urllib.request.urlopen = orig
            for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "PROSTOR_PROVIDER"):
                os.environ.pop(k, None)

    def test_openrouter_requires_model(self):
        os.environ["OPENROUTER_API_KEY"] = "k"
        try:
            with self.assertRaises(RuntimeError):
                llm.ask("s", "u")
        finally:
            os.environ.pop("OPENROUTER_API_KEY", None)

    def test_json_parser_handles_fences(self):
        self.assertEqual(llm.parse_json_array('```json\n[{"i":0}]\n```')[0]["i"], 0)
        with self.assertRaises(ValueError):
            llm.parse_json_array("нет массива")


if __name__ == "__main__":
    unittest.main(verbosity=2)
