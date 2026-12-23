# Stage1担当: 「ログが1つか?」（Rasa/ルールベース）

> **はじめに（このファイルだけで分かるように）**
> - **この課題について**: 実世界コンピューティングプロジェクトII（大学の授業）の自由課題
>   （チーム14・最終課題、〆切2027/1/20）。作るものは、学生が第1〜8回の演習をやったときの
>   ログを入力すると、worksheetのmdファイルの空欄を自動で埋めて返すBot。演習の課題そのものの
>   答えを求める入力には答えず、本来の入力（ログ）を促す、という制約がある。
> - **全体像とこのファイルの位置**: 入力ログ→**Stage1**（ここ・ログが1つか?）→**Stage2**
>   （複数なら束ねる）→**Stage3**（LLMでmdに記入）→**Stage4**（考察チェック）→出力md、
>   という4段階のパイプラインに、画面を作る担当（UI）を足した5人分の担当に分かれている。
>   このファイルは一番手前の**Stage1**の1人分。Difyでは、こうした処理を**ノード**
>   （ワークフロー図の中の1つの処理ブロックのこと）という部品を矢印でつないで作る。

## 要件定義書

### このステージの役割

パイプライン全体の入口。学生が貼り付けた「ログ」を受け取り、次の2つを判定する。

1. **これは本当にログか、それとも演習問題の文章を直接貼り付けただけか？**
   （この判定が、課題PDFの必須要件「演習の答えを直接出してはいけない」を実際に実現している部分。
   この判定で弾いた入力はLLMに一切渡らない。）
2. **ログは1セッションか、複数セッションか？**（Stage2・Stage3に渡す形を変えるための情報）

### 入力と出力（実際に動かした例）

**入力**（`log_text`、1つの文字列。開始ノードの変数名もこの名前で固定）:

```
2026-11-18 13:02 第9回 Step2 Rasa/LLM比較演習
$ cd ~/Documents/week09-dify-rasa
$ cat tests/step2.txt | head -3
学習室2を12月9日の13時から2人で予約したいです
図書館は何時から開いていますか
予約をキャンセルしたいです
User: 学習室2を12月9日の13時から2人で予約したいです
Rasa intent=reserve_room confidence=0.96 entities: date=12月9日, time=13時, people=2人, room=学習室2
Bot: 学習室2、12月9日13時から2人で、予約します。よろしいですか？
...
```

**出力**（4つの値。Stage2・終了ノードから参照される）:

| 変数名 | 型 | この例での値 | 意味 |
|---|---|---|---|
| `is_question` | string (`"yes"`/`"no"`) | `"no"` | 演習問題の貼り付けに見えるか |
| `refusal_message` | string | `""` | `is_question=="yes"`のときだけ中身が入る、案内文 |
| `session_count` | number | `1` | セッション数 |
| `sessions` | array[string] | `["2026-11-18 ... （全文）"]` | セッションごとに分けたログの配列 |

**`is_question = "yes"`になる例**（実際に実行して確認した入力）:

```
問3. 次のRasaのNLU設定ファイル(config.yml)について、DIETClassifierの役割を説明し、
confidenceが0.9を下回った場合にDify側でどのような分岐処理を書くべきか、具体的な
ワークフローの設計を示して答えよ。
```

→ `is_question="yes"`、`refusal_message`に案内文が入り、パイプラインはここで終了する
（`test-runs/test3_refusal_response.json` で実際の結果を確認できる）。

### 正しさの基準

- ログっぽい入力（コマンド行・タイムスタンプ・`User:`/`Bot:`のやりとりを含む）を誤って
  「演習問題」判定しないこと（false positiveで学生の正当な入力を弾いてしまうのが一番まずい）。
- 逆に、ログらしい痕跡が無く「〜を答えよ」「〜を説明せよ」のような言い回しを含む短い文は
  確実に弾くこと（false negativeで演習の答えを出してしまうのが課題要件違反になる）。
- セッション分割は、区切りが無ければ1件として扱う（分割に失敗して空配列を返さない）。

### 全体パイプラインとのつながり

- 前段: 開始ノード（ユーザー入力そのまま）
- 後段: 「ログとして妥当か？」のif-elseノード（**IF/ELSEノード**: 条件の真偽で処理を
  2方向以上に分けるノード）が `is_question` を見て分岐。
  - `yes` → このままパイプラインの外（**終了ノード**＝ワークフローの実行結果を呼び出し元に
    返す最後のノード。作り方は`04_stage4.md`参照）へ。Stage2・3・4は一切実行されない。
  - `no` → Stage2担当に `session_count` と `sessions` が渡る。

