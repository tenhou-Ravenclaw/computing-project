# shironegi（Stage4 担当）

最終課題（チーム14）のうち、Stage4「考察が書かれていないか？」（Rasa／ルール）の担当分。

- `stage4_check.py`: Dify のコードノードと同じ処理。md から「答えを書く領域」の文を取り出す（ルールベース）→ Rasa に送る JSON を作る → Rasa が `kosatsu` と判定した数を数える
- `test_stage4_check.py`: 上の処理のテスト（unittest。Dify・Rasa は不要）。`python3 -m unittest -v`
- `nlu_kosatsu.yml`: Rasa の学習データ（`kosatsu`＝考察として書かれた文、`not_kosatsu`＝空欄の目印）
- `stage4_workflow.yml`: 手元の Dify で組んだ Stage4 の DSL（workflow `MD_Last_Check`）。入力 `md`、出力 `result`。Rasa は `http://rasa-nlu:5005/model/parse` を呼ぶ（`nlu_kosatsu.yml` を学習した Rasa が要る）

## 流れ

1. コードノードが md から領域の文を取り出す（`- 質問:答え`、`記入欄:` の後ろ。基本情報と最後の確認は対象外）
2. 領域が 0 か所なら Rasa を呼ばない
3. イテレーションで、文を1つずつ Rasa（`/model/parse`）に送る
4. `kosatsu` で確信度 0.9 以上の数を数える

## 既知の限界

- ラベルのない段落・箇条書きの答え（第3回の worksheet など）は、領域として取れない
- Rasa の例文は少ない（14個と8個）。短い答え（「同じ」「特になし」）の判定は未確認
- 「書かれていたら警告か、書かれていなかったら警告か」の向きは、リーダーに確認中
