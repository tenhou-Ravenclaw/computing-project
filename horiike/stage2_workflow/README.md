# log-classifier：Stage1「ログが1つか？」（Rasa のルールベース）

チーム14 の最終課題（演習のログから worksheet を自動で埋める Bot）の Stage1 です。
貼り付けた入力が「演習のログ」か「演習問題の文」かを判定し、ログをセッションごとに分けます。
チームの v1（コードノードだけ）と**同じ結果**を、Rasa の正規表現（機械学習は使わない）で出します。

設計: [docs/stage1_design.md](docs/stage1_design.md)　チームの資料: [docs/team/](docs/team/)

## 出力（v1 と同じ）

| 変数名 | 型 | 中身 |
|---|---|---|
| `is_question` | String | `"yes"`（演習問題に見える）/ `"no"` |
| `refusal_message` | String | `"yes"` のときだけ案内文 |
| `session_count` | Number | セッションの数（区切りが無ければ 1） |
| `sessions` | Array[String] | セッションごとに分けたログ |

区切りは `=== セッションN ===` の行と、`---` だけの行です。

## ファイル

```
log-classifier/
├── data/nlu.yml              正規表現のルール（log_marker・question_marker・session_sep）
├── config.yml                Rasa の設定（Tokenizer と RegexEntityExtractor だけ）
├── dify/escape_text.py       コードノード：ログを JSON の文字列にする（先頭に "#" の1行を付ける）
├── dify/stage1.py            コードノード（ノード ID stage1）：Rasa の答えから4つの値を出す
├── dify/stage2_workflow.yml  Dify に読み込む DSL（python3 build_dsl.py で作る）
├── reference/                チームの v1 のコード（比べる正解。書き換えない）
├── check_rules.py            v1 と比べて確かめるスクリプト
├── check_pipeline.py         Stage1〜4 を通して確かめるスクリプト（Stage2〜4 はチームの v1 のまま）
├── build_dsl.py              DSL を作るスクリプト
├── log-rasa.sh               学習・起動・停止・確認
├── compose.log-rasa.yaml     kit の compose に重ねる設定（kit のファイルは変えない）
└── tests/                    テスト（test_*.py）と確かめ用の入力（*.txt、ファイル名の最初が期待する結果）
```

## 確かめる

テスト（`tests/test_*.py`、Python に最初から入っている unittest で書いてある。pytest があれば `pytest tests` でも動く）:

```sh
python3 -m unittest discover tests -v
```

| ファイル | 確かめること |
|---|---|
| `tests/test_stage1.py` | Stage1 の判定と分け方。v1 と同じ結果か（Rasa なしで動く） |
| `tests/test_rasa.py` | 動いている log-rasa で、v1 と同じ結果か（log-rasa が止まっていれば飛ばす） |
| `tests/test_dsl.py` | `dify/stage2_workflow.yml` のノードとつなぎ方、コードが最新か |

前からある確かめ用のコマンド:

```sh
python3 check_rules.py tests/*.txt          # Rasa を動かさずに、v1 と比べる
python3 check_rules.py --fuzz 5000          # ランダムな入力 5000 個で、v1 と比べる
sh log-rasa.sh check                        # 動いている Rasa で、v1 と比べる
python3 check_pipeline.py tests/log1_example.txt   # Stage1〜4 を Dify なしで通す（kit のローカル LLM と log-rasa が要る）
```

ファイル名が `question_…` なら `is_question = "yes"`、`log<N>_…` なら `"no"` でセッションが N 個、が期待する結果です。

## Rasa の学習と起動

kit の `sh start.sh` の後に実行します。

```sh
sh log-rasa.sh train    # 学習（data/nlu.yml を変えたら毎回）
sh log-rasa.sh start    # 起動（Dify からは http://log-rasa:5005/model/parse）
sh log-rasa.sh stop     # 停止（kit の sh stop.sh の前に）
```

- `start` は、Dify の `ssrf_proxy` に `log-rasa` を許可する設定を足します（kit は `lab-api` と `rasa-nlu` しか許可していません）。kit の `sh start.sh` を実行し直すと元に戻るので、その後にもう一度 `start` します。
- kit は `~/rwcp2/rwcp2-dify/` か `~/Documents/rwcp2-dify/` から探します。別の場所なら `RWCP2_KIT=<kit のフォルダ>` を前に付けます。

## Dify に作る

1. Dify の「スタジオ」→「DSL ファイルをインポート」で、[dify/stage2_workflow.yml](dify/stage2_workflow.yml) を読み込みます（Workflow のアプリ「Stage1 ログが1つか（Rasa）」ができます）。
2. 「実行」で `log_text` にログを貼り、`tests/` のファイルと同じ結果になるかを確かめます。
3. Stage2 につなぐときは、「終了（Stage1 の結果…）」のノードを消し、IF/ELSE の ELSE から Stage2 のノードへつなぎます。

手で作るときのノードの並び:

```
開始（log_text、段落、必須、20000 文字まで）
  → コード（エスケープ）       dify/escape_text.py   入力 text = 開始 / log_text、出力 json_text (String)
  → HTTP リクエスト            POST http://log-rasa:5005/model/parse
                               ヘッダーは空、ボディは JSON で {"text": json_text}（/ で変数を選ぶ。前後に " を付けない）
  → コード（Stage1）           dify/stage1.py        入力 body = HTTP リクエストの body
                               出力 is_question (String) / refusal_message (String) / session_count (Number) / sessions (Array[String])
  → IF/ELSE「ログとして妥当か？」  is_question が yes → 終了（result = refusal_message）、ELSE → Stage2
```

## 注意

- `nlu.yml` の `paste_log` の例は、RegexEntityExtractor に regex を使わせるための印です（学習データに出てくる entity と同じ名前の regex だけが使われます）。消さないでください。学習のときの「training examples」の警告は問題ありません。
- `escape_text.py` と `stage1.py` の `PREFIX` は同じにします（Rasa が `/` で始まる文を命令として扱わないように、先頭に付ける行）。
- `nlu.yml` の言い回しを足すときは、v1 と比べられなくなるので、チームと相談して v1 のコードと一緒に変えます。
