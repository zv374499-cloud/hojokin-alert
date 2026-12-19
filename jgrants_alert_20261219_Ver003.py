#!/usr/bin/env python3
"""補助金 新着アラート Ver003（Ver002: タイトルの地名から地域を推定 / Ver003: 中小機構J-Net21から県・市町村の補助金も収集）
jGrants公開API（デジタル庁）から受付中の補助金を毎日取得し、
 - data/subsidies.json   … 全件（前回との差分で「新着」判定）
 - site/index.html       … 都道府県・業種・キーワードで絞れる一覧ページ（新着・締切順）
 - site/rss/<都道府県>.xml … 都道府県別の新着RSS（無料版のアラート）
を作る。サーバ不要。GitHub Actions等で毎朝動かせば勝手に更新される。
使い方:  python3 jgrants_alert_20261219_Ver003.py          # 本番API
        python3 jgrants_alert_20261219_Ver003.py --mock   # サンプルデータで動作確認
"""
import json, os, re, sys, time, html, datetime, urllib.request, urllib.parse
from pathlib import Path

API = "https://api.jgrants-portal.go.jp/exp/v1/public"
KEYWORDS = ["補助金", "助成金", "支援事業", "事業"]  # 検索は2文字以上のキーワード必須
BASE = Path(__file__).resolve().parent
DATA, SITE = BASE / "data", BASE / "site"
SITE_URL = os.environ.get("SITE_URL", "https://example.github.io/hojokin")
PREFS = ["北海道","青森県","岩手県","宮城県","秋田県","山形県","福島県","茨城県","栃木県","群馬県","埼玉県","千葉県","東京都","神奈川県",
 "新潟県","富山県","石川県","福井県","山梨県","長野県","岐阜県","静岡県","愛知県","三重県","滋賀県","京都府","大阪府","兵庫県","奈良県",
 "和歌山県","鳥取県","島根県","岡山県","広島県","山口県","徳島県","香川県","愛媛県","高知県","福岡県","佐賀県","長崎県","熊本県",
 "大分県","宮崎県","鹿児島県","沖縄県"]
JST = datetime.timezone(datetime.timedelta(hours=9))

def get(path, params=None):
    url = f"{API}{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "hojokin-alert/0.1"})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:
            if i == 2: raise
            time.sleep(3 * (i + 1))

JN = "https://j-net21.smrj.go.jp"
UA = "hojokin-alert/0.3 (+https://github.com/zv374499-cloud/hojokin-alert)"

def get_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == 2: raise
            time.sleep(5 * (i + 1))

def jdate(t):
    """'2027年1月29日' / '令和9年1月29日' → '2027-01-29'"""
    m = re.search(r"(令和|R)?\s*(\d{1,4})年\s*(\d{1,2})月\s*(\d{1,2})日", t or "")
    if not m:
        m2 = re.search(r"(令和|R)?\s*(\d{1,4})年\s*(\d{1,2})月末", t or "")
        if not m2: return ""
        y = int(m2[2]) + (2018 if m2[1] else 0); mo = int(m2[3])
        nxt = datetime.date(y + (mo == 12), mo % 12 + 1, 1)
        return (nxt - datetime.timedelta(days=1)).isoformat()
    y = int(m[2]) + (2018 if m[1] else 0)
    return f"{y:04d}-{int(m[3]):02d}-{int(m[4]):02d}"

def jn_item(id_, title, region, published, end, org, cat):
    t = re.sub(r"^【[^】]*】(補助金・助成金|融資|補助金・助成金・融資)?：?", "", title).strip("「」 ")
    return {"id": "jn-" + id_, "title": t, "target_area_search": region or "全国", "subsidy_max_limit": 0,
            "acceptance_end_datetime": end, "institution_name": org, "_purpose": cat, "_industry": "",
            "_url": f"{JN}/snavi/articles/{id_}", "_published": published, "_src": "jnet21"}

