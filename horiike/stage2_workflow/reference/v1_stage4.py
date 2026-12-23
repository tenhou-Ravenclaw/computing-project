# チームの v1 の Stage4 のコードノード（docs/team/04_stage4.md から一字一句そのまま取り出したもの）。書き換えない。
import re

HEADER_TEXTS = [
    "得られた結果から何が言えるか:",
    "得られた結果から何が言えるか：",
    "実験条件を変えた場合に予想される影響:",
    "実験条件を変えた場合に予想される影響：",
]
LABEL_PREFIXES = ["記入欄:", "記入欄："]


def main(filled_md: str) -> dict:
    # Stage4（ルールベース・「考察が書かれていないか?」）: LLM が埋めた md の
    # 「## 考察」セクションから、テンプレートの定型文(見出し・「記入欄:」ラベル)を取り除いた
    # 「残り」が空かどうかだけを見る単純な文字列チェック。
    # 足りなければ先頭に警告を付けて返す（出力そのものはブロックしない）。
    text = filled_md or ""
    m = re.search(r"(?ms)^##\s*考察\s*$(.*?)(?=^##\s|\Z)", text)
    section = m.group(1) if m else ""

    residual_lines = []
    for raw_line in section.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = re.sub(r"^\d+\.\s*", "", line)
        if line in HEADER_TEXTS:
            continue
        rest = line
        for prefix in LABEL_PREFIXES:
            if line.startswith(prefix):
                rest = line[len(prefix):].strip()
                break
        if rest:
            residual_lines.append(rest)

    kousatsu_filled = "yes" if residual_lines else "no"
    warning = (
        "⚠️ 「考察」セクションが記入されていません。"
        "ログの情報が足りない可能性があります。"
        "自分で追記してください。\n\n"
    ) if kousatsu_filled == "no" else ""

    return {"result": warning + text, "kousatsu_filled": kousatsu_filled}
