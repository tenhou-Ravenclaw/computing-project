# Stage1 設計書: ログが1つか？（Rasa のルールベース）

チーム14 の最終課題（〆切 2027/1/20）の Stage1。チームの資料 [01_stage1.md](team/01_stage1.md)・[02_stage2.md](team/02_stage2.md) に合わせる。

```
入力ログ → Stage1（ここ）→ Stage2（複数なら束ねる）→ Stage3（LLM で md に記入）→ Stage4（考察チェック）→ 出力 md
```

## 1. 方針

**チームの v1 の Stage1（コードノードだけ）と同じ結果を、Rasa の正規表現（ルールベース）で出す。**

- v1 のコード（[reference/v1_stage1.py](../reference/v1_stage1.py)、資料から一字一句そのまま）を正解とし、すべての入力で同じ4つの値になることを確かめる。
- 機械学習は使わない。演習問題か、ログかを Rasa の学習（intent）で決める方法（資料の「本物の Rasa に差し替える手順」）は、例文を集めて学習し直す必要があり、v1 と結果が変わる。さらに第9回の `rasa-nlu/data/nlu.yml` を変えることになるため、使わない。
- Rasa は第9回の `rasa-nlu` ではなく、この Stage1 専用の `log-rasa` を使う。

## 2. 出力（Stage2・終了ノードとの約束。v1 と同じ）

| 変数名 | 型 | 中身 |
|---|---|---|
| `is_question` | String | `"yes"`（演習問題の貼り付けに見える）/ `"no"` |
| `refusal_message` | String | `is_question` が `"yes"` のときだけ案内文。それ以外は `""` |
| `session_count` | Number | セッションの数（区切りが無ければ 1。0 にはしない） |
| `sessions` | Array[String] | セッションごとに分けたログ |

ノード ID も v1 と同じ `stage1` にする（Stage2 が `stage1 / session_count` と参照するため）。

## 3. ノードの流れ

```
開始（log_text、段落、20000 文字まで）
  → コード（JSON 用にエスケープする）  dify/escape_text.py   先頭に "#" の1行を付けて JSON の文字列にする
  → HTTP リクエスト（log-rasa）        POST http://log-rasa:5005/model/parse   ボディ {"text": json_text}
  → Stage1（ノード ID stage1）          dify/stage1.py        入力 body → 出力 4つ
  → IF/ELSE「ログとして妥当か？」        stage1 / is_question が yes（ケース名 is_question）
       yes  → 終了（result = refusal_message）
       ELSE → Stage2 へ
```

そのまま読み込める DSL: [dify/stage2_workflow.yml](../dify/stage2_workflow.yml)（`python3 build_dsl.py` で作る）。

## 4. 役割の分け方

| 判定 | Rasa（data/nlu.yml の正規表現）が見つけるもの | Stage1 のコード（dify/stage1.py）がすること |
|---|---|---|
| ログか演習問題か | `log_marker`: ログらしい痕跡（`$ `、`> `、`User:`、`Bot:`、`ユーザー:`、`ボット:`、`===`、`---`、`実行結果:`、`コマンド:`、日付 `YYYY-MM-DD`）<br>`question_marker`: 演習問題の言い回し（`問1`〜`問4`、`次の問いに答えよ` など11個） | v1 と同じ条件で決める: 痕跡が1つも無く、かつ「問題の言い回しがある」か「200 文字未満で ? か ？ で終わる」なら `yes` |
| セッションの分け方 | `session_sep`: 区切りの行（`=== セッションN ===` の行、`---` だけの行）の**位置** | その位置で切り、前後の空白を消し、空のものを捨てる。何も残らなければ全体を1件にする |

文字の数（200 文字未満か）と最後の文字（? で終わるか）は、言葉の意味ではなく長さと形なので、v1 と同じくコードで見る。

## 5. Rasa を使うときに気をつけたこと

確かめて分かったことと、その対策。

| 分かったこと | 対策 |
|---|---|
| Rasa は、`/` で始まる文（`/home/...` のようなパス）を `/intent名` の命令として扱い、正規表現を1つも使わない | `escape_text.py` が先頭に `#` の1行を付けて送り、`stage1.py` が取り除く |
| Rasa は、前後の空白を消した文字を返す。entity の位置は消した後の文字で数える | `stage1.py` は、Rasa が返した `text` の位置で切る |
| Rasa は、正規表現の例の行の前後の空白を消す（`$ ` が `$` になる） | 空白は `\x20` と書く |
| RegexEntityExtractor は、既定では大文字と小文字を区別しない（v1 は区別する） | `config.yml` で `case_sensitive: true` |
| `===` を3文字ずつ数えると、長い線で entity が増え、Rasa の答えが大きくなる | `={3,}`・`-{3,}` と書いて、つながった線は1回と数える |

## 6. 確かめたこと（2026-12-23）

- 手で作ったテスト15件（[tests/](../tests/)）: 資料の入力の例、資料の演習問題の例、区切りの2種類、改行が `\r\n`、`/` で始まる、`？` で終わる発話を含むログ、空白だけ、Markdown の表（`|---|` は区切りではない）など。すべて v1 と同じで、期待どおり。
- ランダムに作った入力: Rasa を使わずに 5000 個、本物の Rasa で 1500 個。すべて v1 と同じ。
- 20000 文字のログ: Rasa の答えは 0.34 MB 以下（Dify の HTTP の上限は 1 MB）、0.03 秒。
- DSL の7つのノードを、Dify 1.17.1 のノードの定義で検証した（読み込みの検証のみ）。
- **まだ確かめていないこと**: Dify に DSL を読み込んで実行すること、Stage2 とつないで動かすこと、チームの `test-runs/` で確かめること。

## 7. v1 から引き継いだ弱点（チームで相談）

v1 と同じ結果にするため、v1 の動きをそのまま引き継いでいる。直すなら、v1 と一緒に直す。

1. **セッションが31個以上だと、Dify がエラーで止まる。** Dify のコードノードは、文字列の配列を30個までしか出せない（`CODE_MAX_STRING_ARRAY_LENGTH`）。30個で切るか、断るかを決める。
2. **`---` だけの行で、セッションが分かれる。** ログの中に `---` の行（YAML の区切り、Markdown の横線など）があると、1つのログが2つに分かれる。
3. **痕跡が無くても、演習問題に見えなければログとして通る。** `12月18日の15時から2人で学習室1を予約したい` のような普通の文は `is_question = "no"` で、Stage2 に進む。
4. **空白だけの入力は、`sessions = [""]`（1件）になる。** 開始ノードの「必須」で、空の入力は入らないようにしている。

## 8. チームに頼むこと

1. `test-runs/` の3つ（`test1_single_request.json`、`test2_multi_request.json`、`test3_refusal_request.json`）をもらい、`tests/` に足して確かめる。
2. Dify 担当の Mac で、`log-rasa` を動かしてもらう（`sh log-rasa.sh start`）。Dify の HTTP リクエストは `ssrf_proxy` を通り、kit が許可しているのは `lab-api` と `rasa-nlu` だけなので、`log-rasa.sh` が `log-rasa` を許可に足す。
3. 7の弱点をどうするか決める。
