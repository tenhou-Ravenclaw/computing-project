"""Stage4: 考察が書かれているかを調べる（Dify のコードノードと同じ処理）。

- extract_zones: md から「答えを書く領域」の文を取り出す（ルールベース）
- make_bodies:   Rasa（/model/parse）に送る JSON 文字列に直す
- count_kosatsu: Rasa の返事のうち、kosatsu と判定された数を数える
"""
import json
import re


def _label_split(text):
    """「ラベル:答え」の答え側を返す。答えが無ければ None。"""
    off = 0
    m = re.match(r'^\d+(?:-\d+)*\s*[:：]\s*', text)  # 先頭の「4-2:」は飛ばす
    if m:
        off = m.end()
    body = text[off:]
    # `...` の中は「:」を探す対象から外す
    masked = re.sub(r'`[^`]*`', lambda x: 'x' * len(x.group(0)), body)
    for mm in re.finditer(r'[:：]', masked):
        i = mm.start()
        if masked[i:i + 3] == '://':  # URL の「http://」
            continue
        return body[i + 1:].strip()
    return None


def extract_zones(md):
    zones = []
    skip = False
    in_kosatsu = False
    in_ans = False
    for line in md.splitlines():
        s = line.strip()
        if s.startswith('#'):
            skip = s.startswith(('## 基本情報', '## 最後の確認'))
            in_kosatsu = '考察' in s.lstrip('#').strip()
            in_ans = False
            continue
        if skip:
            continue
        if re.match(r'^\d+\.', s):
            in_ans = False
            continue
        m = re.match(r'^記入欄[^:：]*[:：](.*)$', s)
        if m:
            in_ans = True
            if m.group(1).strip():
                zones.append(m.group(1).strip())
            continue
        if in_ans:
            if s:
                zones.append(re.sub(r'^- ', '', s))
            continue
        # 「- ラベル:答え」形式の箇条書きは、考察セクション配下にあるときだけ拾う。
        # 考察以外（Step0/1/3/5 のようなデータ入力欄）まで拾うと、未記入の考察欄が
        # あっても Step 側の記入済み項目のせいで零件にならず、README の「0件なら
        # Rasa を呼ばない＝未記入」のショートカットが効かなくなる(既知のバグ)。
        if in_kosatsu and s.startswith('- '):
            ans = _label_split(s[2:])
            if ans:
                zones.append(ans)
    return zones


def make_bodies(zones):
    return [json.dumps({'text': z}, ensure_ascii=False) for z in zones]


def count_kosatsu(results, threshold=0.9):
    n = 0
    for r in results:
        try:
            d = json.loads(r)
        except Exception:
            continue
        it = d.get('intent', {})
        if it.get('name') == 'kosatsu' and it.get('confidence', 0) >= threshold:
            n += 1
    return n
