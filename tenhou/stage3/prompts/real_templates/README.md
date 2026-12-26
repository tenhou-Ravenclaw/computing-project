# real_templates

本物の授業配布テンプレート（空欄のみ・学生の記入前の状態）を、CIでも参照できるようにここに
コピーしたもの。学生の記入済みデータは含まない。

- `week09_worksheet.md`: 第9回「Rasa と LLM を組み合わせる」の`worksheet.md`
  （出典: `week09-dify-rasa.zip`同梱）。`system_v5.txt`の「--- worksheetテンプレート ---」
  以降は、このファイルと一字一句同じ（`test_stage3_fix.py`の`test_v5_template_matches_real_week09_worksheet`
  で確認している）。stage3_fix.pyの表スコープ分離の検証にもこれを使う。
- `week10_worksheet.template.md`: 第10回「声で使える Bot にする」の`worksheet.template.md`。
  こちらは本番のテンプレートとしては未採用（Stage3には1つのテンプレートしか埋め込めないため、
  このPRでは第9回を採用）。表の形（発話キー・T1〜T6・会話番号の重複など）が第9回と違う
  ケースとしてstage3_fix.pyの汎用性を確かめるための追加フィクスチャとして置いている。
