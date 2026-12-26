"""Stage1「ログが1つか?」Codeノードのテスト。

stage1.py と同じフォルダで実行:  python -m pytest test_stage1.py -v
"""
import pathlib

import pytest

from stage1 import main

HERE = pathlib.Path(__file__).resolve().parent

SAMPLE_LOG = """2026-11-18 13:02 第9回 Step2 Rasa/LLM比較演習
$ cd ~/Documents/week09-dify-rasa
$ cat tests/step2.txt | head -3
学習室2を12月9日の13時から2人で予約したいです
図書館は何時から開いていますか
予約をキャンセルしたいです
User: 学習室2を12月9日の13時から2人で予約したいです
Rasa intent=reserve_room confidence=0.96 entities: date=12月9日, time=13時, people=2人, room=学習室2
Bot: 学習室2、12月9日13時から2人で、予約します。よろしいですか？"""

SAMPLE_QUESTION = (
    "問3. 次のRasaのNLU設定ファイル(config.yml)について、DIETClassifierの役割を説明し、\n"
    "confidenceが0.9を下回った場合にDify側でどのような分岐処理を書くべきか、具体的な\n"
    "ワークフローの設計を示して答えよ。"
)


# ---------- 出力の形 ----------
@pytest.mark.parametrize("text", [SAMPLE_LOG, SAMPLE_QUESTION, "", "   \n ", None])
def test_output_schema(text):
    r = main(text)
    assert set(r) == {"is_question", "refusal_message", "session_count", "sessions"}
    assert r["is_question"] in ("yes", "no")
    assert isinstance(r["refusal_message"], str)
    assert isinstance(r["session_count"], int)
    assert r["sessions"] and all(isinstance(s, str) for s in r["sessions"])
    assert r["session_count"] == len(r["sessions"])
    assert bool(r["refusal_message"]) == (r["is_question"] == "yes")


# ---------- ログは通す(false positive 防止) ----------
def test_sample_log_is_accepted():
    r = main(SAMPLE_LOG)
    assert r["is_question"] == "no"
    assert r["session_count"] == 1
    assert r["sessions"] == [SAMPLE_LOG]


@pytest.mark.parametrize("text", [
    "$ rasa train",
    "> docker compose up -d",
    "User: 図書館は何時から開いていますか？",
    "ユーザー: 予約できますか？",
    "ボット: よろしいですか？",
    "実行結果: OK",
    "コマンド: ls",
    "2026-11-18 予約できますか？",
    "> 予約できますか？",
    "Your input ->  予約をキャンセルしたいです",
    "PS C:\\work> rasa train",
    "  $ rasa test",
    "Rasa intent=reserve_room confidence=0.96",
    "$ cat memo.txt\n問1の確認用",
])
def test_log_like_input_is_accepted(text):
    assert main(text)["is_question"] == "no"


# ---------- 問題文は弾く(false negative 防止) ----------
@pytest.mark.parametrize("text", [
    SAMPLE_QUESTION,
    "次の問いに答えよ。Rasaとは何か。",
    "正しい答えを選べ。",
    "空欄を埋めよ。",
    "次のコードの実行結果を書きなさい。",
    "次の文を日本語に訳せ。",
    "DIETClassifierとは何ですか?",
    "DIETClassifierとは何ですか？",
])
def test_question_is_refused(text):
    r = main(text)
    assert r["is_question"] == "yes"
    assert "ログ" in r["refusal_message"]


# ---------- 課題の指示文(設問調ではない長文)も弾く ----------
def test_real_assignment_instructions_are_refused():
    # 第9回のClassroom課題文そのもの。設問調(「問1」等)ではなく、日付(投稿日・期限)を
    # 含むため、ASSIGNMENT_DOC_MARKERSを追加する前はhas_log_markerがTrueになって
    # 素通りしていた(結合検証で確認した実際の不具合)。
    text = (HERE / "tests" / "real_assignment_doc_week09.md").read_text(encoding="utf-8")
    r = main(text)
    assert r["is_question"] == "yes"
    assert "ログ" in r["refusal_message"]


@pytest.mark.parametrize("text", [
    "## 課題文\n\n第9回の実習を進めながら、配布starter内のworksheet.mdに結果を記録してください。",
    "提出物: worksheet.md",
    "配点: 5点",
    "期限: 2026-12-02 13:15",
])
def test_assignment_doc_markers_are_refused_even_with_dates(text):
    assert main(text)["is_question"] == "yes"


# ---------- 長さの境界(マーカーなし・「？」終わり) ----------
@pytest.mark.parametrize("length, expected", [(199, "yes"), (200, "no")])
def test_question_length_boundary(length, expected):
    assert main("あ" * (length - 1) + "？")["is_question"] == expected


# ---------- セッション分割 ----------
@pytest.mark.parametrize("sep", ["---", "-----", "=== セッション2 ===", "===セッション===", "  ---  "])
def test_split_by_separator(sep):
    r = main(f"$ echo a\n{sep}\n$ echo b")
    assert r["sessions"] == ["$ echo a", "$ echo b"]
    assert r["session_count"] == 2


def test_split_three_sessions_and_skip_empty_parts():
    text = "=== セッション1 ===\n$ a\n=== セッション2 ===\n$ b\n---\n---\n$ c\n---"
    assert main(text)["sessions"] == ["$ a", "$ b", "$ c"]


def test_split_with_crlf():
    assert main("$ a\r\n---\r\n$ b")["sessions"] == ["$ a", "$ b"]


@pytest.mark.parametrize("line", ["=== 3 passed in 0.12s ===", "--- a/config.yml", "$ ls --- x"])
def test_non_separator_lines_do_not_split(line):
    assert main(f"$ a\n{line}\nb")["session_count"] == 1


@pytest.mark.parametrize("text", ["", "  \n\t ", None])
def test_empty_input_returns_one_empty_session(text):
    r = main(text)
    assert r["sessions"] == [""]
    assert r["is_question"] == "no"


# ---------- 仕様書どおりの実装で通ってしまう問題文(仕様上の弱点) ----------
# strict=True: コードを直して弾けるようになると失敗扱いになるので、その時に印を外す。
def known_bug(text, reason):
    return pytest.param(text, marks=pytest.mark.xfail(strict=True, reason=reason), id=reason)


@pytest.mark.parametrize("text", [
    known_bug("DIETClassifierの役割を説明せよ。", "「説明せよ」がマーカーに無い"),
    known_bug("Rasaのintentとは何か答えよ。", "「答えよ」単独がマーカーに無い"),
    known_bug("問5. intentとentityの違いを述べよ。", "問5以降がマーカーに無い"),
    known_bug("問1. 次の設定の役割を答えよ。\n---", "区切り線だけでログ扱いになる"),
    known_bug("問2. 2026-11-18の演習で使ったintentを答えよ。", "日付だけでログ扱いになる"),
    known_bug("> 問3. DIETClassifierの役割を答えよ。", "引用記号だけでログ扱いになる"),
])
def test_known_false_negative(text):
    assert main(text)["is_question"] == "yes"
