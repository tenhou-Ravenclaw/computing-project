"""Dify の Console API で DSL を組み立てて import・実行する補助関数（第9回の tools/build.py から必要な部分を抜き出したもの）。"""
import json
from dify import *

def node(id, data, x, y):
    data.setdefault("desc", ""); data.setdefault("selected", False)
    return {"id": id, "type": "custom", "data": data, "position": {"x": x, "y": y}, "positionAbsolute": {"x": x, "y": y},
            "width": 244, "height": 100, "sourcePosition": "right", "targetPosition": "left", "selected": False}
def edge(s, t, nodes, h="source"):
    ty = {n["id"]: n["data"]["type"] for n in nodes}
    return {"id": f"{s}-{h}-{t}-target", "source": s, "sourceHandle": h, "target": t, "targetHandle": "target", "type": "custom",
            "zIndex": 0, "data": {"sourceType": ty[s], "targetType": ty[t], "isInIteration": False, "isInLoop": False}}
def llm(title, system, user):
    return {"title": title, "type": "llm", "context": {"enabled": False, "variable_selector": []},
            "model": {"provider": "langgenius/openai_api_compatible/openai_api_compatible", "name": "local-llm", "mode": "chat", "completion_params": {"temperature": 0}},
            "prompt_template": [{"role": "system", "text": system}, {"role": "user", "text": user}], "vision": {"enabled": False}}
def code(title, inputs, src, outputs):
    return {"title": title, "type": "code", "code_language": "python3", "code": src,
            "variables": [{"variable": k, "value_selector": v} for k, v in inputs.items()],
            "outputs": {k: {"type": t, "children": None} for k, t in outputs.items()}}
def end(outs):
    return {"title": "終了", "type": "end", "outputs": [{"variable": k, "value_selector": v} for k, v in outs.items()]}
def http(title, method, url, params="", body=None):
    return {"title": title, "type": "http-request", "method": method, "url": url, "authorization": {"type": "no-auth", "config": None},
            "headers": "", "params": params, "body": body or {"type": "none", "data": []},
            "timeout": {"max_connect_timeout": 0, "max_read_timeout": 0, "max_write_timeout": 0}, "ssl_verify": True,
            "retry_config": {"enabled": False, "max_retries": 3, "retry_interval": 100}}
FEATURES = {"file_upload": {"image": {"enabled": False}}, "opening_statement": "", "retriever_resource": {"enabled": False},
            "sensitive_word_avoidance": {"enabled": False}, "speech_to_text": {"enabled": False}, "suggested_questions": [],
            "suggested_questions_after_answer": {"enabled": False}, "text_to_speech": {"enabled": False, "language": "", "voice": ""}}
def dsl(name, mode, nodes, edges):
    return {"app": {"name": name, "mode": mode, "icon": "🤖", "icon_type": "emoji", "icon_background": "#FFEAD5", "description": "", "use_icon_as_answer_icon": False},
            "kind": "app", "version": "0.7.0", "dependencies": [],
            "workflow": {"conversation_variables": [], "environment_variables": [], "features": FEATURES,
                         "graph": {"nodes": nodes, "edges": edges, "viewport": {"x": 0, "y": 0, "zoom": 0.8}}, "rag_pipeline_variables": []}}
def import_yaml(text):
    r = req("POST", "/apps/imports", {"mode": "yaml-content", "yaml_content": text})
    if r.get("status") == "pending": r = req("POST", f"/apps/imports/{r['id']}/confirm", {})
    print("import:", r.get("status"), r.get("app_id"), r.get("error") or "")
    return r["app_id"]
def import_dsl(d): return import_yaml(json.dumps(d, ensure_ascii=False))
def run_wf(app_id, inputs):
    evs = sse(f"/apps/{app_id}/workflows/draft/run", {"inputs": inputs, "files": []})
    fin = [e for e in evs if e.get("event") == "workflow_finished"]
    nodes = {e["data"]["node_id"]: e["data"] for e in evs if e.get("event") == "node_finished"}
    return (fin[0]["data"] if fin else evs[-1]), nodes
