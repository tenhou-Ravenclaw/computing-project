"""Stage1〜4を、本物の第9回worksheet.md(system_v5.txt)で実際につないで通す結合テスト。

  cd integration && python3 -m pytest -v

test_pipeline_integration.py はプレースホルダーテンプレート(system_v4.txt)でのStage1〜4の
配線を確認する既存のテスト。このファイルは、本物のworksheet.md(第9回・Rasa/LLM比較演習)に
差し替えたときに、以下がそれぞれ正しく動くかを確認する。

1. 現実的な分量(Step0〜5、10発話、T1〜T6)の実験結果メモが、Stage2の文字数上限
   (MAX_CHARS_PER_SESSION=6000)で切り捨てられずにStage3まで届くこと。
2. Stage3の後処理(code/stage3_fix.py)が、本物のworksheet.mdが持つ7つの表
   (Step1, 2, 3, 4-1, 4-2, 4-3, 5。1列目は整数ではなく発話文・T1〜T6・会話番号)を
   どれも正しく埋められること。特にStep3(会話番号が2,2,2と重複する表)とStep4-2
   (整数キー1,2,3だがStep3と同じ番号を使う別の表)が、お互いのデータで汚染されないこと。
3. 課題の直接の設問・課題の指示文が、Stage1で正しく拒否されること。

Stage3本体はLLM呼び出しなので、tenhou/stage3/results/v5_simulated/test_full_session.md
(system_v5.txtの指示に忠実に全項目を埋めたとした場合の想定出力。実際のLLM応答ではない。
詳しくはそのディレクトリのREADME参照)を本物のStage3の出力として使う。
"""
import importlib.util
import pathlib
import unittest

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE = pathlib.Path(__file__).resolve().parent


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stage1 = load_module(ROOT / "hira" / "stage1.py", "integration_real_hira_stage1").main
stage2 = load_module(
    ROOT / "horiike" / "stage2_workflow" / "reference" / "v1_stage2.py", "integration_real_v1_stage2"
).main
stage4_check = load_module(
    ROOT / "shironegi" / "stage4_check.py", "integration_real_shironegi_stage4_check"
)


def load_stage3_fix(version):
    base = ROOT / "tenhou" / "stage3"
    system = (base / "prompts" / f"system_{version}.txt").read_text(encoding="utf-8").replace("\r\n", "\n")
    template = system.split("--- worksheetテンプレート ---\n", 1)[1].rstrip("\n")
    src = (base / "code" / "stage3_fix.py").read_text(encoding="utf-8")
    escaped_template = template.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    namespace = {}
    exec(src.replace("__TEMPLATE__", escaped_template), namespace)
    return namespace["main"], template


stage3_fix_v5, REAL_TEMPLATE = load_stage3_fix("v5")

LOG_FULL_SESSION = (HERE / "tests" / "log_full_session.txt").read_text(encoding="utf-8")
LOG_TWO_SESSIONS = (HERE / "tests" / "log_two_sessions.txt").read_text(encoding="utf-8")
LOG_DIRECT_QUESTION = (HERE / "tests" / "log_direct_question.txt").read_text(encoding="utf-8")
LOG_ASSIGNMENT_DOC = (ROOT / "hira" / "tests" / "real_assignment_doc_week09.md").read_text(encoding="utf-8")

STAGE3_SIMULATED_OUTPUT = (
    ROOT / "tenhou" / "stage3" / "results" / "v5_simulated" / "test_full_session.md"
).read_text(encoding="utf-8")


class TestStage2DoesNotTruncateARealSession(unittest.TestCase):
    """本物の第9回Step0〜5相当のログ(4224字)が、Stage2の文字数上限で切り捨てられないこと。"""

    def test_full_session_log_survives_stage2_intact(self):
        s1 = stage1(LOG_FULL_SESSION)
        self.assertEqual(s1["is_question"], "no")
        self.assertEqual(s1["session_count"], 1)

        s2 = stage2(s1["session_count"], s1["sessions"])

        # 3000字のままなら切り捨てられていたが、6000字に上げたので全文がそのまま届く
        self.assertEqual(s2["combined_notes"], LOG_FULL_SESSION.strip())
        self.assertIn("Step5 第8回のBot", s2["combined_notes"])
        self.assertIn("メモ:", s2["combined_notes"])


