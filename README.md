# 補助金 新着アラート

デジタル庁「jGrants」公開APIと中小機構「J-Net21 支援情報ヘッドライン」から、国・県・市町村の補助金を毎朝自動で取得し、
都道府県・業種・キーワードで絞れる一覧ページと、都道府県別の新着RSSを生成します。

- `jgrants_alert_20261219_Ver004.py` … 取得・差分判定・サイト生成（標準ライブラリのみ）
- `template_20261219_Ver004.html` … 一覧ページのひな形
- `data/subsidies.json` … 取得済みデータ（前日との差分で「新着」を判定）
- `.github/workflows/daily_20261219_Ver004.yml` … 毎朝6時(JST)に実行し GitHub Pages へ公開

ローカル実行: `python3 jgrants_alert_20261219_Ver004.py`（`--mock` でサンプルデータ）
