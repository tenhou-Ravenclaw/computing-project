"""code/stage3_fix.py（LLM の出力をテンプレートどおりに戻す後処理）のテスト。

  cd tenhou/stage3 && python3 -m unittest -v

Dify や LLM は使わない。テンプレートは prompts/system_v4.txt から取り出し、
Dify に入れるときと同じ方法で __TEMPLATE__ を置き換えて読み込む。
"""
import glob, os, re, unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def read(p):
    with open(os.path.join(HERE, p)) as f: return f.read()


def template_of(system):
    return system.split("--- worksheetテンプレート ---\n", 1)[1].rstrip("\n")


TEMPLATE = template_of(read("prompts/system_v4.txt"))


def load_fix(template):
    ns = {}
    # stage3.py の本番DSLビルダーと同じエスケープをしてから埋め込む
    # (未エスケープだとテンプレート中のバックスラッシュや"""がソースを壊す)。
    escaped_template = template.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    exec(read("code/stage3_fix.py").replace("__TEMPLATE__", escaped_template), ns)
    return ns["main"]


fix = load_fix(TEMPLATE)


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _is_separator_row(cells):
    return bool(cells) and all(re.match(r"^:?-{1,}:?$", c) for c in cells)


def skeleton(s):
    """値を消した骨組み（見出し・項目名・表の行数・チェックボックス）。
    表のデータ行は1列目が整数かどうかに関係なく構造的に見分けて"| row |"に潰す
    （ヘッダー行・区切り行はそのまま残す）。"""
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


def filled(**changes):
    """テンプレートの行を書き換えた「LLM の出力」を作る。changes は {元の行: 新しい行}（None なら行を消す）。"""
    lines = []
    for l in TEMPLATE.splitlines():
        new = changes.get(l, l)
        if new is not None: lines.append(new)
    return "\n".join(lines)


def line_of(text, prefix):
    return next(l for l in text.splitlines() if l.startswith(prefix))


def rows_of(text):
    return [l for l in text.splitlines() if re.match(r"^\|\s*\d+\s*\|", l)]


class TestItems(unittest.TestCase):
    def test_value_is_kept(self):
        out = fix(filled(**{"- 実験日:": "- 実験日: 2026-11-18"}))["text"]
        self.assertEqual(line_of(out, "- 実験日"), "- 実験日: 2026-11-18")

    def test_value_with_colon(self):
        out = fix(filled(**{"- 実験日:": "- 実験日: 2026-11-18 13:05"}))["text"]
        self.assertEqual(line_of(out, "- 実験日"), "- 実験日: 2026-11-18 13:05")

    def test_fullwidth_colon(self):
        out = fix(filled(**{"- 試行回数:": "- 試行回数：3回"}))["text"]
        self.assertEqual(line_of(out, "- 試行回数"), "- 試行回数: 3回")

    def test_empty_item_stays_empty(self):
        out = fix(filled())["text"]
        self.assertEqual(line_of(out, "- 学籍番号"), "- 学籍番号:")

    def test_dropped_item_is_restored(self):
        out = fix(filled(**{"- 異常値・想定外の挙動（あれば）:": None}))["text"]
        self.assertEqual(line_of(out, "- 異常値"), "- 異常値・想定外の挙動（あれば）:")
        self.assertEqual(skeleton(out), skeleton(TEMPLATE))

    def test_fixed_value_in_template_is_not_overwritten(self):
        # 「科目」「担当」はテンプレートに値が入っているので、LLM が書き換えても戻す
        out = fix(filled(**{"- 担当: 浜砂幸裕": "- 担当: 別の先生"}))["text"]
        self.assertEqual(line_of(out, "- 担当"), "- 担当: 浜砂幸裕")

    def test_added_item_is_removed(self):
        out = fix(filled(**{"- 試行回数:": "- 試行回数: 2\n- 所要時間: 30分"}))["text"]
        self.assertNotIn("所要時間", out)

    def test_first_occurrence_wins(self):
        out = fix(filled(**{"- 実験日:": "- 実験日: 2026-11-18\n- 実験日: 2026-11-25"}))["text"]
        self.assertEqual(line_of(out, "- 実験日"), "- 実験日: 2026-11-18")


class TestTable(unittest.TestCase):
    def test_missing_row_is_padded(self):
        out = fix(filled(**{"| 1 | | | |": "| 1 | 文A | 0.96 | intent=a |", "| 3 | | | |": None}))["text"]
        self.assertEqual(rows_of(out), ["| 1 | 文A | 0.96 | intent=a |", "| 2 | | | |", "| 3 | | | |"])

    def test_extra_row_is_dropped(self):
        out = fix(filled(**{"| 3 | | | |": "| 3 | 文C | | |\n| 4 | 文D | | |"}))["text"]
        self.assertEqual(len(rows_of(out)), 3)
        self.assertNotIn("文D", out)

    def test_too_many_cells_are_cut(self):
        # セルの中に「|」が入ると列が増える。テンプレートの列数に切る
        out = fix(filled(**{"| 1 | | | |": "| 1 | 文A | 0.96 | a | b |"}))["text"]
        self.assertEqual(rows_of(out)[0], "| 1 | 文A | 0.96 | a |")

    def test_too_few_cells_are_padded(self):
        out = fix(filled(**{"| 1 | | | |": "| 1 | 文A |"}))["text"]
        self.assertEqual(rows_of(out)[0], "| 1 | 文A | | |")

    def test_header_is_restored(self):
        out = fix(filled(**{"| 試行 | 条件 | 測定値 | 備考 |": "| 試行 | 入力 | 値 | メモ |"}))["text"]
        self.assertIn("| 試行 | 条件 | 測定値 | 備考 |", out)
        self.assertNotIn("| 試行 | 入力 |", out)


