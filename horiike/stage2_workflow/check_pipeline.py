# Stage1 → Stage2 → Stage3 → Stage4 を、Dify を使わずに通して確かめるスクリプト。
#   Stage1: escape_text.py → log-rasa → stage1.py（このフォルダ）
#   Stage2・Stage4: チームの v1 のコード（reference/、資料からそのまま）
#   Stage3: チームの v1 の指示文（reference/）で、kit のローカル LLM（local-llm、temperature 0.1）を呼ぶ
# 使い方（kit と log-rasa が動いているとき）: python3 check_pipeline.py tests/log1_example.txt tests/log2_session_sep.txt
import json
import pathlib
import sys
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "dify"))
sys.path.insert(0, str(HERE / "reference"))
from escape_text import main as escape_text  # noqa: E402
from stage1 import main as stage1  # noqa: E402
from v1_stage2 import main as stage2  # noqa: E402
from v1_stage4 import main as stage4  # noqa: E402

RASA = "http://localhost:5006/model/parse"
LLM = "http://127.0.0.1:8081/v1/chat/completions"
SYSTEM = (HERE / "reference" / "v1_stage3_system.txt").read_text(encoding="utf-8")
USER = (HERE / "reference" / "v1_stage3_user.txt").read_text(encoding="utf-8")


def post(url, payload, timeout):
    req = urllib.request.Request(url, data=payload.encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def stage3(combined_notes):
    body = {"model": "local-llm", "temperature": 0.1, "messages": [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": USER.replace("{{#stage2.combined_notes#}}", combined_notes)}]}
    return json.loads(post(LLM, json.dumps(body, ensure_ascii=False), 300))["choices"][0]["message"]["content"]


for path in sys.argv[1:]:
    log_text = pathlib.Path(path).read_text(encoding="utf-8")
    s1 = stage1(post(RASA, '{"text": %s}' % escape_text(log_text)["json_text"], 30))
    print(f"==== {path}")
    print(f"Stage1: is_question={s1['is_question']} session_count={s1['session_count']}")
    if s1["is_question"] == "yes":
        print("終了（回答拒否）:", s1["refusal_message"][:60], "…")
        continue
    s2 = stage2(s1["session_count"], s1["sessions"])
    print(f"Stage2: request_mode={s2['request_mode']} combined_notes={len(s2['combined_notes'])} 文字")
    t0 = time.time()
    text = stage3(s2["combined_notes"])
    print(f"Stage3: {time.time() - t0:.1f} 秒、{len(text)} 文字")
    s4 = stage4(text)
    print(f"Stage4: kousatsu_filled={s4['kousatsu_filled']}")
    print("---- 終了（記入済み worksheet）の result ----")
    print(s4["result"])
