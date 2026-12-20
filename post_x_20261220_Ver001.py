#!/usr/bin/env python3
"""補助金アラート X（旧Twitter）自動投稿 Ver001
毎朝のサイト更新後に site/status.json を読み、「今日の新着○件」を1件だけ投稿する。標準ライブラリのみ。
 - X APIのキー4つ（環境変数）が無ければ何もしない（＝設定するまでは無効）
 - 新着0件の日、取得に異常（warnings）がある日は投稿しない（間違った件数を流さないため）
 - 本文にURLを入れると1投稿 $0.20、入れなければ $0.015（2026年の従量課金）。既定はURLなし＝プロフィールのリンクへ誘導。
   リポジトリ変数 X_WITH_URL=1 にするとサイトURLを本文に入れる。
 - 掲載元の記事タイトルは載せない（J-Net21の転載承諾前のため、件数と地域の集計だけを流す）
使い方:  python3 post_x_20261220_Ver001.py            # 投稿
        python3 post_x_20261220_Ver001.py --dry-run  # 本文を表示するだけ
"""
import base64, hashlib, hmac, json, os, re, secrets, sys, time, urllib.parse, urllib.request
from pathlib import Path

STATUS = Path(__file__).resolve().parent / "site" / "status.json"
ENDPOINT = "https://api.x.com/2/tweets"
KEYS = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET")

def weight(text):
    """Xの文字数（日本語などは2、半角英数は1、URLは23）。上限280。"""
    text = re.sub(r"https?://\S+", "x" * 23, text)
    return sum(1 if (o <= 4351 or 8192 <= o <= 8205 or 8208 <= o <= 8223 or 8242 <= o <= 8247) else 2 for o in map(ord, text))

def compose(st, with_url, site_url):
    m, d = int(st["date"][5:7]), int(st["date"][8:10])
    prefs = list(st.get("new_by_pref", {}).items())
    tail = (f"地域別・締切順の一覧はこちら {site_url}" if with_url else "地域別・締切順の一覧はプロフィールのリンクから")
    for k in (3, 2, 1, 0):
        lines = [f"【{m}/{d}の新着 補助金・助成金】", f"今日は新たに{st['new']}件を掲載しました。"]
        if prefs[:k]:
            lines.append("多い地域：" + "／".join(f"{p}{n}件" for p, n in prefs[:k]))
        lines += [tail, "#補助金 #助成金 #中小企業"]
        text = "\n".join(lines)
        if weight(text) <= 280: return text
    return text

def oauth_header(method, url, keys):
    ck, cs, tk, ts = keys
    p = {"oauth_consumer_key": ck, "oauth_nonce": secrets.token_hex(16), "oauth_signature_method": "HMAC-SHA1",
         "oauth_timestamp": str(int(time.time())), "oauth_token": tk, "oauth_version": "1.0"}
    q = lambda s: urllib.parse.quote(s, safe="~")
    base = "&".join([method, q(url), q("&".join(f"{q(k)}={q(v)}" for k, v in sorted(p.items())))])
    p["oauth_signature"] = base64.b64encode(hmac.new(f"{q(cs)}&{q(ts)}".encode(), base.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join(f'{q(k)}="{q(v)}"' for k, v in sorted(p.items()))

def post(text, keys):
    req = urllib.request.Request(ENDPOINT, data=json.dumps({"text": text}).encode(), method="POST",
        headers={"Authorization": oauth_header("POST", ENDPOINT, keys), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"X投稿に失敗: HTTP {e.code} {e.read().decode('utf-8', 'replace')[:500]}")

def main():
    dry = "--dry-run" in sys.argv
    st = json.loads(STATUS.read_text("utf-8"))
    if st.get("warnings"):
        print("取得に異常があるため投稿しません:", st["warnings"]); return
    if not st.get("new"):
        print("新着0件のため投稿しません"); return
    text = compose(st, os.environ.get("X_WITH_URL") == "1", os.environ.get("SITE_URL", "https://hojokin.sirabe.jp"))
    print(text, f"\n（{weight(text)}/280）")
    keys = [os.environ.get(k, "") for k in KEYS]
    if dry: return
    if not all(keys):
        print("Xのキーが未設定のため投稿しません（GitHubのSecretsに", ", ".join(KEYS), "を登録すると有効になります）"); return
    res = post(text, keys)
    print("投稿しました:", f"https://x.com/i/web/status/{res.get('data', {}).get('id', '')}")

if __name__ == "__main__":
    main()
