#!/usr/bin/env python3
"""X（旧Twitter）の初回認証 Ver001 … 自分のPCで一度だけ実行し、GitHub Secrets に登録する X_REFRESH_TOKEN を取得する。
標準ライブラリのみ。X開発者コンソールのアプリ設定で次を済ませておくこと:
  - User authentication settings: App permissions = Read and write / Type of App = Web App, Automated App or Bot
  - Callback URI に  http://127.0.0.1:8765/callback  を登録
使い方:  python x_auth_20261220_Ver001.py
  → Client ID と Client Secret を貼り付け → ブラウザでXの許可画面が開くので「Authorize app」
  → 画面に出たリフレッシュトークンを GitHub Secrets の X_REFRESH_TOKEN に登録
"""
import base64, hashlib, http.server, json, secrets, urllib.error, urllib.parse, urllib.request, webbrowser

REDIRECT = "http://127.0.0.1:8765/callback"
SCOPES = "tweet.read tweet.write users.read offline.access"

def main():
    cid = input("Client ID: ").strip()
    csec = input("Client Secret: ").strip()
    verifier = secrets.token_urlsafe(64)[:100]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(16)
    url = "https://x.com/i/oauth2/authorize?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": cid, "redirect_uri": REDIRECT, "scope": SCOPES,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256"})
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if "code" in q or "error" in q: got.update(q)
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write("認証を受け取りました。このタブは閉じて、コマンドの画面に戻ってください。".encode())
        def log_message(self, *a): pass

    srv = http.server.HTTPServer(("127.0.0.1", 8765), H)
    print("\nブラウザでXの許可画面を開きます。開かない場合は次のURLを開いてください:\n" + url + "\n")
    webbrowser.open(url)
    while not got: srv.handle_request()
    if got.get("state") != state or "code" not in got:
        raise SystemExit(f"認証できませんでした: {got}")
    basic = base64.b64encode(f"{cid}:{csec}".encode()).decode()
    req = urllib.request.Request("https://api.x.com/2/oauth2/token", method="POST",
        data=urllib.parse.urlencode({"code": got["code"], "grant_type": "authorization_code",
                                     "redirect_uri": REDIRECT, "code_verifier": verifier}).encode(),
        headers={"Authorization": "Basic " + basic, "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: tok = json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"トークン取得に失敗: HTTP {e.code} {e.read().decode('utf-8', 'replace')}")
    if not tok.get("refresh_token"):
        raise SystemExit(f"リフレッシュトークンがありません（offline.access の許可が必要）: {tok}")
    print("\n成功しました。次の値を GitHub の Secrets に X_REFRESH_TOKEN として登録してください:\n")
    print(tok["refresh_token"])
    print("\n（この値は他人に見せないでください。登録後はこの画面を閉じてOK）")

if __name__ == "__main__":
    main()