def fetch_jnet(known, max_pages):
    """J-Net21 支援情報ヘッドライン（補助金・助成金・融資）。RSS＋検索結果の新着順ページを、既知の記事に当たるまで読む。"""
    found = {}
    try:
        x = get_text(f"{JN}/snavi/support/support.xml")
        for it in re.findall(r"<item>(.*?)</item>", x, re.S):
            g = lambda k: (re.search(rf"<{k}>(.*?)</{k}>", it, re.S) or [None, ""])[1]
            id_ = re.search(r"articles/(\d+)", g("link"))
            if not id_: continue
            d = re.sub(r"<!\[CDATA\[|\]\]>", "", g("description"))
            lab = re.search(r"<rdf:label>(.*?)</rdf:label>", it)
            org = re.search(r"^【([^】]*)】", html.unescape(g("title")))
            found["jn-" + id_[1]] = jn_item(id_[1], html.unescape(g("title")), lab[1] if lab else "",
                g("dc:date")[:10], jdate((re.search(r"(申請期限|募集期間|受付期間)[：:]([^\n]*)", d) or [None, "", ""])[2].split("～")[-1]),
                org[1] if org else "", "")
    except Exception as e:
        print("J-Net21 RSS失敗", e)
    stale = 0
    for page in range(1, max_pages + 1):
        try:
            s = get_text(f"{JN}/snavi2/results.php?search_exec=1&category=2&page={page}&sort=publish_date_default&period=1&displaysort=DESC&displaycount=10")
        except Exception as e:
            print("J-Net21 一覧失敗", page, e); break
        arts = re.findall(r'<article class="pickup-item">(.*?)</article>', s, re.S)
        if not arts: break
        fresh = 0
        for a in arts:
            g = lambda k: html.unescape((re.search(k + r'="([^"]*)"', a) or [None, ""])[1])
            id_ = g("data-id")
            if not id_: continue
            per = re.search(r"募集期間：</dt>\s*<dd>([^<]*)", a); org = re.search(r"実施機関：</dt>\s*<dd>([^<]*)", a)
            key = "jn-" + id_
            if key not in known: fresh += 1
            found.setdefault(key, jn_item(id_, g("data-title"), g("data-region"), jdate(g("data-date")),
                jdate((per[1] if per else "").split("～")[-1]), org[1].strip() if org else "", g("data-category")))
        stale = stale + 1 if fresh == 0 else 0
        if stale >= 2: break  # 2ページ続けて既知の記事だけ＝追いついた
        time.sleep(2)
    return found

def fetch_all():
    found = {}
    for kw in KEYWORDS:
        res = get("/subsidies", {"keyword": kw, "sort": "created_date", "order": "DESC", "acceptance": "1"})
        for s in res.get("result", []):
            found[s["id"]] = s
        time.sleep(1)
    return found

def fetch_detail(sid):
    d = get(f"/subsidies/id/{sid}").get("result", [{}])
    d = d[0] if isinstance(d, list) and d else d
    for k in ("application_guidelines", "outline_of_grant", "application_form"):  # 添付PDF(base64)は重いので捨てる
        d.pop(k, None)
    return d

def mock():
    now = datetime.datetime.now(JST)
    def dt(days): return (now + datetime.timedelta(days=days)).isoformat()
    rows = [
        ("a1","ものづくり・商業・サービス生産性向上促進補助金","全国",12500000,dt(-10),dt(40),"製造業/卸売業/小売業","新たな事業を行いたい"),
        ("a2","大分県 中小企業DX推進補助金","大分県",3000000,dt(-1),dt(25),"全業種","設備整備・IT導入をしたい"),
        ("a3","岐阜県 省エネ設備導入支援事業","岐阜県",5000000,dt(-30),dt(6),"製造業","エコ・SDGs活動支援がほしい"),
        ("a4","小規模事業者持続化補助金","全国",2000000,dt(-3),dt(60),"全業種","販路拡大・海外展開をしたい"),
        ("a5","東京都 創業助成事業","東京都",4000000,dt(-0.5),dt(14),"全業種","新たな事業を行いたい"),
    ]
    return {r[0]: {"id": r[0], "title": r[1], "name": r[0], "target_area_search": r[2], "subsidy_max_limit": r[3],
                   "acceptance_start_datetime": r[4], "acceptance_end_datetime": r[5], "institution_name": "サンプル",
                   "_industry": r[6], "_purpose": r[7]} for r in rows}

def main():
    use_mock = "--mock" in sys.argv
    DATA.mkdir(exist_ok=True); (SITE / "rss").mkdir(parents=True, exist_ok=True)
    db_path = DATA / "subsidies.json"
    db = json.loads(db_path.read_text("utf-8")) if db_path.exists() else {}
    today = datetime.datetime.now(JST).date().isoformat()
    current = mock() if use_mock else fetch_all()
    jn = {} if use_mock else fetch_jnet(db, int(os.environ.get("JNET_MAX_PAGES", "30")))

    for sid, s in current.items():
        rec = db.get(sid)
        if rec is None:  # 新着
            rec = {"first_seen": today}
            if not use_mock:
                try:
                    d = fetch_detail(sid); time.sleep(1)
                    s["_industry"] = d.get("industry", ""); s["_purpose"] = d.get("use_purpose", "")
                    s["_url"] = d.get("front_subsidy_detail_page_url", ""); s["_catch"] = d.get("subsidy_catch_phrase", "")
                except Exception as e:
                    print("detail失敗", sid, e)
        rec.update({k: v for k, v in s.items()}); rec["active"] = True
        db[sid] = {**db.get(sid, {}), **rec}
    for sid in db:
        if sid not in current and not sid.startswith("jn-"): db[sid]["active"] = False
    for sid, s in jn.items():
        rec = db.get(sid, {"first_seen": today}); rec.update(s); db[sid] = rec
    for sid, rec in db.items():
        if sid.startswith("jn-"):  # 締切が過ぎたもの、締切不明で掲載から90日超のものは非表示
            end = rec.get("acceptance_end_datetime") or ""
            pub = rec.get("_published") or rec["first_seen"]
            rec["active"] = (end >= today) if end else (pub >= (datetime.date.fromisoformat(today) - datetime.timedelta(days=90)).isoformat())
    db_path.write_text(json.dumps(db, ensure_ascii=False, indent=1), "utf-8")

    active = [s for s in db.values() if s.get("active")]
    new = [s for s in active if s["first_seen"] == today]
    build_site(active, today)
    build_rss(active)
    print(f"受付中 {len(active)}件 / 本日の新着 {len(new)}件 → {SITE/'index.html'}")

