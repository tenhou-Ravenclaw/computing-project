# チームの v1 の Stage2 のコードノード（docs/team/02_stage2.md から一字一句そのまま取り出したもの）。
# Stage1 の出力を Stage2 に通して確かめる用。
#
# MAX_CHARS_PER_SESSION は3000→6000に変更した(2026-12-26)。本物の第9回・第10回worksheetで
# 使うような1セッション分の実験結果メモ(Step0〜5、10発話のRasa/LLM比較、T1〜T6の固定テストなど)
# を実際に作って通したところ、4224字あり3000字上限で後半(Step4の直した後・Step5・考察用メモ)が
# 丸ごと切り捨てられていた。02_stage2.mdが指示するとおり、ローカルLLM(2.4Bモデル)のコンテキストと
# 応答時間とのバランスを見て、セッション1件分が収まる範囲で最小限(6000字)に留めている。
# kishinon/Stage2__LLMに複数リクエスト_ルールベース_Rasa代用_.yml の同じ定数も合わせて変更した。
MAX_CHARS_PER_SESSION = 6000


def main(session_count: float, sessions: list) -> dict:
    # Stage2（ルールベース・「LLMに複数リクエスト」）: Stage1 の結果をもとに、
    # Stage3 の LLM に渡す内容を組み立てる。セッションが複数あるときは、
    # どのセッションがどの試行に対応するか分かるように区切って1つのメモにまとめる。
    # v1 では実際の LLM 呼び出しは Stage3 で1回だけ行う（理由は設計仕様書の「今後の課題」参照）。
    n = int(session_count)
    trimmed = [str(s)[:MAX_CHARS_PER_SESSION] for s in (sessions or [])]

    if n <= 1:
        combined_notes = trimmed[0] if trimmed else ""
        request_mode = "single"
    else:
        blocks = [f"--- セッション{i + 1} ---\n{s}" for i, s in enumerate(trimmed)]
        header = (
            f"以下は{n}件の別々の演習セッションのログです。すべてのセッションの内容を"
            "使って 1 つの worksheet を埋めてください。"
            "セッションごとに異なる試行（Step 2 の表の"
            "行など）に対応している場合があります。"
        )
        combined_notes = header + "\n\n" + "\n\n".join(blocks)
        request_mode = "multiple"

    return {"combined_notes": combined_notes, "request_mode": request_mode}
