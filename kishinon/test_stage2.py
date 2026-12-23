"""DifyからエクスポートしたYAMLを読み、Stage2のコードと配線を確認するテスト。

実行: DSL_PATH=ファイル名.yml python -m pytest -q test_stage2_yml.py
"""
import inspect
import os
from pathlib import Path

import pytest
import yaml

DSL_PATH = Path(os.environ.get(
    "DSL_PATH", "Stage2__LLMに複数リクエスト_ルールベース_Rasa代用_.yml"
))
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
        return {v["variable"]: "string" for v in data["variables"]}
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


# ---- Stage2のコード ----

def test_stage2_single():
    assert load_main(STAGE2_ID)(1, ["ログA"]) == {
        "combined_notes": "ログA", "request_mode": "single"
    }


def test_stage2_multiple():
    result = load_main(STAGE2_ID)(2, ["ログA", "ログB"])

    assert result["request_mode"] == "multiple"
    assert result["combined_notes"].endswith(
        "--- セッション1 ---\nログA\n\n--- セッション2 ---\nログB"
    )


def test_stage2_length_limit():
    assert len(load_main(STAGE2_ID)(1, ["x" * 5000])["combined_notes"]) == 3000


# ---- 配線 ----

@pytest.mark.parametrize("where, selector", list(references()))
def test_reference_points_to_existing_output(where, selector):
    assert len(selector) == 2, f"{where}: 参照先が未設定"
    node_id, name = selector
    assert node_id in NODES, f"{where}: ノード '{node_id}' が存在しない"
    assert name in output_types(node_id), f"{where}: 出力 '{name}' がない"


@pytest.mark.parametrize("name, expected", [
    ("session_count", "number"),
    ("sessions", "array[string]"),
])
def test_stage2_input_types(name, expected):
    var = next(v for v in STAGE2["variables"] if v["variable"] == name)
    source_id, source_name = var["value_selector"]

    assert var["value_type"] == expected, "Stage2の入力の型"
    assert output_types(source_id)[source_name] == expected, "参照元の出力の型"


@pytest.mark.parametrize("node_id", CODE_IDS, ids=[NODES[i]["title"] for i in CODE_IDS])
def test_code_arguments_match_input_variables(node_id):
    params = list(inspect.signature(load_main(node_id)).parameters)

    assert sorted(params) == sorted(v["variable"] for v in NODES[node_id]["variables"])


def test_stage1_code_returns_declared_outputs():
    source_id = next(
        v["value_selector"][0] for v in STAGE2["variables"] if v["variable"] == "sessions"
    )
    main = load_main(source_id)
    args = {v["variable"]: "2026-11-18 テストログ" for v in NODES[source_id]["variables"]}
    params = inspect.signature(main).parameters
    # 引数名が合わない場合も、戻り値の確認ができるようにする
    result = main(**args) if set(args) == set(params) else main(*["x"] * len(params))

    assert set(output_types(source_id)) <= set(result)


def test_start_accepts_a_full_log():
    variable = NODES["start"]["variables"][0]

    assert variable["max_length"] >= 3000, "ログを貼るには短すぎる"
