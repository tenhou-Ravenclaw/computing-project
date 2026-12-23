# チームの v1 の Stage1 のコードノード（docs/team/01_stage1.md から一字一句そのまま取り出したもの）。
# 新しい Stage1（Rasa + dify/stage1.py）がこれと同じ結果を出すかを、check_rules.py で比べる。
# このファイルは書き換えない。
import re

QUESTION_MARKERS = [
    "問1", "問2", "問3", "問4",
    "次の問いに答えよ", "正しい答えを選べ", "空欄を埋めよ",
    "出力を答えよ", "この関数は何を返すか", "次のコードの実行結果",
    "次の文を日本語に訳せ",
]
LOG_MARKERS = ["$ ", "> ", "User:", "Bot:", "ユーザー:", "ボット:", "===", "---", "実行結果:", "コマンド:"]


def main(log_text: str) -> dict:
    # Stage1（ルールベース）: 入力が「演習ログ」か「演習問題の直接の貼り付け」かを判定し、
    # ログを複数セッションに分割する。Rasa の意図分類ではなく、構造チェックなので
    # ここでは Code ノードでの文字列判定にしている（設計仕様書を参照）。
    text = (log_text or "").strip()

    has_log_marker = any(m in text for m in LOG_MARKERS) or bool(re.search(r"\d{4}-\d{2}-\d{2}", text))
    has_question_marker = any(m in text for m in QUESTION_MARKERS)
    ends_like_question = text.rstrip().endswith(("?", "？"))
    looks_like_question = (not has_log_marker) and (has_question_marker or (len(text) < 200 and ends_like_question))

    parts = re.split(r"(?m)^\s*(?:===+\s*セッション\s*\d*\s*===+|---+)\s*$", text)
    sessions = [p.strip() for p in parts if p.strip()]
    if not sessions:
        sessions = [text] if text else [""]

    refusal_message = (
        "この入力は演習の課題文そのものに見えます。この Bot は第1～8回の演習の"
        "ログ（コマンド履歴や Rasa/Dify ボットとのやりとり）を worksheet に書き写す手伝いを"
        "するものであり、課題の答えを直接出すことはしません。\n"
        "演習を実際にやったときのログ（コマンド実行履歴や、ボットとの会話の記録）を"
        "貼り付けてください。"
    ) if looks_like_question else ""

    return {
        "is_question": "yes" if looks_like_question else "no",
        "refusal_message": refusal_message,
        "session_count": len(sessions),
        "sessions": sessions,
    }
