# チームの v1 の Stage2 のコードノード（docs/team/02_stage2.md から一字一句そのまま取り出したもの）。
# Stage1 の出力を Stage2 に通して確かめる用。書き換えない。
MAX_CHARS_PER_SESSION = 3000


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