# 政令市・中核市など → 都道府県（タイトルに県名がない市の案件用）
CITY = {"札幌":"北海道","旭川":"北海道","函館":"北海道","仙台":"宮城県","いわき":"福島県","郡山":"福島県","宇都宮":"栃木県","前橋":"群馬県","高崎":"群馬県",
 "さいたま":"埼玉県","川越":"埼玉県","川口":"埼玉県","越谷":"埼玉県","船橋":"千葉県","柏":"千葉県","横浜":"神奈川県","川崎":"神奈川県","相模原":"神奈川県",
 "横須賀":"神奈川県","八王子":"東京都","金沢":"石川県","豊橋":"愛知県","岡崎":"愛知県","豊田":"愛知県","一宮":"愛知県","名古屋":"愛知県","浜松":"静岡県",
 "堺":"大阪府","豊中":"大阪府","吹田":"大阪府","高槻":"大阪府","枚方":"大阪府","東大阪":"大阪府","八尾":"大阪府","寝屋川":"大阪府","神戸":"兵庫県","姫路":"兵庫県",
 "尼崎":"兵庫県","明石":"兵庫県","西宮":"兵庫県","倉敷":"岡山県","福山":"広島県","呉":"広島県","下関":"山口県","松山":"愛媛県","北九州":"福岡県","久留米":"福岡県",
 "佐世保":"長崎県","那覇":"沖縄県","大津":"滋賀県","四日市":"三重県","松本":"長野県","甲府":"山梨県","上越":"新潟県","八戸":"青森県","盛岡":"岩手県"}
def stem(p): return p if p == "北海道" else p[:-1]

def areas(s):
    a = s.get("target_area_search") or ""
    if "全国" in a or not a:
        t = s.get("title", "")
        hit = [p for p in PREFS if stem(p) in t] or sorted({v for k, v in CITY.items() if k + "市" in t})
        return hit or PREFS
    return [p for p in PREFS if p in a]

def build_rss(active):
    for p in PREFS:
        items = sorted([s for s in active if p in areas(s)], key=lambda s: s["first_seen"], reverse=True)[:50]
        x = "".join(f"<item><title>{html.escape(s.get('title',''))}</title><link>{html.escape(link(s))}</link>"
                    f"<guid>{s['id']}</guid><pubDate>{s['first_seen']}</pubDate>"
                    f"<description>{html.escape(desc(s))}</description></item>" for s in items)
        (SITE / "rss" / f"{p}.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{p}で使える補助金 新着</title>'
            f"<link>{SITE_URL}</link><description>jGrants掲載の受付中補助金</description>{x}</channel></rss>", "utf-8")

def jst_date(v):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v or "")): return v
    try: return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(JST).date().isoformat()
    except Exception: return str(v or "")[:10]

def link(s): return s.get("_url") or f"https://www.jgrants-portal.go.jp/subsidy/{s['id']}"
def desc(s):
    m = s.get("subsidy_max_limit")
    return f"上限 {int(m):,}円 / 締切 {jst_date(s.get('acceptance_end_datetime'))}" if m else f"締切 {jst_date(s.get('acceptance_end_datetime'))}"

def build_site(active, today):
    rows = [{"id": s["id"], "t": s.get("title", ""), "a": areas(s) if len(areas(s)) < 47 else ["全国"],
             "m": s.get("subsidy_max_limit") or 0, "e": jst_date(s.get("acceptance_end_datetime")),
             "n": s["first_seen"] == today, "f": s["first_seen"], "i": s.get("_industry", ""), "p": s.get("_purpose", ""),
             "o": s.get("institution_name") or "", "u": link(s), "s": s.get("_src", "jgrants")} for s in active]
    tpl = (BASE / "template_20261219_Ver003.html").read_text("utf-8")
    out = tpl.replace("/*DATA*/[]", json.dumps(rows, ensure_ascii=False)).replace("{{UPDATED}}", today)
    (SITE / "index.html").write_text(out, "utf-8")

if __name__ == "__main__":
    main()