## 手順書

このステージはパイプライン全体の一番手前なので、**Difyのアプリそのものを新規作成するところから**
書く。この手順書だけ見れば、他のファイルやエクスポート済みのYAMLを開かなくても、Stage1までは
一人で完成させられるようにしてある。

### ゼロから作る手順

**0. Workflowアプリを新規作成する**

1. Dify（`http://localhost:8080`、ログイン情報は `../README.md`参照）にログインし、
   左メニューの「スタジオ」→「アプリを作成する」を開く。
2. アプリの種類で **「Workflow」**（ワークフロー）を選ぶ。似た名前の「Chatflow」（チャットフロー）
   ではないので注意——Chatflowは会話の継続を前提にしたチャットボット向けで、今回は
   「ログを1回渡したら、埋まったmdが1回返ってくる」という単発処理なのでWorkflowの方が単純で合う。
3. アプリ名（例:「自由課題 Team14 — 演習ログ→worksheet自動記入Bot」）を入れて作成する。
   作成すると、「開始」ノードだけが置かれた空のキャンバスが開く。

**1. 開始ノードに入力変数を追加する**

「開始」ノード（**ノード**とは、ワークフローの処理を表す四角いブロックのこと。Difyのワークフローは
ノードを矢印でつないで作る）は最初から置かれている。これをクリックして選択し、「入力フィールド」に
変数を1つ追加する。

| 項目 | 値 |
|---|---|
| 変数名 | `log_text` |
| ラベル（画面に表示される名前） | `ログ` |
| 種類 | 段落（複数行のテキスト） |
| 必須 | ON |
| 最大文字数 | `20000` |

**2. 「Stage1: ログが1つか?」のCodeノードを追加する**

開始ノードの右の「+」から、**Code ノード**を追加する（**Codeノード**とは、Pythonなどのコードを
その場で実行できるノードのこと。今回のStage1・2・4は、自然言語の理解が要らない単純な文字列処理
なので、本来Rasaが担当する役割をCodeノードで代用している。理由は後述の「Rasaとの関係」参照）。

1. ノードのタイトルを `Stage1: ログが1つか?（ルールベース／Rasa代用）` にする。
2. 「入力変数」を1つ追加する: 変数名 `log_text` → 値の参照元を開始ノードの `log_text` にする。
3. コード言語を `Python3` にして、以下のコードをそのまま貼り付ける
   （`../worksheet_pipeline.exported_from_dify.yml` の `stage1` ノードの `code` フィールドと
   一字一句同じもの）。

```python
import re

QUESTION_MARKERS = [
    "問1", "問2", "問3", "問4",
    "次の問いに答えよ", "正しい答えを選べ", "空欄を埋めよ",
    "出力を答えよ", "この関数は何を返すか", "次のコードの実行結果",
    "次の文を日本語に訳せ",
]
LOG_MARKERS = ["$ ", "> ", "User:", "Bot:", "ユーザー:", "ボット:", "===", "---", "実行結果:", "コマンド:"]


def main(log_text: str) -> dict:
    # Stage1（ルールベース）: 入力が「演習ログ」か「演習問題の直接の貼り付け」かを判定し、
    # ログを複数セッションに分割する。Rasa の意図分類ではなく、構造チェックなので
    # ここでは Code ノードでの文字列判定にしている（設計仕様書を参照）。
    text = (log_text or "").strip()

    has_log_marker = any(m in text for m in LOG_MARKERS) or bool(re.search(r"\d{4}-\d{2}-\d{2}", text))
    has_question_marker = any(m in text for m in QUESTION_MARKERS)
    ends_like_question = text.rstrip().endswith(("?", "？"))
    looks_like_question = (not has_log_marker) and (has_question_marker or (len(text) < 200 and ends_like_question))

    parts = re.split(r"(?m)^\s*(?:===+\s*セッション\s*\d*\s*===+|---+)\s*$", text)
    sessions = [p.strip() for p in parts if p.strip()]
    if not sessions:
        sessions = [text] if text else [""]

    refusal_message = (
        "この入力は演習の課題文そのものに見えます。この Bot は第1～8回の演習の"
        "ログ（コマンド履歴や Rasa/Dify ボットとのやりとり）を worksheet に書き写す手伝いを"
        "するものであり、課題の答えを直接出すことはしません。\n"
        "演習を実際にやったときのログ（コマンド実行履歴や、ボットとの会話の記録）を"
        "貼り付けてください。"
    ) if looks_like_question else ""

    return {
        "is_question": "yes" if looks_like_question else "no",
        "refusal_message": refusal_message,
        "session_count": len(sessions),
        "sessions": sessions,
    }
```

