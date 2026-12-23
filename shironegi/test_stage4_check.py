import json

import pytest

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


def test_blank_template_has_no_zones():
    assert extract_zones(BLANK) == []


def test_label_answer_is_detected():
    md = "## Step 1\n\n- 一番待たされた発話と、その理由:会話1の発話だった。\n"
    assert extract_zones(md) == ['会話1の発話だった。']


def test_url_colon_is_not_a_label_separator():
    md = "## Step 1\n\n- `http://localhost:8090/hours` の値:\n"
    assert extract_zones(md) == []


def test_numbered_label_prefix_is_skipped():
    md = "## Step 4\n\n- 4-2: 理由を書いてください:\n"
    assert extract_zones(md) == []


def test_kigyoran_answer_on_same_line():
    md = "## 考察\n\n1. 質問です。\n\n   記入欄:認識の誤りが原因だと考えられる。\n"
    assert extract_zones(md) == ['認識の誤りが原因だと考えられる。']


def test_kigyoran_answer_in_following_bullets():
    md = "## 考察\n\n1. 質問です。\n\n   記入欄:\n   - Rasa: 分類を任せた。\n   - LLM: 返答を任せた。\n\n2. 次の質問です。\n"
    assert extract_zones(md) == ['Rasa: 分類を任せた。', 'LLM: 返答を任せた。']


def test_kigyoran_with_parenthesis_label():
    md = "### Step 4 の観察\n\n記入欄（2〜4行）:\n学習データが増えたので認識が安定した。\n"
    assert extract_zones(md) == ['学習データが増えたので認識が安定した。']


def test_basic_info_and_final_check_are_skipped():
    md = "## 基本情報\n\n- 氏名:山田\n\n## 最後の確認\n\n- 確認:済み\n"
    assert extract_zones(md) == []


def test_bodies_are_valid_json():
    bodies = make_bodies(['「引用」と改行\nを含む文'])
    assert json.loads(bodies[0]) == {'text': '「引用」と改行\nを含む文'}


def _res(name, conf):
    return json.dumps({'intent': {'name': name, 'confidence': conf}})


def test_count_kosatsu_counts_only_confident_kosatsu():
    results = [_res('kosatsu', 0.95), _res('kosatsu', 0.5), _res('not_kosatsu', 0.99)]
    assert count_kosatsu(results) == 1


def test_count_kosatsu_ignores_broken_json_and_empty_list():
    assert count_kosatsu(['not json', '']) == 0
    assert count_kosatsu([]) == 0


@pytest.mark.xfail(reason='ラベルなしの段落は、今の方式では取れない（第3回の worksheet など）')
def test_unlabeled_paragraph_under_kosatsu_heading():
    md = "## 考察\n\n質問文です。\n\n- 質問の回数が違ったのは、slot の埋まり方が違うためだ。\n"
    assert extract_zones(md) != []
