"""results/ の出力が、テンプレートの骨組み（見出し・項目名・表の行数・チェックボックス）と一致するかを調べる。
後処理（code/stage3_fix.py）をかけた場合の結果も並べて出す。

  python3 check_structure.py            # results/v*/*.md をすべて
"""
import glob, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
tmpl = open("prompts/system_v4.txt").read().split("--- worksheetテンプレート ---\n", 1)[1].rstrip("\n")
ns = {}; exec(open("code/stage3_fix.py").read().replace("__TEMPLATE__", tmpl), ns)

def skeleton(s):  # 値を消した骨組み
    out = []
    for l in s.strip().splitlines():
        l = re.sub(r"^(\s*- [^\[\]:]+?):.*$", r"\1:", l)
        l = re.sub(r"^(\s*記入欄:).*$", r"\1", l)
        if re.match(r"^\|\s*\d+\s*\|", l): l = "| row |"
        out.append(l)
    return out

want = skeleton(tmpl)
for f in sorted(glob.glob(sys.argv[1] if len(sys.argv) > 1 else "results/v*/*.md")):
    raw = open(f).read()
    print(f"{f:34} そのまま={'OK' if skeleton(raw) == want else 'NG'}  後処理後={'OK' if skeleton(ns['main'](raw)['text']) == want else 'NG'}")
