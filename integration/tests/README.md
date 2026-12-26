# tests/

本物の第9回実習（Rasa/LLM比較演習）を学生が実際にやったときに書きそうな「実験結果メモ」を
現実的な内容で作成したもの（学生の実データではなく、こちらで作成したサンプル）。
`tests/step2.txt`・`tests/step4.txt`（starterキット同梱の固定テスト文面）をそのまま使っている。

- `log_full_session.txt`: Step0〜5を1回のセッションで行った場合のログ（4224字）。
  `MAX_CHARS_PER_SESSION`が3000字だった時点ではStep4の「直した後」以降が切り捨てられていた。
- `log_two_sessions.txt`: 同じ実習を2回に分けて行った場合のログ（`---`区切りで2セッション）。
- `log_direct_question.txt`: 演習の課題そのもの（「問3.」で始まる設問）を貼り付けた場合。

課題の指示文（設問調ではない長文）を貼り付けた場合のフィクスチャは
`hira/tests/real_assignment_doc_week09.md`にある（hira担当のStage1用）。
