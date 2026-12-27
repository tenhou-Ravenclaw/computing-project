import json
import unittest

from stage4_check import count_kosatsu, extract_zones, make_bodies

BLANK = """## 基本情報

- 学籍番号:
- 氏名:

## Step 1

| a | b |
|---|---|
| 1 | x |

- 一番待たされた発話と、その理由:
- 4-2: 理由を書いてください:
- `http://localhost:8090/hours?date=2026-11-23` の値:

## 考察

1. 質問です。

   記入欄:

2. 質問です。

   記入欄:

## 最後の確認

- [ ] 書いた
"""


def _res(name, conf):
    return json.dumps({'intent': {'name': name, 'confidence': conf}})


class ExtractZonesTest(unittest.TestCase):
    def test_blank_template_has_no_zones(self):
        self.assertEqual(extract_zones(BLANK), [])

    def test_label_answer_is_detected_under_kosatsu_heading(self):
        md = "## 考察\n\n- 一番待たされた発話と、その理由:会話1の発話だった。\n"
        self.assertEqual(extract_zones(md), ['会話1の発話だった。'])

    def test_label_answer_outside_kosatsu_heading_is_ignored(self):
        # 考察以外（Step1など）の「- ラベル:答え」は、答えを書いていても拾わない。
        # 以前はここが拾われてしまい、Step側の記入済み項目のせいで考察欄が空でも
        # 零件にならないバグがあった（integration/test_pipeline_integration.py 参照）。
        md = "## Step 1\n\n- 一番待たされた発話と、その理由:会話1の発話だった。\n"
        self.assertEqual(extract_zones(md), [])

    def test_url_colon_is_not_a_label_separator(self):
        md = "## Step 1\n\n- `http://localhost:8090/hours` の値:\n"
        self.assertEqual(extract_zones(md), [])

    def test_numbered_label_prefix_is_skipped(self):
        md = "## Step 4\n\n- 4-2: 理由を書いてください:\n"
        self.assertEqual(extract_zones(md), [])

    def test_kigyoran_answer_on_same_line(self):
        md = "## 考察\n\n1. 質問です。\n\n   記入欄:認識の誤りが原因だと考えられる。\n"
        self.assertEqual(extract_zones(md), ['認識の誤りが原因だと考えられる。'])

    def test_kigyoran_answer_in_following_bullets(self):
        md = ("## 考察\n\n1. 質問です。\n\n   記入欄:\n"
              "   - Rasa: 分類を任せた。\n   - LLM: 返答を任せた。\n\n2. 次の質問です。\n")
        self.assertEqual(extract_zones(md), ['Rasa: 分類を任せた。', 'LLM: 返答を任せた。'])

    def test_kigyoran_with_parenthesis_label(self):
        md = "### Step 4 の観察\n\n記入欄（2〜4行）:\n学習データが増えたので認識が安定した。\n"
        self.assertEqual(extract_zones(md), ['学習データが増えたので認識が安定した。'])

    def test_basic_info_and_final_check_are_skipped(self):
        md = "## 基本情報\n\n- 氏名:山田\n\n## 最後の確認\n\n- 確認:済み\n"
        self.assertEqual(extract_zones(md), [])

    @unittest.expectedFailure
    def test_unlabeled_paragraph_under_kosatsu_heading(self):
        # 既知の取りこぼし: ラベルなしの段落・箇条書き（第3回の worksheet など）は取れない
        md = "## 考察\n\n質問文です。\n\n- 質問の回数が違ったのは、slot の埋まり方が違うためだ。\n"
        self.assertNotEqual(extract_zones(md), [])


class MakeBodiesTest(unittest.TestCase):
    def test_bodies_are_valid_json(self):
        bodies = make_bodies(['「引用」と改行\nを含む文'])
        self.assertEqual(json.loads(bodies[0]), {'text': '「引用」と改行\nを含む文'})


class CountKosatsuTest(unittest.TestCase):
    def test_counts_only_confident_kosatsu(self):
        results = [_res('kosatsu', 0.95), _res('kosatsu', 0.5), _res('not_kosatsu', 0.99)]
        self.assertEqual(count_kosatsu(results), 1)

    def test_ignores_broken_json_and_empty_list(self):
        self.assertEqual(count_kosatsu(['not json', '']), 0)
        self.assertEqual(count_kosatsu([]), 0)


if __name__ == '__main__':
    unittest.main()
