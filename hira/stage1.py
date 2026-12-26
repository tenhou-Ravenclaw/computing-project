import re

QUESTION_MARKERS = [
    "問1", "問2", "問3", "問4",
    "次の問いに答えよ", "正しい答えを選べ", "空欄を埋めよ",
    "出力を答えよ", "この関数は何を返すか", "次のコードの実行結果",
    "次の文を日本語に訳せ",
]
LOG_MARKERS = ["$ ", "> ", "User:", "Bot:", "ユーザー:", "ボット:", "===", "---", "実行結果:", "コマンド:"]
# 課題の指示文（Classroomの課題文そのもの）に特徴的な見出し・項目。「問1」のような
# 設問調ではなく、「次の内容を記録します」のような指示の形で書かれていることが多いため、
# QUESTION_MARKERSとは別に持つ。これらは課題の投稿日・期限など日付を含むことが多く、
# 日付パターンでhas_log_markerがTrueになって素通りしてしまう（実際の課題文で確認済み）ので、
# has_log_markerより先に判定する。
ASSIGNMENT_DOC_MARKERS = ["課題文", "提出物:", "配点:", "期限:", "投稿者:"]


def main(log_text: str) -> dict:
    # Stage1（ルールベース）: 入力が「演習ログ」か「演習問題の直接の貼り付け」かを判定し、
    # ログを複数セッションに分割する。Rasa の意図分類ではなく、構造チェックなので
    # ここでは Code ノードでの文字列判定にしている（設計仕様書を参照）。
    text = (log_text or "").strip()

    looks_like_assignment_doc = any(m in text for m in ASSIGNMENT_DOC_MARKERS)
    has_log_marker = any(m in text for m in LOG_MARKERS) or bool(re.search(r"\d{4}-\d{2}-\d{2}", text))
    has_question_marker = any(m in text for m in QUESTION_MARKERS)
    ends_like_question = text.rstrip().endswith(("?", "？"))
    looks_like_question = looks_like_assignment_doc or (
        (not has_log_marker) and (has_question_marker or (len(text) < 200 and ends_like_question))
    )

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
