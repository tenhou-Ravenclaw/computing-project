# Dify に読み込む DSL（dify/stage2_workflow.yml）を作るスクリプト。
# dify/escape_text.py と dify/stage1.py の中身をそのまま入れるので、コードを直したら実行し直す。
# 使い方: python3 build_dsl.py
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent


def code(name):
    return (HERE / "dify" / name).read_text(encoding="utf-8")


def node(id_, x, data):
    return {"id": id_, "type": "custom", "data": {"selected": False, "desc": "", **data},
            "position": {"x": x, "y": 280}, "positionAbsolute": {"x": x, "y": 280},
            "targetPosition": "left", "sourcePosition": "right", "width": 244, "height": 90, "selected": False}


def edge(src, dst, src_type, dst_type, handle="source"):
    return {"id": f"{src}-{handle}-{dst}-target", "type": "custom", "source": src, "sourceHandle": handle,
            "target": dst, "targetHandle": "target", "zIndex": 0,
            "data": {"sourceType": src_type, "targetType": dst_type, "isInIteration": False, "isInLoop": False}}


nodes = [
    node("start", 80, {"type": "start", "title": "開始", "variables": [
        {"variable": "log_text", "label": "ログ", "type": "paragraph", "required": True, "max_length": 20000,
         "options": [], "placeholder": "", "default": "", "hint": ""}]}),
    node("escape", 380, {"type": "code", "title": "コード（JSON 用にエスケープする）", "code_language": "python3",
                         "code": code("escape_text.py"),
                         "variables": [{"variable": "text", "value_selector": ["start", "log_text"], "value_type": "string"}],
                         "outputs": {"json_text": {"type": "string", "children": None}}}),
    node("rasa", 680, {"type": "http-request", "title": "HTTP リクエスト（log-rasa）", "variables": [],
                       "method": "post", "url": "http://log-rasa:5005/model/parse",
                       "authorization": {"type": "no-auth", "config": None}, "headers": "", "params": "",
                       "body": {"type": "json", "data": [{"id": "key-value-1", "type": "text", "key": "",
                                                          "value": '{"text": {{#escape.json_text#}}}'}]},
                       "ssl_verify": True,
                       "timeout": {"max_connect_timeout": 0, "max_read_timeout": 0, "max_write_timeout": 0},
                       "retry_config": {"retry_enabled": False, "max_retries": 1, "retry_interval": 100}}),
    node("stage1", 980, {"type": "code", "title": "Stage1: ログが1つか?（Rasa のルールベース）", "code_language": "python3",
                         "code": code("stage1.py"),
                         "variables": [{"variable": "body", "value_selector": ["rasa", "body"], "value_type": "string"}],
                         "outputs": {"is_question": {"type": "string", "children": None},
                                     "refusal_message": {"type": "string", "children": None},
                                     "session_count": {"type": "number", "children": None},
                                     "sessions": {"type": "array[string]", "children": None}}}),
    node("check", 1280, {"type": "if-else", "title": "ログとして妥当か？", "isInIteration": False, "isInLoop": False,
                         "cases": [{"case_id": "is_question", "logical_operator": "and", "conditions": [
                             {"id": "c_is_question", "varType": "string", "variable_selector": ["stage1", "is_question"],
                              "comparison_operator": "is", "value": "yes"}]}]}),
    node("end_refusal", 1580, {"type": "end", "title": "終了（演習問題なので断る）", "outputs": [
        {"variable": "result", "value_selector": ["stage1", "refusal_message"], "value_type": "string"}]}),
    node("end_stage1", 1580, {"type": "end", "title": "終了（Stage1 の結果。ここを Stage2 につなぎ替える）", "outputs": [
        {"variable": "is_question", "value_selector": ["stage1", "is_question"], "value_type": "string"},
        {"variable": "session_count", "value_selector": ["stage1", "session_count"], "value_type": "number"},
        {"variable": "sessions", "value_selector": ["stage1", "sessions"], "value_type": "array[string]"}]}),
]
nodes[-1]["position"] = nodes[-1]["positionAbsolute"] = {"x": 1580, "y": 440}
edges = [
    edge("start", "escape", "start", "code"),
    edge("escape", "rasa", "code", "http-request"),
    edge("rasa", "stage1", "http-request", "code"),
    edge("stage1", "check", "code", "if-else"),
    edge("check", "end_refusal", "if-else", "end", "is_question"),
    edge("check", "end_stage1", "if-else", "end", "false"),
]
dsl = {
    "app": {"name": "Stage1 ログが1つか（Rasa）", "mode": "workflow", "icon": "🧾", "icon_type": "emoji",
            "icon_background": "#E0F2FE", "use_icon_as_answer_icon": False,
            "description": "チーム14 Stage1。log-rasa（正規表現だけの Rasa）で、ログか演習問題かを判定し、セッションに分ける。v1 と同じ出力。"},
    "dependencies": [],
    "kind": "app",
    "version": "0.3.1",
    "workflow": {"conversation_variables": [], "environment_variables": [],
                 "features": {"file_upload": {"enabled": False}, "opening_statement": "", "retriever_resource": {"enabled": False},
                              "sensitive_word_avoidance": {"enabled": False}, "speech_to_text": {"enabled": False},
                              "suggested_questions": [], "suggested_questions_after_answer": {"enabled": False},
                              "text_to_speech": {"enabled": False, "language": "", "voice": ""}},
                 "graph": {"nodes": nodes, "edges": edges, "viewport": {"x": 0, "y": 0, "zoom": 0.7}}},
}
out = HERE / "dify" / "stage2_workflow.yml"
out.write_text(json.dumps(dsl, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("作りました:", out.relative_to(HERE))
