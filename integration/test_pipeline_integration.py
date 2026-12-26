"""Stage1(hira) → Stage2 → Stage3(tenhou) → Stage4(shironegi) を実際につないで呼ぶ結合テスト。

  cd integration && python3 -m pytest -v

（pytest専用。既知のバグをpytest.mark.xfailで固定しているテストがあるため、
  python3 -m unittest discover では該当テストがマーカー無視で失敗する。CIもpytestのみを使う）

本物の Dify / LLM / Rasa は呼ばない。各メンバーの実装は別々のフォルダにあり、
「Stage1の出力をそのままStage2に渡せるか」のような入出力の整合性は
ドキュメントだけでは保証されていないので、ここで実際に import して確かめる。

わかったこと（結合してはじめて分かった入出力のズレ）:

1. Stage1→Stage2 はそのままつながる。hira/stage1.py の main() が返す
   {"session_count": int, "sessions": [str, ...]} は、Stage2 の
   main(session_count, sessions) にそのまま渡せる。キー名・型とも一致。

2. Stage2 は単体の Python モジュールとして存在しない。
   kishinon の実装は Dify からエクスポートした YAML
   （kishinon/Stage2_...yml）の中の Code ノードの文字列としてしか存在せず、
   import できる .py ファイルが無い。ここでは代わりに
   horiike/stage2_workflow/reference/v1_stage2.py を使う。
   これは「チームの v1 のコードそのまま」であり、
   kishinon/test_stage2.py の test_single / test_multiple / test_length_limit が
   Dify 上の実際の Stage2 ノードと入出力が一致することを個別に確認している
   （同じ MAX_CHARS_PER_SESSION=3000、同じ combined_notes の組み方）ため、
   代用として妥当と判断した。kishinon フォルダ自体は変更していない。

3. Stage3 の実装はほぼ丸ごと LLM 呼び出しで、Python 関数としては呼べない。
   tenhou が Python で書いたのは後処理（code/stage3_fix.py、
   LLMの出力をテンプレートどおりに戻す）だけ。ここでは「本物の Dify API は
   叩かない」という方針に合わせ、tenhou が実際に記録した過去の LLM 応答
   （tenhou/stage3/results/v4/*.md、後処理をかける前の生の出力）を
   本物の Stage3 の出力として使い、stage3_fix.py の後処理だけを実際に実行する。
   Stage2→Stage3 の受け渡し（{{#stage2.combined_notes#}}）はプロンプトへの
   文字列埋め込みなので、ここでは文字列として正しく埋め込まれることだけ確認する。

4. Stage4 (shironegi/stage4_check.py) には Stage2/Stage3 のような単一の
   main() が無く、extract_zones → make_bodies → (Rasa) → count_kosatsu の
   3段階に分かれていて、最後の「考察が書かれているか」の確定判定には
   動いている Rasa サーバが必須（horiike/stage2_workflow/tests/test_rasa.py と
   同様、ここでは用意できない）。
   さらに、実際に Stage3 の出力を extract_zones() に通すと、
   『## 考察』の記入欄だけでなく『## Step 1』『## Step 3』の記入済み項目も
   拾われることが分かった。shironegi/README.md の設計は
   「考察が書かれていないか？」のはずだが、実装は文書全体の記入欄をスキャンする。
   そのため、考察欄が空でも Step1/3 に何か書いてあれば extract_zones() の
   結果は空にならず、「0件ならRasaを呼ばない＝未記入」というショートカット
   （README「既知の限界」参照）が働かない。これは結合して初めて見えた
   スコープのズレなので、下のテストで再現して残してある
   （test_stage4_zone_scan_is_not_limited_to_the_kousatsu_section は
   設計意図どおりの動作を assert し、既知のバグとして xfail(strict=True) にしてある。
   直った時はXPASSで気づける。stage4_check.py 自体の修正はshironegi本人に委ねる）。
"""
import importlib.util
import json
import pathlib
import re
import unittest

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stage1 = load_module(ROOT / "hira" / "stage1.py", "integration_hira_stage1").main
stage2 = load_module(
    ROOT / "horiike" / "stage2_workflow" / "reference" / "v1_stage2.py", "integration_v1_stage2"
).main
stage4_check = load_module(ROOT / "shironegi" / "stage4_check.py", "integration_shironegi_stage4_check")


