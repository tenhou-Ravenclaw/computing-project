# Dify に読み込む DSL（dify/stage2_workflow.yml）のテスト。
# コードを直した後に python3 build_dsl.py を忘れていないか、ノードのつなぎ方が資料（01_stage1.md）どおりかを見る。
#   python3 -m unittest tests/test_dsl.py -v
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DSL = json.loads((ROOT / "dify" / "stage2_workflow.yml").read_text(encoding="utf-8"))  # JSON は YAML としても読める
NODES = {n["id"]: n["data"] for n in DSL["workflow"]["graph"]["nodes"]}
EDGES = {(e["source"], e["target"]): e["sourceHandle"] for e in DSL["workflow"]["graph"]["edges"]}


class TestDsl(unittest.TestCase):

    def test_app(self):
        self.assertEqual(DSL["kind"], "app")
        self.assertEqual(DSL["app"]["mode"], "workflow")  # 資料どおり Workflow（Chatflow ではない）

    def test_code_is_up_to_date(self):
        # 直したら python3 build_dsl.py を実行する
        self.assertEqual(NODES["escape"]["code"], (ROOT / "dify" / "escape_text.py").read_text(encoding="utf-8"))
        self.assertEqual(NODES["stage1"]["code"], (ROOT / "dify" / "stage1.py").read_text(encoding="utf-8"))

    def test_start(self):
        [v] = NODES["start"]["variables"]
        self.assertEqual((v["variable"], v["type"], v["required"], v["max_length"]), ("log_text", "paragraph", True, 20000))

    def test_http_request(self):
        http = NODES["rasa"]
        self.assertEqual((http["method"], http["url"]), ("post", "http://log-rasa:5005/model/parse"))
        self.assertEqual(http["body"]["data"][0]["value"], '{"text": {{#escape.json_text#}}}')

    def test_stage1_outputs(self):
        # ノード ID と出力の型は、Stage2 が参照するので変えない
        outputs = {k: v["type"] for k, v in NODES["stage1"]["outputs"].items()}
        self.assertEqual(outputs, {"is_question": "string", "refusal_message": "string",
                                   "session_count": "number", "sessions": "array[string]"})
        self.assertEqual(NODES["stage1"]["variables"][0]["value_selector"], ["rasa", "body"])

    def test_if_else(self):
        [case] = NODES["check"]["cases"]
        [cond] = case["conditions"]
        self.assertEqual(case["case_id"], "is_question")
        self.assertEqual((cond["variable_selector"], cond["comparison_operator"], cond["value"]),
                         (["stage1", "is_question"], "is", "yes"))

    def test_edges(self):
        self.assertEqual(EDGES, {
            ("start", "escape"): "source",
            ("escape", "rasa"): "source",
            ("rasa", "stage1"): "source",
            ("stage1", "check"): "source",
            ("check", "end_refusal"): "is_question",
            ("check", "end_stage1"): "false",
        })

    def test_refusal_end(self):
        [out] = NODES["end_refusal"]["outputs"]
        self.assertEqual((out["variable"], out["value_selector"]), ("result", ["stage1", "refusal_message"]))


if __name__ == "__main__":
    unittest.main()
