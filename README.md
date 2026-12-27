# 補助金 新着アラート

デジタル庁「jGrants」公開APIと「サイタくん」補助金公開データ（https://www.subsidy-support.tech/data 、CDLA-Permissive-2.0）から、国・県・市町村の補助金を毎朝自動で取得し、
都道府県・業種・キーワードで絞れる一覧ページと、都道府県別の新着RSSを生成します。

- `jgrants_alert_20261227_Ver006.py` … 取得・差分判定・サイト生成（標準ライブラリのみ）
- `template_20261227_Ver005.html` … 一覧ページのひな形
- `data/subsidies.json` … 取得済みデータ（前日との差分で「新着」を判定）
- `post_x_20261220_Ver001.py` … 今日の新着件数をXに投稿（OAuth 2.0。Secretsの `X_CLIENT_ID` `X_CLIENT_SECRET` `X_REFRESH_TOKEN` を登録すると有効。本文にURLを入れるならリポジトリ変数 `X_WITH_URL=1`）
- `x_auth_20261220_Ver001.py` … `X_REFRESH_TOKEN` を取るための初回認証（自分のPCで一度だけ実行）
- `data/x_token.enc` … 使うたびに新しくなるXのリフレッシュトークンの最新版（`X_CLIENT_SECRET` を鍵にAES暗号化）
- `.github/workflows/daily_20261227_Ver007.yml` … 毎朝6時(JST)に実行し GitHub Pages へ公開

ローカル実行: `python3 jgrants_alert_20261227_Ver006.py`（`--mock` でサンプルデータ）

## 失敗通知
毎朝の実行で、取得エラー・タイムアウト・取得件数0件・公開データの取得失敗・件数の急減・X投稿失敗のいずれかがあると、
ラベル `update-failure` の Issue を立てて持ち主にメンションします（GitHubからメール・アプリ通知が届く）。次に正常に終わった実行で自動的に閉じます。
実行結果の集計は `site/status.json`（公開）にも出力しています。

## アクセス計測
公開の直前に `add_analytics_20261227_Ver001.py` が全ページへ Cloudflare Web Analytics のタグとフッターの説明文を入れます（Cookie不使用）。
トークンはファイル先頭の `TOKEN`。sirabe.jp の全サブドメインで共通です。空にすると計測を止められます。

## J-Net21について
中小機構J-Net21の情報は商用目的で使えない（2026-12-21回答）ため、Ver006で取得をやめました。公開データのうち、リンク先がJ-Net21の行と、
J-Net21の見出しと同じ書き方の行も取り込み時に除いています。`license_cdla_permissive_2_0_20261227_Ver001.txt` は公開データのライセンス文で、サイトにも置きます。