def load_stage3_fix():
    base = ROOT / "tenhou" / "stage3"
    system = (base / "prompts" / "system_v4.txt").read_text(encoding="utf-8").replace("\r\n", "\n")
    template = system.split("--- worksheetテンプレート ---\n", 1)[1].rstrip("\n")
    src = (base / "code" / "stage3_fix.py").read_text(encoding="utf-8")
    # tenhou/stage3/stage3.py の本番DSLビルダーと同じく、テンプレートをPythonの
    # 三重引用符文字列として埋め込む前にエスケープする(未エスケープだとテンプレート中の
    # バックスラッシュや"""がソースを壊す)。
    escaped_template = template.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    namespace = {}
    exec(src.replace("__TEMPLATE__", escaped_template), namespace)
    return namespace["main"]


stage3_fix = load_stage3_fix()

SAMPLE_LOG = """2026-11-18 13:02 第9回 Step2 Rasa/LLM比較演習
$ cd ~/Documents/week09-dify-rasa
User: 学習室2を12月9日の13時から2人で予約したいです
Rasa intent=reserve_room confidence=0.96 entities: date=12月9日, time=13時, people=2人, room=学習室2
Bot: 学習室2、12月9日13時から2人で、予約します。よろしいですか？"""

SAMPLE_QUESTION = "次の問いに答えよ。Rasaとは何か。"

STAGE3_SAMPLE_OUTPUT = (ROOT / "tenhou" / "stage3" / "results" / "v4" / "test1_single.md").read_text(
    encoding="utf-8"
)


class TestStage1ToStage2(unittest.TestCase):
    """hira の Stage1 出力を、そのまま Stage2 の main() に渡せるかを実際に確かめる。"""

    def test_single_session_log_flows_into_stage2_as_single(self):
        s1 = stage1(SAMPLE_LOG)
        self.assertEqual(s1["is_question"], "no")

        s2 = stage2(s1["session_count"], s1["sessions"])

        self.assertEqual(s2["request_mode"], "single")
        self.assertEqual(s2["combined_notes"], SAMPLE_LOG)

    def test_multi_session_log_flows_into_stage2_as_multiple(self):
        text = "$ echo a\n---\n$ echo b"
        s1 = stage1(text)

        s2 = stage2(s1["session_count"], s1["sessions"])

        self.assertEqual(s2["request_mode"], "multiple")
        self.assertIn("--- セッション1 ---\n$ echo a", s2["combined_notes"])
        self.assertIn("--- セッション2 ---\n$ echo b", s2["combined_notes"])

    def test_question_input_is_refused_before_reaching_stage2(self):
        # 本番のワークフローは is_question=yes のとき IF/ELSE で終了ノードに分岐し、
        # Stage2 は呼ばれない。ここではその分岐条件だけを確認する。
        s1 = stage1(SAMPLE_QUESTION)

        self.assertEqual(s1["is_question"], "yes")
        self.assertTrue(s1["refusal_message"])


class TestStage2ToStage3(unittest.TestCase):
    """Stage2 の出力が、Stage3 の USER プロンプトにそのまま埋め込める形か確認する。"""

    def test_combined_notes_key_matches_the_dify_placeholder(self):
        s1 = stage1(SAMPLE_LOG)
        s2 = stage2(s1["session_count"], s1["sessions"])

        user_prompt_template = (ROOT / "tenhou" / "stage3" / "prompts" / "user.txt").read_text(encoding="utf-8")
        filled_prompt = user_prompt_template.replace("{{#stage2.combined_notes#}}", s2["combined_notes"])

        self.assertIn(SAMPLE_LOG, filled_prompt)
        self.assertNotIn("{{#stage2.combined_notes#}}", filled_prompt)


def skeleton(markdown_text):
    """値を消した骨組み（見出し・項目名・表の行数・チェックボックス）だけを取り出す。
    tenhou/stage3/check_structure.py の skeleton() と同じ考え方。"""
    out = []
    for line in markdown_text.strip().splitlines():
        line = re.sub(r"^(\s*- [^\[\]:]+?):.*$", r"\1:", line)
        line = re.sub(r"^(\s*記入欄:).*$", r"\1", line)
        if re.match(r"^\|\s*\d+\s*\|", line):
            line = "| row |"
        out.append(line)
    return out


