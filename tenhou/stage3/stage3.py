"""Stage3 の検証用ワークフローを手元の Dify に作り、tests/ のメモを流す。

  python3 stage3.py build v1     # prompts/system_v1.txt で draft を作る（初回はアプリも作る）
  python3 stage3.py run v1       # tests/*.txt を流して results/v1/ に保存
  python3 stage3.py build v4 --fix  # LLM の後ろに後処理の Code ノード（code/stage3_fix.py）を付ける
  python3 stage3.py run v4 --fix    # results/v4_fix/ に保存

Stage2 はまだ無いので、開始ノードの入力 notes をそのまま combined_notes として返す
Code ノード（id: stage2）を代役に置く。こうすると USER プロンプトの
{{#stage2.combined_notes#}} を本番と同じ形で使える。
"""
import glob, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dify_build import *

HERE = os.path.dirname(os.path.abspath(__file__))
APP_ID_FILE = os.path.join(HERE, "app_id.txt")
APP_NAME = "Stage3検証（worksheet記入）"

def read(p): return open(os.path.join(HERE, p)).read()

def graph(ver, fix):
    system = read(f"prompts/system_{ver}.txt").rstrip("\n")
    stage2_src = "def main(notes: str) -> dict:\n    return {\"combined_notes\": notes}\n"
    nodes = [
        node("start", {"title": "開始", "type": "start", "variables": [
            {"variable": "notes", "label": "実験結果メモ", "type": "paragraph", "required": True, "max_length": 20000, "options": []}]}, 30, 250),
        node("stage2", code("Stage2の代役（入力をそのまま渡す）", {"notes": ["start", "notes"]}, stage2_src, {"combined_notes": "string"}), 330, 250),
        node("stage3_llm", llm("Stage3: 入力のログをmdに記入（LLM）", system, read("prompts/user.txt").rstrip("\n")), 630, 250),
    ]
    nodes[2]["data"]["model"]["completion_params"] = {"temperature": 0.1}
    if fix:
        # 後処理の Code ノードを id stage3 にして、Stage4 からは今までどおり stage3.text で読めるようにする
        template = system.split("--- worksheetテンプレート ---\n", 1)[1]
        src = read("code/stage3_fix.py").replace("__TEMPLATE__", template.replace("\\", "\\\\").replace('"""', '\\"\\"\\"'))
        nodes.append(node("stage3", code("Stage3: 表と項目をテンプレートどおりに戻す", {"text": ["stage3_llm", "text"]}, src, {"text": "string"}), 930, 250))
    last = "stage3" if fix else "stage3_llm"
    nodes.append(node("end", end({"text": [last, "text"]}), 1230 if fix else 930, 250))
    edges = [edge(a, b, nodes) for a, b in zip([n["id"] for n in nodes], [n["id"] for n in nodes][1:])]
    return nodes, edges

def build(ver, fix=False):
    login()
    nodes, edges = graph(ver, fix)
    if not os.path.exists(APP_ID_FILE):
        app_id = import_dsl(dsl(APP_NAME, "workflow", nodes, edges))
        open(APP_ID_FILE, "w").write(app_id)
        return
    app_id = open(APP_ID_FILE).read().strip()
    cur = req("GET", f"/apps/{app_id}/workflows/draft")
    req("POST", f"/apps/{app_id}/workflows/draft", {"graph": {"nodes": nodes, "edges": edges, "viewport": {"x": 0, "y": 0, "zoom": 0.8}},
        "features": cur.get("features", FEATURES), "conversation_variables": [], "hash": cur["hash"]})
    print("draft updated:", app_id, ver)

def run(ver, pattern="*"):
    login()
    app_id = open(APP_ID_FILE).read().strip()
    out = os.path.join(HERE, "results", ver); os.makedirs(out, exist_ok=True)
    for p in sorted(glob.glob(os.path.join(HERE, "tests", pattern + ".txt"))):
        name = os.path.splitext(os.path.basename(p))[0]
        t = time.time()
        fin, nodes = run_wf(app_id, {"notes": open(p).read()})
        text = (fin.get("outputs") or {}).get("text") or f"(失敗) {fin.get('error')}"
        open(os.path.join(out, name + ".md"), "w").write(text)
        print(f"== {name}  {time.time() - t:.1f}秒  status={fin.get('status')}")

if __name__ == "__main__":
    cmd, ver, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    fix = "--fix" in rest; rest = [a for a in rest if a != "--fix"]
    build(ver, fix) if cmd == "build" else run(ver + ("_fix" if fix else ""), *rest)