class TestOthers(unittest.TestCase):
    def test_code_fence_is_removed(self):
        out = fix("```markdown\n" + filled(**{"- 実験日:": "- 実験日: 2026-11-18"}) + "\n```")["text"]
        self.assertNotIn("```", out)
        self.assertEqual(skeleton(out), skeleton(TEMPLATE))
        self.assertIn("- 実験日: 2026-11-18", out)

    def test_explanation_text_is_removed(self):
        out = fix("以下が埋めたworksheetです。\n\n" + filled() + "\n\n以上です。")["text"]
        self.assertNotIn("以下が", out)
        self.assertNotIn("以上です", out)

    def test_heading_change_is_restored(self):
        out = fix(filled(**{"## Step 2: 測定結果": "## Step 2: 結果"}))["text"]
        self.assertIn("## Step 2: 測定結果", out)

    def test_checkbox_is_reset(self):
        out = fix(filled(**{"- [ ] Step 1〜3を記入した": "- [x] Step 1〜3を記入した"}))["text"]
        self.assertIn("- [ ] Step 1〜3を記入した", out)

    def test_fill_in_values_keep_order(self):
        text = filled().replace("   記入欄:", "   記入欄: 一つ目", 1)
        text = text[::-1].replace(":欄入記   ", "目つ二 :欄入記   ", 1)[::-1]
        out = fix(text)["text"]
        self.assertEqual([l.strip() for l in out.splitlines() if "記入欄" in l], ["記入欄: 一つ目", "記入欄: 二つ目"])

    def test_fill_in_with_fullwidth_colon(self):
        out = fix(filled().replace("   記入欄:", "   記入欄：一つ目", 1))["text"]
        self.assertIn("   記入欄: 一つ目", out)

    def test_empty_input(self):
        out = fix("")["text"]
        self.assertEqual(out, TEMPLATE + "\n")


class TestRealOutputs(unittest.TestCase):
    def test_all_saved_outputs_match_template(self):
        files = sorted(glob.glob(os.path.join(HERE, "results", "*", "*.md")))
        self.assertTrue(files)
        for f in files:
            with self.subTest(f=os.path.relpath(f, HERE)):
                self.assertEqual(skeleton(fix(read(f))["text"]), skeleton(TEMPLATE))

    def test_values_survive(self):
        # 実際の出力（v4 の test1）で、LLM が埋めた値が後処理で消えない
        raw = read("results/v4/test1_single.md")
        out = fix(raw)["text"]
        for l in raw.splitlines():
            if re.match(r"^- [^\[\]:]+?: \S", l) or re.match(r"^\|\s*\d+\s*\|", l):
                self.assertIn(l, out)


REAL_TEMPLATE = template_of(read("prompts/system_v5.txt"))
real_fix = load_fix(REAL_TEMPLATE)