class TestStage3PostProcessing(unittest.TestCase):
    """Stage3 本体はLLM呼び出しなので、tenhouが実際に記録した過去の応答を使い、
    後処理（code/stage3_fix.py）だけを実際に実行して確かめる。"""

    def test_real_llm_output_is_fixed_to_the_template_skeleton(self):
        base = ROOT / "tenhou" / "stage3"
        system = (base / "prompts" / "system_v4.txt").read_text(encoding="utf-8")
        template = system.split("--- worksheetテンプレート ---\n", 1)[1].rstrip("\n")

        fixed = stage3_fix(STAGE3_SAMPLE_OUTPUT)["text"]

        # 後処理後は、LLMの生出力がどうであれテンプレートと同じ骨組みになる
        self.assertEqual(skeleton(fixed), skeleton(template))


class TestStage3ToStage4(unittest.TestCase):
    """Stage3の出力を、Rasaを使わずに呼べる範囲でStage4に実際に通す。"""

    @pytest.mark.xfail(
        strict=True,
        reason=(
            "既知のバグ: shironegi/stage4_check.py の extract_zones() が、"
            "考察欄(記入欄:)だけでなく Step1/Step3 の記入済み項目まで拾ってしまう。"
            "shironegi/README.md の設計は「考察が書かれていないか？」の判定のはずだが、"
            "実装は文書全体の記入欄をスキャンしており設計意図とズレている。"
            "stage4_check.py 自体の修正はshironegi本人に委ねるため、ここでは現状の(誤った)"
            "挙動をxfailとして固定し、直った時にXPASSで気づけるようにしている。"
        ),
    )
    def test_stage4_zone_scan_is_not_limited_to_the_kousatsu_section(self):
        fixed = stage3_fix(STAGE3_SAMPLE_OUTPUT)["text"]
        # 考察の記入欄はテンプレート上、常に空のまま(LLMに考察を書かせる指示が無いため)
        self.assertIn("記入欄:\n", fixed)

        zones = stage4_check.extract_zones(fixed)

        # 本来は考察欄のみを拾うべきなので空リストになってほしいが、
        # 実際はStep1/Step3の記入済み項目が拾われてしまい空にならない(バグ)
        self.assertEqual(zones, [], "考察欄だけを拾うのが設計意図のはず(現状はStep1/3も拾ってしまう)")

    def test_extracted_zones_can_be_turned_into_rasa_request_bodies(self):
        fixed = stage3_fix(STAGE3_SAMPLE_OUTPUT)["text"]
        zones = stage4_check.extract_zones(fixed)

        bodies = stage4_check.make_bodies(zones)

        self.assertEqual(len(bodies), len(zones))
        for zone, body in zip(zones, bodies):
            self.assertEqual(json.loads(body)["text"], zone)
        # Rasaが無い状態でcount_kosatsuに通しても、意図分類結果が無いだけで例外にはならない
        self.assertEqual(stage4_check.count_kosatsu(bodies), 0)


class TestFullChainWithoutExternalServices(unittest.TestCase):
    """Stage1からStage4まで、外部サービス無しで呼べる関数だけを実際につなげて通す。"""

    def test_log_flows_from_stage1_through_stage4_zone_extraction(self):
        s1 = stage1(SAMPLE_LOG)
        self.assertEqual(s1["is_question"], "no")

        s2 = stage2(s1["session_count"], s1["sessions"])
        self.assertEqual(s2["request_mode"], "single")

        # Stage3本体(LLM呼び出し)の代わりに、tenhouが記録した実際の応答を使う
        s3 = stage3_fix(STAGE3_SAMPLE_OUTPUT)

        zones = stage4_check.extract_zones(s3["text"])
        bodies = stage4_check.make_bodies(zones)

        self.assertTrue(zones)
        self.assertEqual(len(bodies), len(zones))


if __name__ == "__main__":
    unittest.main()