class TestStage1ToStage2MultiSession(unittest.TestCase):
    def test_two_part_session_log_merges_into_one_request(self):
        s1 = stage1(LOG_TWO_SESSIONS)
        self.assertEqual(s1["is_question"], "no")
        self.assertEqual(s1["session_count"], 2)

        s2 = stage2(s1["session_count"], s1["sessions"])

        self.assertEqual(s2["request_mode"], "multiple")
        self.assertIn("--- セッション1 ---", s2["combined_notes"])
        self.assertIn("--- セッション2 ---", s2["combined_notes"])


class TestStage1RefusesQuestionsAndAssignmentDocs(unittest.TestCase):
    def test_direct_question_is_refused(self):
        self.assertEqual(stage1(LOG_DIRECT_QUESTION)["is_question"], "yes")

    def test_real_assignment_instructions_are_refused(self):
        # 設問調ではない、課題の指示文そのもの。ASSIGNMENT_DOC_MARKERSを追加する前は、
        # 投稿日・期限の日付でhas_log_markerがTrueになり素通りしていた。
        self.assertEqual(stage1(LOG_ASSIGNMENT_DOC)["is_question"], "yes")


class TestRealTemplateAllSevenTablesFillCorrectly(unittest.TestCase):
    """本物のworksheet.mdの7つの表(Step1, 2, 3, 4-1, 4-2, 4-3, 5)が、
    Stage3の後処理を実際に通して正しく埋まることを確認する。"""

    def setUp(self):
        self.fixed = stage3_fix_v5(STAGE3_SIMULATED_OUTPUT)["text"]

    def test_skeleton_matches_the_real_template(self):
        import sys

        sys.path.insert(0, str(ROOT / "tenhou" / "stage3"))
        import check_structure

        self.assertEqual(check_structure.skeleton(self.fixed), check_structure.skeleton(REAL_TEMPLATE))

    def test_no_cross_table_contamination(self):
        import sys

        sys.path.insert(0, str(ROOT / "tenhou" / "stage3"))
        import check_structure

        self.assertEqual(check_structure.validate_cells(REAL_TEMPLATE, self.fixed), [])

    def test_step2_core_table_is_filled_not_blank(self):
        step2 = self.fixed.split("## Step 2")[1].split("## Step 3")[0]
        self.assertIn("reserve_room (0.95)", step2)
        self.assertIn("nlu_fallback (0.15)", step2)

    def test_step3_duplicate_conversation_rows_stay_distinct(self):
        step3 = self.fixed.split("## Step 3")[1].split("## Step 4")[0]
        self.assertIn("14時ですね", step3)
        self.assertIn("3人で、予約します", step3)

    def test_step4_subtables_are_independent_of_step3_and_each_other(self):
        step4 = self.fixed.split("## Step 4")[1].split("## Step 5")[0]
        before = step4.split("### 4-2")[0]
        fixes = step4.split("### 4-2")[1].split("### 4-3")[0]
        after = step4.split("### 4-3")[1]
        self.assertIn("T5", before)
        self.assertIn("API(日付変換処理なし)", before)
        self.assertIn("T5", after)
        self.assertIn("変わらずエラー", after)
        self.assertIn("nlu.ymlにcancelの例文を6個追加", fixes)
        self.assertNotIn("予約します", fixes)  # Step3の会話ログが紛れ込んでいない

    def test_zones_extracted_for_stage4_do_not_include_empty_discussion(self):
        # 考察(記入欄:)はこの版のプロンプトでも常に空のままなので、Stage4に渡しても
        # 「書かれた考察」として誤抽出されない(考察欄そのものは空リストの対象)
        zones = stage4_check.extract_zones(self.fixed)
        bodies = stage4_check.make_bodies(zones)
        self.assertEqual(len(bodies), len(zones))


if __name__ == "__main__":
    unittest.main()