class TestRealTemplate(unittest.TestCase):
    """本物の第9回worksheet.md(system_v5.txt)で、表のスコープ分離・非整数キー対応が
    効いているかを確かめる。プレースホルダー用のTestItems/TestTable/TestOthersは
    system_v4.txtのテンプレートのまま変更していない(回帰テスト用に残す)。"""

    def test_structure_matches_after_fix(self):
        raw = read("results/v5_simulated/test_full_session.md")
        fixed = real_fix(raw)["text"]
        self.assertEqual(skeleton(fixed), skeleton(REAL_TEMPLATE))

    def test_no_cross_table_contamination(self):
        import check_structure

        raw = read("results/v5_simulated/test_full_session.md")
        fixed = real_fix(raw)["text"]
        self.assertEqual(check_structure.validate_cells(REAL_TEMPLATE, fixed), [])

    def test_step2_ten_utterances_all_distinct_and_non_integer_keyed(self):
        # Step2は本物worksheetの中核表。1列目(発話)は整数ではなく、10行とも別の発話。
        raw = read("results/v5_simulated/test_full_session.md")
        fixed = real_fix(raw)["text"]
        self.assertIn("| `12月22日の13時から2人で学習室1を予約したい` | reserve_room (0.95) |", fixed)
        self.assertIn("| `日曜日は何時まで開いていますか` | nlu_fallback (0.15) |", fixed)
        # 10行とも空白のまま残っていない(以前は表全体が空白化していた)
        step2 = fixed.split("## Step 2")[1].split("## Step 3")[0]
        self.assertEqual(step2.count("| nlu_fallback"), 3)

    def test_step3_duplicate_conversation_number_does_not_collide(self):
        # 「会話」列が2,2,2と重複する表。以前はこの3行が同じ内容に化けていた。
        raw = read("results/v5_simulated/test_full_session.md")
        fixed = real_fix(raw)["text"]
        step3 = fixed.split("## Step 3")[1].split("## Step 4")[0]
        self.assertIn("| 2 | `12月22日に図書館Bを予約したい` | 図書館B、12月22日で、何時から、何人でご利用ですか？ |", step3)
        self.assertIn("| 2 | `14時` | 14時ですね。何人でご利用ですか？ |", step3)
        self.assertIn("| 2 | `3人` | 図書館B、12月22日14時から3人で、予約します。よろしいですか？ |", step3)

    def test_step4_subtables_use_non_integer_keys_and_stay_independent(self):
        # T1〜T6は整数キーではない。4-1と4-3は別の表として扱われ、
        # 4-2(整数キー1,2,3)はStep3の「会話」番号と混ざらない。
        raw = read("results/v5_simulated/test_full_session.md")
        fixed = real_fix(raw)["text"]
        step4 = fixed.split("## Step 4")[1].split("## Step 5")[0]
        before, fixes, after = step4.split("### 4-2")[0], step4.split("### 4-2")[1].split("### 4-3")[0], step4.split("### 4-3")[1]
        self.assertIn("| T5 | 日付がAPIにそのまま渡りエラー |", before)
        self.assertIn("| T5 | 変わらずエラー |", after)
        self.assertIn("| 1 | (a) 学習データ | nlu.ymlにcancelの例文を6個追加して再学習 | T2 |", fixes)
        self.assertIn("| 2 | (c) 振り分けの規則 |", fixes)
        self.assertNotIn("予約します", fixes)  # Step3の会話ログが紛れ込んでいない

    def test_week10_template_round_trips_without_crashing(self):
        # 表の形が第9回と違う(発話キー・T1〜T6・会話番号の重複のパターンがそれぞれ違う位置にある)
        # 別の本物テンプレートでも、空入力なら元のテンプレートのまま返ることを確かめる
        # (stage3_fix.pyが特定のテンプレートの形に決め打ちしていないことの確認)。
        week10_template = read("prompts/real_templates/week10_worksheet.template.md").rstrip("\n")
        fix10 = load_fix(week10_template)
        out = fix10("")["text"]
        self.assertEqual(out, week10_template + "\n")


class TestPromptsAndBuild(unittest.TestCase):
    def test_v1_to_v4_use_same_placeholder_template(self):
        # v1〜v4はプレースホルダーテンプレートの文面はそのまま、SYSTEMプロンプトの
        # ルール文だけを版ごとに直した実験の記録。v5は本物のテンプレートに差し替えた
        # 別の実験なので、ここには含めない(test_v5_template_matches_real_week09_worksheet参照)。
        for p in sorted(glob.glob(os.path.join(HERE, "prompts", "system_v[1-4].txt"))):
            with self.subTest(p=os.path.basename(p)):
                self.assertEqual(template_of(read(p)), TEMPLATE)

    def test_v5_template_matches_real_week09_worksheet(self):
        v5_template = template_of(read("prompts/system_v5.txt"))
        real = read("prompts/real_templates/week09_worksheet.md").rstrip("\n")
        self.assertEqual(v5_template, real)
        self.assertNotEqual(v5_template, TEMPLATE)

    def test_user_prompt_refers_stage2(self):
        self.assertIn("{{#stage2.combined_notes#}}", read("prompts/user.txt"))

    def test_graph_with_fix(self):
        import stage3
        nodes, edges = stage3.graph("v4", True)
        ids = [n["id"] for n in nodes]
        self.assertEqual(ids, ["start", "stage2", "stage3_llm", "stage3", "end"])
        self.assertEqual([(e["source"], e["target"]) for e in edges], list(zip(ids, ids[1:])))
        by_id = {n["id"]: n["data"] for n in nodes}
        # Stage4 が読む stage3.text が後処理の出力になっている
        self.assertEqual(by_id["stage3"]["type"], "code")
        self.assertEqual(by_id["end"]["outputs"][0]["value_selector"], ["stage3", "text"])
        # Code ノードに埋め込んだテンプレートが、SYSTEM プロンプトのテンプレートと同じ
        ns = {}; exec(by_id["stage3"]["code"], ns)
        self.assertEqual(ns["TEMPLATE"].rstrip("\n"), TEMPLATE)
        self.assertEqual(by_id["stage3_llm"]["model"]["completion_params"]["temperature"], 0.1)

    def test_graph_without_fix(self):
        import stage3
        nodes, _ = stage3.graph("v4", False)
        by_id = {n["id"]: n["data"] for n in nodes}
        self.assertNotIn("stage3", by_id)
        self.assertEqual(by_id["end"]["outputs"][0]["value_selector"], ["stage3_llm", "text"])


if __name__ == "__main__":
    unittest.main()
