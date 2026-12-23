# Dify の「コード」ノード: Stage1: ログが1つか?（Rasa のルールベース）
#
# HTTP リクエスト（log-rasa）の答えを読み、チームの v1（reference/v1_stage1.py）と同じ4つの値を出す。
#   ログか演習問題か … Rasa が見つけた log_marker・question_marker の有無で、v1 と同じ条件で決める
#   セッションの分割 … Rasa が見つけた session_sep の位置で切る
#
# 入力変数:  body   … 「HTTP リクエスト（log-rasa）」の body（String）
# 出力変数:  is_question      (String)        … "yes" / "no"
#           refusal_message  (String)        … is_question が "yes" のときだけ案内文
#           session_count    (Number)
#           sessions         (Array[String])
import json

PREFIX = "#\n"  # escape_text.py が先頭に付けた行（同じものにする）

REFUSAL_MESSAGE = (
    "この入力は演習の課題文そのものに見えます。この Bot は第1～8回の演習の"
    "ログ（コマンド履歴や Rasa/Dify ボットとのやりとり）を worksheet に書き写す手伝いを"
    "するものであり、課題の答えを直接出すことはしません。\n"
    "演習を実際にやったときのログ（コマンド実行履歴や、ボットとの会話の記録）を"
    "貼り付けてください。"
)


def main(body: str) -> dict:
    data = json.loads(body)
    # Rasa は前後の空白を消した文字を返し、entity の位置はその文字で数える
    raw = data.get("text") or ""
    if raw.startswith(PREFIX):
        raw, shift = raw[len(PREFIX):], len(PREFIX)
    elif raw == PREFIX.strip():  # 空白だけのログのときは、付けた行の改行まで消される
        raw, shift = "", len(raw)
    else:
        raise ValueError("Rasa の答えが、escape_text.py の付けた行で始まっていません。ノードのつなぎ方を確かめてください。")

    # v1 と同じく、前後の空白を除いた部分（text）だけを見る
    text = raw.strip()
    lead = len(raw) - len(raw.lstrip())
    inside = (lead, lead + len(text))

    spans = {"log_marker": [], "question_marker": [], "session_sep": []}
    for e in data.get("entities") or []:
        name = e.get("entity")
        if name in spans:
            spans[name].append((e["start"] - shift, e["end"] - shift))

    def found(name):
        return any(inside[0] <= s and e <= inside[1] for s, e in spans[name])

    has_log_marker = found("log_marker")
    has_question_marker = found("question_marker")
    ends_like_question = text.rstrip().endswith(("?", "？"))
    looks_like_question = (not has_log_marker) and (has_question_marker or (len(text) < 200 and ends_like_question))

    # 区切りの行の位置で切る（重なった一致は使わない）
    parts, pos = [], 0
    for s, e in sorted(spans["session_sep"]):
        if s < pos:
            continue
        parts.append(raw[pos:s])
        pos = e
    parts.append(raw[pos:])
    sessions = [p.strip() for p in parts if p.strip()]
    if not sessions:
        sessions = [text] if text else [""]

    return {
        "is_question": "yes" if looks_like_question else "no",
        "refusal_message": REFUSAL_MESSAGE if looks_like_question else "",
        "session_count": len(sessions),
        "sessions": sessions,
    }
