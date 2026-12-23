# Stage1（escape_text.py → Rasa と同じ正規表現 → stage1.py）のテスト。Rasa を動かさずに実行できる。
#   python3 -m unittest discover tests -v      （pytest があれば pytest tests でも動く）
# 正解は、チームの v1 のコード（reference/v1_stage1.py）の結果。
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dify"))
sys.path.insert(0, str(ROOT / "reference"))
import check_rules  # noqa: E402
import escape_text  # noqa: E402
import stage1  # noqa: E402
from v1_stage1 import main as v1_stage1  # noqa: E402
from v1_stage2 import main as v1_stage2  # noqa: E402

TESTS = ROOT / "tests"
PATTERNS = check_rules.load_patterns()


def run(text):
    return check_rules.run(text, lambda body: check_rules.parse_local(body, PATTERNS))


def read(name):
    with open(TESTS / name, encoding="utf-8", newline="") as f:
        return f.read()


class TestSameAsV1(unittest.TestCase):
    """どの入力でも、4つの出力がチームの v1 と同じになる"""

    def test_input_files(self):
        files = sorted(TESTS.glob("*.txt"))
        self.assertGreaterEqual(len(files), 15)
        for path in files:
            with self.subTest(file=path.name):
                text = read(path.name)
                new = run(text)
                self.assertEqual(new, v1_stage1(text))
                self.assertTrue(check_rules.expected(path)(new), f"ファイル名の期待と違う: {new['is_question']} {new['session_count']}")

    def test_random_inputs(self):
        for i, text in enumerate(check_rules.fuzz_inputs(2000)):
            with self.subTest(i=i, text=text[:80]):
                self.assertEqual(run(text), v1_stage1(text))


class TestQuestionOrLog(unittest.TestCase):
    """ログか演習問題かの判定"""

    def test_question_is_refused(self):
        r = run(read("question_example.txt"))
        self.assertEqual(r["is_question"], "yes")
        self.assertEqual(r["refusal_message"], stage1.REFUSAL_MESSAGE)
        self.assertIn("貼り付けてください", r["refusal_message"])

    def test_log_has_no_refusal(self):
        r = run(read("log1_example.txt"))
        self.assertEqual(r["is_question"], "no")
        self.assertEqual(r["refusal_message"], "")

    def test_log_with_question_mark_is_not_refused(self):
        # ? で終わる発話があっても、User: などの痕跡があればログ
        self.assertEqual(run(read("log1_ends_with_question.txt"))["is_question"], "no")

    def test_short_question_is_refused(self):
        self.assertEqual(run("Rasa の DIETClassifier とは何ですか？")["is_question"], "yes")

    def test_case_sensitive_like_v1(self):
        # v1 は "User:" を大文字と小文字を区別して探す。user: は痕跡ではない
        self.assertEqual(run("user: これは何ですか？")["is_question"], "yes")
        self.assertEqual(run("User: これは何ですか？")["is_question"], "no")


class TestSessions(unittest.TestCase):
    """セッションの分け方"""

    def test_single_session_is_whole_text(self):
        text = read("log1_example.txt")
        r = run(text)
        self.assertEqual(r["session_count"], 1)
        self.assertEqual(r["sessions"], [text.strip()])

    def test_session_separator(self):
        r = run(read("log2_session_sep.txt"))
        self.assertEqual(r["session_count"], 2)
        self.assertTrue(r["sessions"][0].startswith("2026-11-18 13:02"))
        self.assertTrue(r["sessions"][1].startswith("2026-11-20 10:15"))

    def test_separator_line_is_removed(self):
        for name in ("log2_session_sep.txt", "log2_dash_sep.txt", "log3_sep_at_top.txt"):
            with self.subTest(file=name):
                for s in run(read(name))["sessions"]:
                    self.assertNotIn("=== セッション", s)
                    self.assertNotIn("\n---\n", "\n" + s + "\n")

    def test_no_empty_session(self):
        r = run(read("log2_empty_session.txt"))
        self.assertEqual(r["session_count"], 2)
        self.assertTrue(all(s.strip() for s in r["sessions"]))

    def test_markdown_table_is_not_separator(self):
        self.assertEqual(run(read("log1_markdown_table.txt"))["session_count"], 1)

    def test_whitespace_only_is_one_empty_session(self):
        # v1 と同じく、0 件ではなく [""] の1件になる
        r = run("   \n\t\n")
        self.assertEqual((r["session_count"], r["sessions"]), (1, [""]))

    def test_crlf(self):
        self.assertEqual(run(read("log2_session_sep.txt").replace("\n", "\r\n"))["session_count"], 2)


class TestOutputTypes(unittest.TestCase):
    """Dify の出力変数の型と、Stage2 との約束"""

    def test_types_and_count(self):
        for path in sorted(TESTS.glob("*.txt")):
            with self.subTest(file=path.name):
                r = run(read(path.name))
                self.assertEqual(set(r), {"is_question", "refusal_message", "session_count", "sessions"})
                self.assertIn(r["is_question"], ("yes", "no"))
                self.assertIsInstance(r["refusal_message"], str)
                self.assertIsInstance(r["session_count"], int)
                self.assertTrue(all(isinstance(s, str) for s in r["sessions"]))
                self.assertEqual(len(r["sessions"]), r["session_count"])

    def test_stage2_receives_sessions(self):
        single = run(read("log1_example.txt"))
        self.assertEqual(v1_stage2(single["session_count"], single["sessions"])["request_mode"], "single")
        multi = run(read("log2_session_sep.txt"))
        out = v1_stage2(multi["session_count"], multi["sessions"])
        self.assertEqual(out["request_mode"], "multiple")
        self.assertIn("--- セッション2 ---", out["combined_notes"])
        for s in multi["sessions"]:
            self.assertIn(s, out["combined_notes"])


class TestEscapeAndPrefix(unittest.TestCase):
    """escape_text.py と stage1.py のつなぎ目"""

    def test_prefix_is_same(self):
        self.assertEqual(escape_text.PREFIX, stage1.PREFIX)

    def test_json_round_trip(self):
        for text in ('改行\nと"引用"と\\と\tタブ', "/home/aa で始まる", "😀\r\n", ""):
            with self.subTest(text=text):
                body = '{"text": %s}' % escape_text.main(text)["json_text"]
                self.assertEqual(json.loads(body)["text"], escape_text.PREFIX + text)

    def test_starts_with_slash(self):
        self.assertEqual(run(read("log1_starts_with_path.txt"))["is_question"], "no")

    def test_body_without_prefix_is_error(self):
        with self.assertRaises(ValueError):
            stage1.main(json.dumps({"text": "User: a", "entities": []}))


if __name__ == "__main__":
    unittest.main()
