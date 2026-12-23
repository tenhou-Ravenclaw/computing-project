# Stage1 を確かめるスクリプト。入力ごとに、チームの v1（reference/v1_stage1.py）と
# 新しい Stage1（escape_text.py → Rasa → stage1.py）の両方にかけ、4つの出力が同じかを比べる。
#
# 使い方:
#   python3 check_rules.py tests/*.txt                 Rasa を動かさずに（Rasa と同じ正規表現をここで実行する）
#   python3 check_rules.py --url http://localhost:5006/model/parse tests/*.txt    動いている Rasa で
#   python3 check_rules.py --fuzz 2000                 ランダムに作った入力で比べる（--url と一緒に使える）
#
# ファイル名の最初が期待する結果: question_… は is_question=yes、log<N>_… は is_question=no でセッションが N 個。
import json
import pathlib
import random
import re
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "dify"))
sys.path.insert(0, str(HERE / "reference"))
from escape_text import main as escape_text  # noqa: E402
from stage1 import main as stage1  # noqa: E402
from v1_stage1 import main as v1_stage1  # noqa: E402
from v1_stage2 import main as v1_stage2  # noqa: E402


def load_patterns():
    # PyYAML が無い Mac でも動くように、nlu.yml の「- regex:」の部分だけを自分で読む。
    # Rasa と同じく、例の行の前後の空白は消す。
    patterns, name = [], None
    for line in (HERE / "data" / "nlu.yml").read_text(encoding="utf-8").splitlines():
        if line.startswith("- "):
            name = line[len("- regex:"):].strip() if line.startswith("- regex:") else None
        elif name and line.startswith("    - "):
            patterns.append((name, line[len("    - "):].strip()))
    return patterns


def parse_local(body, patterns):
    # Rasa の /model/parse と同じように、前後の空白を消してから、正規表現ごとに全部の一致を取り出す
    text = json.loads(body)["text"].strip()
    entities = [{"entity": name, "start": m.start(), "end": m.end(), "value": m.group(0),
                 "extractor": "RegexEntityExtractor"}
                for name, pattern in patterns for m in re.finditer(pattern, text)]
    return json.dumps({"text": text, "intent": {"name": None}, "entities": entities}, ensure_ascii=False)


def parse_rasa(body, url):
    req = urllib.request.Request(url, data=body.encode("utf-8"), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def run(log_text, parse):
    # Dify と同じ順番: エスケープ → JSON のボディ → Rasa → Stage1
    body = '{"text": %s}' % escape_text(log_text)["json_text"]
    assert json.loads(body)["text"].endswith(log_text), "エスケープの前後で文字列が変わった"
    return stage1(parse(body))


def expected(path):
    head = pathlib.Path(path).name.split("_")[0]
    if head == "question":
        return lambda r: r["is_question"] == "yes"
    m = re.fullmatch(r"log(\d+)", head)
    if m:
        return lambda r: r["is_question"] == "no" and r["session_count"] == int(m.group(1))
    return lambda r: True


FRAGMENTS = [
    "$ ls", "$", "$ ", "> ", ">", "User: こんにちは", "user: x", "Bot: はい", "ユーザー:", "ボット:", "===",
    "=== セッション2 ===", "===セッション===", "==== セッション 12 ====", "---", "----", " --- ", "--", "-- -",
    "2026-11-18 13:02 第9回 Step2", "2026-1-8", "２０２６-１１-１８", "実行結果:", "コマンド:", "問3", "問題1",
    "次の問いに答えよ", "説明せよ。", "？", "?", "\n", "\n", "\n", "\r\n", "  ", "\t", "　", "\x0b", "\x1c",
    "/home/aa", "/greet", "#", "あいう", "a" * 60, "。", "|---|---|", '"', "\\", "{", "}",
]


def fuzz_inputs(n, seed=2026):
    rnd = random.Random(seed)
    for _ in range(n):
        yield "".join(rnd.choice(FRAGMENTS) for _ in range(rnd.randint(0, 40)))


def main(args):
    url = None
    if args[:1] == ["--url"]:
        url, args = args[1], args[2:]
    fuzz = 0
    if args[:1] == ["--fuzz"]:
        fuzz, args = int(args[1]), args[2:]
    patterns = load_patterns()
    parse = (lambda b: parse_rasa(b, url)) if url else (lambda b: parse_local(b, patterns))

    failed = total = 0
    for path in args:
        with open(path, encoding="utf-8", newline="") as f:  # 改行を変換せずに読む
            text = f.read()
        new, old = run(text, parse), v1_stage1(text)
        ok = new == old and expected(path)(new)
        total += 1
        failed += not ok
        mode = v1_stage2(new["session_count"], new["sessions"])["request_mode"]
        print(f"{'OK' if ok else 'NG'} {path}: is_question={new['is_question']} session_count={new['session_count']} "
              f"（Stage2: {mode}）{'' if new == old else '  ← v1 と違う: ' + json.dumps(old, ensure_ascii=False)[:200]}")
    for text in fuzz_inputs(fuzz):
        new, old = run(text, parse), v1_stage1(text)
        total += 1
        if new != old:
            failed += 1
            if failed <= 5:
                print("NG（v1 と違う）", json.dumps(text, ensure_ascii=False)[:300])
                print("   新:", json.dumps(new, ensure_ascii=False)[:300])
                print("   v1:", json.dumps(old, ensure_ascii=False)[:300])
    if fuzz:
        print(f"ランダムな入力 {fuzz} 個を v1 と比べた")
    print(f"{total - failed}/{total} OK")
    return 1 if failed or not total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
