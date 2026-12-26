import re

# SYSTEM プロンプトの「--- worksheetテンプレート ---」以降と同じ文字列にする。
# 本物のテンプレートに差し替えるときは、ここも同じものに置き換える。
TEMPLATE = """__TEMPLATE__"""


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _is_separator_row(cells):
    # ヘッダー行の下の「|---|---:|...|」のような区切り行
    return bool(cells) and all(re.match(r"^:?-{1,}:?$", c) for c in cells)


def _scan(text):
    """md を1行ずつたどり、「- 項目: 値」「表の行」「記入欄:」を見出しごとに集める。

    表の行は、見出しの出現順(heading_idx)と、1列目のセルの値ごとの出現回数
    (occurrence)を組にしてキーにする。これにより:
    - 発話文・テスト名(T1など)のように1列目に意味のある値が入っている表は、
      その値をそのままキーとして使える(行の並び順がLLMの出力でずれても対応が崩れない)。
    - Step3の「会話」列のように同じ値(例: 2)が複数行にまたがる表でも、
      出現回数で区別できるので、別の行のデータと混ざらない。
    - 見出しごとにキーの集合を分けるので、同じキー(例: 整数の1・2・3)を使う表が
      文書内に複数あっても、互いのデータが混ざらない。
    """
    items, tables, occurrence, fills = {}, {}, {}, []
    heading_idx = -1
    in_table = False
    saw_header = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            heading_idx += 1
            in_table = saw_header = False
            continue
        if s.startswith("|"):
            cells = _cells(line)
            if not in_table:
                # 表の最初の行(ヘッダー)。見出し・チェックボックスと同じく中身は使わない
                in_table = saw_header = True
                continue
            if saw_header:
                saw_header = False
                if _is_separator_row(cells):
                    continue
            occ = occurrence.setdefault(heading_idx, {})
            idx = occ.get(cells[0], 0)
            occ[cells[0]] = idx + 1
            key = (cells[0], idx)
            tables.setdefault(heading_idx, {}).setdefault(key, cells)
            continue
        in_table = False
        m = re.match(r"^- ([^\[\]:：]+?)[:：]\s*(.*)$", s)
        if m and m.group(1) not in items:
            items[m.group(1)] = m.group(2).strip()
            continue
        m = re.match(r"^記入欄[:：]\s*(.*)$", s)
        if m:
            fills.append(m.group(1).strip())
    return items, tables, fills


def main(text: str) -> dict:
    out = text.strip()
    out = re.sub(r"^```[a-z]*\n|\n```$", "", out)

    items, tables, fills = _scan(out)

    # テンプレートを1行ずつたどり、空欄にだけ値を入れる。見出し・項目名・表の行数・
    # 列数・チェックボックスはテンプレートから取るので、LLMが崩しても元に戻る。
    result = []
    heading_idx = -1
    in_table = False
    saw_header = False
    occurrence = {}
    fill_i = 0
    for line in TEMPLATE.splitlines():
        s = line.strip()
        if s.startswith("#"):
            heading_idx += 1
            in_table = saw_header = False
            result.append(line)
            continue
        if s.startswith("|"):
            cells = _cells(line)
            if not in_table:
                in_table = saw_header = True
                result.append(line)
                continue
            if saw_header:
                saw_header = False
                if _is_separator_row(cells):
                    result.append(line)
                    continue
            occ = occurrence.setdefault(heading_idx, {})
            idx = occ.get(cells[0], 0)
            occ[cells[0]] = idx + 1
            key = (cells[0], idx)
            n = len(cells)
            row = tables.get(heading_idx, {}).get(key)
            # 1列目(行の意味を決めるキー)は常にテンプレートの値を使う。LLMの出力がそれ以外の
            # 列をどう崩していても、1列目さえ一致すれば正しい行にデータを入れられる。
            row_cells = [cells[0]] + list(row[1:]) if row else cells
            row_cells = (row_cells + [""] * n)[:n]
            result.append("|" + "|".join(f" {c} " if c else " " for c in row_cells) + "|")
            continue
        in_table = False
        m = re.match(r"^(\s*- )([^\[\]:]+?):\s*$", line)
        if m:
            val = items.get(m.group(2), "")
            result.append(f"{m.group(1)}{m.group(2)}: {val}".rstrip(" ") if val else line)
            continue
        m = re.match(r"^(\s*)記入欄:\s*$", line)
        if m:
            val = fills[fill_i] if fill_i < len(fills) else ""
            fill_i += 1
            result.append(f"{m.group(1)}記入欄: {val}".rstrip(" "))
            continue
        result.append(line)

    return {"text": "\n".join(result) + "\n"}
