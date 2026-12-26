"""results/ の出力が、テンプレートの骨組み（見出し・項目名・表の行数・チェックボックス）と一致するかを調べる。
後処理（code/stage3_fix.py）をかけた場合の結果も並べて出す。

  python3 check_structure.py            # results/v1〜v4系（プレースホルダー版）をすべて

skeleton()による骨組み比較は、表の行を"| row |"という同じ文字列に潰してしまうため、
行の中身が空白化していたり、別の表のデータと入れ替わっていたりしても見分けが付かない
（本物の第9回worksheet.mdに差し替えたときに実際に見つかった種類のバグ。詳しくは
stage1-4_real_worksheet_report.md参照）。validate_cells()は見出し単位で表を取り出し、
行数・列数・1列目(キー)がテンプレートと一致しているか、他の表の行とまるごと同じ内容に
なっていないか(取り違えの疑い)を調べる、より厳密なチェック。
"""
import glob, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
tmpl = open("prompts/system_v4.txt").read().split("--- worksheetテンプレート ---\n", 1)[1].rstrip("\n")
ns = {}; exec(open("code/stage3_fix.py").read().replace("__TEMPLATE__", tmpl), ns)

def skeleton(s):  # 値を消した骨組み
    # 表のデータ行は(1列目が整数かどうかに関係なく)構造的に見分けて"| row |"に潰す。
    # ヘッダー行・区切り行はそのまま残す(見出しや列の意味が変わっていないかも比較するため)。
    out = []
    in_table = saw_header = False
    for l in s.strip().splitlines():
        ls = l.strip()
        if ls.startswith("#"):
            in_table = saw_header = False
            out.append(l)
            continue
        if ls.startswith("|"):
            cells = _cells(l)
            if not in_table:
                in_table = saw_header = True
                out.append(l)
                continue
            if saw_header:
                saw_header = False
                if _is_separator_row(cells):
                    out.append(l)
                    continue
            out.append("| row |")
            continue
        in_table = False
        l = re.sub(r"^(\s*- [^\[\]:]+?):.*$", r"\1:", l)
        l = re.sub(r"^(\s*記入欄:).*$", r"\1", l)
        out.append(l)
    return out


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _is_separator_row(cells):
    return bool(cells) and all(re.match(r"^:?-{1,}:?$", c) for c in cells)


def _table_rows(text):
    """見出しの出現順(heading_idx)ごとに、表のデータ行(ヘッダー・区切り行を除く)を集める。
    戻り値: {heading_idx: [cells, cells, ...]}"""
    tables = {}
    heading_idx = -1
    in_table = saw_header = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            heading_idx += 1
            in_table = saw_header = False
            continue
        if s.startswith("|"):
            cells = _cells(line)
            if not in_table:
                in_table = saw_header = True
                continue
            if saw_header:
                saw_header = False
                if _is_separator_row(cells):
                    continue
            tables.setdefault(heading_idx, []).append(cells)
            continue
        in_table = False
    return tables


def validate_cells(template, fixed):
    """表のセルが、対応する行・列の意味(テンプレートの形)と一致しているかを調べる。
    戻り値: 問題点の文字列のリスト(空なら問題なし)。"""
    t_tables, f_tables = _table_rows(template), _table_rows(fixed)
    problems = []
    seen = {}  # 1列目を除くデータの内容 -> (heading_idx, row_i)。表の取り違え検出用。
    for heading_idx, t_rows in t_tables.items():
        f_rows = f_tables.get(heading_idx, [])
        if len(f_rows) != len(t_rows):
            problems.append(f"見出し{heading_idx}番目の表: 行数が{len(t_rows)}→{len(f_rows)}に変わった")
            continue
        for row_i, (t_cells, f_cells) in enumerate(zip(t_rows, f_rows)):
            if len(f_cells) != len(t_cells):
                problems.append(f"見出し{heading_idx}番目の表の{row_i + 1}行目: 列数が{len(t_cells)}→{len(f_cells)}に変わった")
                continue
            if f_cells[0] != t_cells[0]:
                problems.append(
                    f"見出し{heading_idx}番目の表の{row_i + 1}行目: 1列目が"
                    f"'{t_cells[0]}'→'{f_cells[0]}'に変わった(別の行のデータと入れ替わった疑い)"
                )
            data = tuple(f_cells[1:])
            if any(c.strip() for c in data):
                dup = seen.get(data)
                if dup is not None and dup[0] != heading_idx:
                    problems.append(
                        f"見出し{heading_idx}番目の表の{row_i + 1}行目が、"
                        f"見出し{dup[0]}番目の表の{dup[1] + 1}行目と同じ内容になっている(表の取り違えの疑い)"
                    )
                seen.setdefault(data, (heading_idx, row_i))
    return problems


if __name__ == "__main__":
    want = skeleton(tmpl)
    # v1〜v4系はこのテンプレート(system_v4.txtのプレースホルダー)を使っている。
    # v5_simulated(本物のworksheet.mdが別テンプレート)はここでは比較対象にしない。
    for f in sorted(glob.glob(sys.argv[1] if len(sys.argv) > 1 else "results/v[1-4]*/*.md")):
        raw = open(f).read()
        fixed = ns["main"](raw)["text"]
        problems = validate_cells(tmpl, fixed)
        cell_status = "OK" if not problems else f"NG({'; '.join(problems)})"
        print(
            f"{f:34} そのまま={'OK' if skeleton(raw) == want else 'NG'}  "
            f"後処理後={'OK' if skeleton(fixed) == want else 'NG'}  セル検証={cell_status}"
        )
