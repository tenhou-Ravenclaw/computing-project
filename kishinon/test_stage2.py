"""DifyからエクスポートしたYAMLを読み、Stage2のコードと配線を確認するテスト。

実行: python -m unittest discover -v -p 'test_*.py'
      （pytestでも実行できる: python -m pytest -q）
YAMLを指定したい場合: DSL_PATH=ファイル名.yml python -m unittest ...
"""
import inspect
import os
import unicodedata
import unittest
from pathlib import Path

import yaml


def find_dsl_path():
    """DSL_PATH環境変数があればそれを使う。なければこのファイルと同じフォルダから
    「Stage2」で始まる .yml を探す。日本語ファイル名のNFD/NFC差はNFCにそろえて吸収する。"""
    env = os.environ.get("DSL_PATH")
    if env:
        return Path(env)
    here = Path(__file__).resolve().parent
    for path in sorted(here.glob("*.yml")):
        if unicodedata.normalize("NFC", path.name).startswith("Stage2"):
            return path
    raise FileNotFoundError(f"{here} に Stage2 で始まる .yml がありません")


DSL_PATH = find_dsl_path()
GRAPH = yaml.safe_load(DSL_PATH.read_text(encoding="utf-8"))["workflow"]["graph"]
NODES = {n["id"]: n["data"] for n in GRAPH["nodes"]}

STAGE2_ID = next(i for i, d in NODES.items() if d["title"].startswith("Stage2"))
STAGE2 = NODES[STAGE2_ID]
CODE_IDS = [i for i, d in NODES.items() if d["type"] == "code"]


def load_main(node_id):
    namespace = {}
    exec(NODES[node_id]["code"], namespace)
    return namespace["main"]


def output_types(node_id):
    """そのノードが出力する変数名と型。"""
    data = NODES[node_id]
    if data["type"] == "start":
        return {
            v["variable"]: "number" if v["type"] == "number" else "string"
            for v in data["variables"]
        }
    return {k: v["type"] for k, v in data.get("outputs", {}).items()}


def references():
    """(参照している場所, 参照先の指定) の一覧。"""
    for data in NODES.values():
        title = data["title"]
        if data["type"] == "code":
            for v in data["variables"]:
                yield f"{title}.{v['variable']}", v["value_selector"]
        elif data["type"] == "end":
            for v in data["outputs"]:
                yield f"{title}.{v['variable']}", v["value_selector"]
        elif data["type"] == "if-else":
            for case in data["cases"]:
                for c in case["conditions"]:
                    yield f"{title}の条件", c["variable_selector"]


class TestStage2Code(unittest.TestCase):
    """Stage2のコードの動作。"""

    def test_single(self):
        self.assertEqual(
            load_main(STAGE2_ID)(1, ["ログA"]),
            {"combined_notes": "ログA", "request_mode": "single"},
        )

    def test_multiple(self):
        result = load_main(STAGE2_ID)(2, ["ログA", "ログB"])

        self.assertEqual(result["request_mode"], "multiple")
        self.assertTrue(
            result["combined_notes"].endswith(
                "--- セッション1 ---\nログA\n\n--- セッション2 ---\nログB"
            )
        )

    def test_length_limit(self):
        # 3000→6000に変更(2026-12-26)。本物の第9回worksheet相当の1セッション分の実験結果
        # メモ(4224字)が3000字では途中で切り捨てられることが結合テストで分かったため。
        # 詳しくはhoriike/stage2_workflow/reference/v1_stage2.pyのコメント参照。
        result = load_main(STAGE2_ID)(1, ["x" * 10000])

        self.assertEqual(len(result["combined_notes"]), 6000)


class TestWiring(unittest.TestCase):
    """ノード間の配線。"""

    def test_references_point_to_existing_outputs(self):
        for where, selector in references():
            with self.subTest(where=where):
                self.assertEqual(len(selector), 2, f"{where}: 参照先が未設定")
                node_id, name = selector
                self.assertIn(node_id, NODES, f"{where}: ノード '{node_id}' が存在しない")
                self.assertIn(name, output_types(node_id), f"{where}: 出力 '{name}' がない")

    def test_stage2_input_types(self):
        for name, expected in [("session_count", "number"), ("sessions", "array[string]")]:
            with self.subTest(name=name):
                var = next(v for v in STAGE2["variables"] if v["variable"] == name)
                source_id, source_name = var["value_selector"]

                self.assertEqual(var["value_type"], expected, "Stage2の入力の型")
                self.assertEqual(
                    output_types(source_id)[source_name], expected, "参照元の出力の型"
                )

    def test_code_arguments_match_input_variables(self):
        for node_id in CODE_IDS:
            with self.subTest(node=NODES[node_id]["title"]):
                params = list(inspect.signature(load_main(node_id)).parameters)

                self.assertEqual(
                    sorted(params),
                    sorted(v["variable"] for v in NODES[node_id]["variables"]),
                )

    def test_stage1_code_returns_declared_outputs(self):
        source_id = next(
            v["value_selector"][0]
            for v in STAGE2["variables"]
            if v["variable"] == "sessions"
        )
        main = load_main(source_id)
        # 入力はJSON配列の文字列（変換ノードがjson.loadsするため）
        args = {v["variable"]: '["2026-11-18 テストログ"]' for v in NODES[source_id]["variables"]}
        params = inspect.signature(main).parameters
        # 引数名が合わない場合も、戻り値の確認ができるようにする
        result = main(**args) if set(args) == set(params) else main(*["x"] * len(params))

        self.assertLessEqual(set(output_types(source_id)), set(result))

    def test_start_accepts_a_full_log(self):
        # 文字入力の変数（max_lengthを持つもの）が、ログを貼れる長さか
        lengths = [v["max_length"] for v in NODES["start"]["variables"] if v.get("max_length")]

        self.assertTrue(lengths, "文字入力の変数がない")
        self.assertGreaterEqual(max(lengths), 3000, "ログを貼るには短すぎる")


if __name__ == "__main__":
    unittest.main()
