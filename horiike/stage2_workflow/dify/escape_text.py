# Dify の「コード」ノード: コード（JSON 用にエスケープする）
#
# 貼り付けたログには改行・" ・ \ が入るため、そのまま HTTP リクエストの
# JSON ボディに差し込むと JSON が壊れることがある。ここで JSON の文字列にしておく。
#
# 先頭に "#" の1行を付ける。Rasa は / で始まる文（/home/... のようなパス）を
# 「/intent名」の命令として扱い、正規表現を1つも使わなくなるため。
# 付けた行は、次の stage1.py が取り除く（2つのファイルの PREFIX は同じにする）。
#
# 入力変数:  text       … 開始ノードの log_text
# 出力変数:  json_text  (String) … 前後の " も含んだ JSON の文字列
#
# HTTP リクエスト（Rasa）のボディ（JSON）は次のようにする（json_text の前後に " を付けない）:
#   {"text": {{json_text}}}
import json

PREFIX = "#\n"


def main(text: str) -> dict:
    return {"json_text": json.dumps(PREFIX + (text or ""), ensure_ascii=False)}
