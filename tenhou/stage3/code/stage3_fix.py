import re

# SYSTEM プロンプトの「--- worksheetテンプレート ---」以降と同じ文字列にする。
# 本物のテンプレートに差し替えるときは、ここも同じものに置き換える。
TEMPLATE = """__TEMPLATE__"""


def main(text: str) -> dict:
    out = text.strip()
    out = re.sub(r"^```[a-z]*\n|\n```$", "", out)
    lines = out.splitlines()

    # LLM の出力から「- 項目: 値」と表の行と「記入欄:」を拾う（全角の「：」も受け付ける）
    items, rows, fills = {}, {}, []
    for line in lines:
        m = re.match(r"^\s*- ([^\[\]:：]+?)[:：]\s*(.*)$", line)
        if m and m.group(1) not in items:
            items[m.group(1)] = m.group(2).strip()
        m = re.match(r"^\|\s*(\d+)\s*\|", line)
        if m and m.group(1) not in rows:
            rows[m.group(1)] = line.strip()
        m = re.match(r"^\s*記入欄[:：]\s*(.*)$", line)
        if m:
            fills.append(m.group(1).strip())

    # テンプレートを1行ずつたどり、空欄にだけ値を入れる
    result, fill_i = [], 0
    for line in TEMPLATE.splitlines():
        m = re.match(r"^(\s*- )([^\[\]:]+?):\s*$", line)
        if m:
            val = items.get(m.group(2), "")
            result.append(f"{m.group(1)}{m.group(2)}: {val}".rstrip(" ") if val else line)
            continue
        m = re.match(r"^\|\s*(\d+)\s*\|", line)
        if m:
            row = rows.get(m.group(1), line)
            cells = [c.strip() for c in row.strip("|").split("|")]
            n = line.count("|") - 1
            cells = (cells + [""] * n)[:n]
            result.append("|" + "|".join(f" {c} " if c else " " for c in cells) + "|")
            continue
        m = re.match(r"^(\s*)記入欄:\s*$", line)
        if m:
            val = fills[fill_i] if fill_i < len(fills) else ""
            fill_i += 1
            result.append(f"{m.group(1)}記入欄: {val}".rstrip(" "))
            continue
        result.append(line)

    return {"text": "\n".join(result) + "\n"}