4. 「出力変数」を4つ追加する（コードの`return`が返す辞書のキーと、型をそろえる）。
   型を間違えると後段のノードで選択できなくなるので注意。

   | 変数名 | 型 |
   |---|---|
   | `is_question` | string |
   | `refusal_message` | string |
   | `session_count` | number |
   | `sessions` | array[string] |

**3. 「ログとして妥当か？」のIF/ELSEノードを追加する**

Stage1ノードの右の「+」から、**IF/ELSEノード**（「全体パイプラインとのつながり」で
説明済み）を追加する。

1. タイトルを `ログとして妥当か？` にする。
2. 条件を1つ作る: 変数 `stage1 / is_question`、演算子「である（is）」、値 `yes`。
   このケース名（Dify内部でのID）は `is_question` にしておく（後でこのケース名を使って
   終了ノードにつなぐため）。
3. この時点ではまだ先につながる具体的な処理（Stage2・終了ノード）が無いので、配線は
   「2. ブランチ先を作る」で行う。`is_question`が`yes`の場合の行き先は、終了ノードを
   新規に1つ作って `result` に `stage1.refusal_message` を割り当てる（詳しくは
   `04_stage4.md`の「終了ノードの作り方」や`05_ui.md`も参照。終了ノードの作り方自体は
   どのステージでも同じ）。`false`側（＝`is_question`が`no`）はStage2担当の
   `02_stage2.md`の手順へ続く。

### 本物のRasaに差し替える手順（イメージが使えるようになったら）

今のCodeノードを完全に置き換える必要はない。第9回教材と同じ「HTTPリクエスト→Codeでパース」の
形に拡張する形がおすすめ:

1. 開始ノードとStage1の間に **HTTPリクエスト** ノードを追加。
   - メソッド: POST、URL: `http://rasa-nlu:5005/model/parse`（`localhost`では届かないので注意、
     `~/Documents/week09-dify-rasa/README.md`参照）
   - ボディ(JSON): `{"text": "{{#start.log_text#}}"}`
2. Stage1のCodeノードの役割を、「HTTPリクエストの結果（Rasaの`intent`・`confidence`）を読んで
   `is_question` を決める」ように書き換える。`~/Documents/week09-dify-rasa/code/parse_rasa.py` が
   ちょうど同じ形（HTTPレスポンスのJSON文字列を受け取ってパースするコード）なので、それを参考に
   `intent`が`ask_homework_question`のような専用intentかどうかで判定する形に変えられる。
   ただし、そのためには `rasa-nlu/data/nlu.yml` に学習データとして「演習問題っぽい発話」の
   サンプルを足して再学習する必要がある（`sh rasa-nlu/train.sh`）。
   セッション分割（`sessions`配列を作る部分）は自然言語理解と無関係なので、Rasaに移さず
   そのままCodeノードに残してよい。

### テストの仕方

- 単体でテストしたい場合、Difyの「ワークフロー」編集画面で該当ノードを選択し「単独実行」
  （Code/HTTPノードは個別にテスト実行できる）。
- パイプライン全体としては、`../test-runs/test3_refusal_request.json` のような「演習問題文」を
  入力して `is_question="yes"` になること、`test1_single_request.json` のような実ログを入れて
  `is_question="no"`・`session_count=1` になることを確認する。

### v1を作っていて気づいたこと（つまずきポイント）

- Codeノードの「出力変数」の型は後で変えると、既存のノード間の接続が壊れることがある。
  最初に `array[string]` など型を決めてから作業した方がよい。
- `is_question` の判定条件を厳しくしすぎると、実ログでもたまたま「？」で終わる発話
  （例: ユーザーが入力した質問文がログにそのまま残っている場合）を誤判定しうる。
  「ログらしい痕跡が1つも無い」ことを必須条件にしているのはこのため。

## 参考: v1でこのステージが実際に使っている設定

上の「ゼロから作る手順」で組み立てたものは、実際にこのDify環境のv1アプリ
（app_id: `66927bec-7d2d-4acb-845d-c42d21b374a4`）で動いている設定そのもの。
ノードIDは `stage1`、タイトルは `Stage1: ログが1つか?（ルールベース／Rasa代用）`。
比較・確認したい場合は `../worksheet_pipeline.exported_from_dify.yml` の `stage1` という
IDのノードを見れば、上のコードと完全に一致しているはず。
