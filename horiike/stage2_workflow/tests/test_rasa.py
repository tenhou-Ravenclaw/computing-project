# 動いている log-rasa（本物の Rasa）で、Stage1 が v1 と同じ結果を出すかのテスト。
# log-rasa が動いていなければ飛ばす（sh log-rasa.sh start の後に実行する）。
#   python3 -m unittest tests/test_rasa.py -v
#   別の場所の Rasa:  LOG_RASA_URL=http://localhost:5006 python3 -m unittest tests/test_rasa.py -v
import json
import os
import pathlib
import sys
import unittest
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "reference"))
import check_rules  # noqa: E402
from v1_stage1 import main as v1_stage1  # noqa: E402

URL = os.environ.get("LOG_RASA_URL", "http://localhost:5006").rstrip("/")


def rasa_is_running():
    try:
        with urllib.request.urlopen(URL + "/status", timeout=2) as r:
            return "model_file" in json.loads(r.read())
    except Exception:
        return False


def run(text):
    return check_rules.run(text, lambda body: check_rules.parse_rasa(body, URL + "/model/parse"))


@unittest.skipUnless(rasa_is_running(), f"log-rasa が動いていない（{URL}）。sh log-rasa.sh start の後に実行する")
class TestRealRasa(unittest.TestCase):

    def test_input_files(self):
        for path in sorted((ROOT / "tests").glob("*.txt")):
            with self.subTest(file=path.name):
                with open(path, encoding="utf-8", newline="") as f:
                    text = f.read()
                new = run(text)
                self.assertEqual(new, v1_stage1(text))
                self.assertTrue(check_rules.expected(path)(new))

    def test_random_inputs(self):
        for i, text in enumerate(check_rules.fuzz_inputs(300, seed=7)):
            with self.subTest(i=i, text=text[:80]):
                self.assertEqual(run(text), v1_stage1(text))

    def test_rasa_finds_regex_entities(self):
        # paste_log の例を消すと、Rasa が正規表現を使わなくなる。そのときに気づけるようにする
        body = '{"text": %s}' % json.dumps("#\nUser: a\n問3\n=== セッション2 ===", ensure_ascii=False)
        data = json.loads(check_rules.parse_rasa(body, URL + "/model/parse"))
        self.assertEqual({e["entity"] for e in data["entities"]}, {"log_marker", "question_marker", "session_sep"})

    def test_long_log(self):
        # Dify の開始ノードの上限（20000 文字）でも、Rasa の答えが HTTP の上限（1 MB）に収まる
        text = ("User: a\n" * 2500)[:20000]
        body = '{"text": %s}' % json.dumps("#\n" + text, ensure_ascii=False)
        self.assertLess(len(check_rules.parse_rasa(body, URL + "/model/parse").encode()), 1024 * 1024)
        self.assertEqual(run(text), v1_stage1(text))


if __name__ == "__main__":
    unittest.main()
