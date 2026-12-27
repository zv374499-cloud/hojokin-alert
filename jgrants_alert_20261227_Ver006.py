#!/usr/bin/env python3
"""補助金 新着アラート Ver006（Ver006: 県・市町村分の収集元をJ-Net21からサイタくん公開データ（CDLA-Permissive-2.0）に差し替え / Ver005: 実行結果を site/status.json に出力し、取得の異常を警告として記録（失敗通知・X投稿用） / Ver004: 都道府県別の静的ページ・sitemap.xml・robots.txt を生成して検索に載せる / Ver002: タイトルの地名から地域を推定 / Ver003: 中小機構J-Net21から県・市町村の補助金も収集）
jGrants公開API（デジタル庁）から受付中の補助金を毎日取得し、
 - data/subsidies.json   … 全件（前回との差分で「新着」判定）
 - site/index.html       … 都道府県・業種・キーワードで絞れる一覧ページ（新着・締切順）
 - site/rss/<都道府県>.xml … 都道府県別の新着RSS（無料版のアラート）
を作る。サーバ不要。GitHub Actions等で毎朝動かせば勝手に更新される。
使い方:  python3 jgrants_alert_20261227_Ver006.py          # 本番API
        python3 jgrants_alert_20261227_Ver006.py --mock   # サンプルデータで動作確認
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
WARN = []  # 取得の異常（毎朝のチェックで通知する）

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

SAITA = "https://www.subsidy-support.tech/data/subsidies/all"  # サイタくん補助金公開データ（CDLA-Permissive-2.0）
UA = "hojokin-alert/0.6 (+https://github.com/zv374499-cloud/hojokin-alert)"

def get_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == 2: raise
            time.sleep(5 * (i + 1))

CATS = {"new_technology": "新技術", "it": "情報通信・IT", "entertainment": "娯楽", "professional": "専門サービス", "agriculture": "農林漁業",
        "construction": "建設・製造", "wholesale": "卸売・小売", "finance": "金融", "realestate": "不動産", "hospitality": "宿泊・飲食", "medical": "医療・福祉"}
PURPS = {"capex": "設備投資", "it_intro": "IT導入", "rd": "研究開発", "hr": "人材・雇用", "market": "販路開拓", "startup": "創業", "succession": "事業承継"}
SK_TYPES = {"subsidy", "grant", "benefit", "interest_subsidy", "loan"}  # 信用保証の認定・税制・出資などは載せない
# 補助金ではない手続きページ（設備投資計画やセーフティネット保証の「認定」）
SK_NOT_SUBSIDY = re.compile(r"導入計画|先端設備等|経営力向上計画|セーフティネット保証|信用保険法")
SK_CLOSED = re.compile(r"(受付|募集|申請|事業)(を|は)?終了|終了しました|受付停止")
# J-Net21（商用目的の取得・編集・掲載は不可）の見出しと同じ書き方の行。由来が疑わしいので使わない
SK_JNET_STYLE = re.compile(r"^【[^】]*】\s*(補助金・助成金|融資・貸付|支援情報)[^：:]{0,12}[：:]")
SK_MIN = 3000  # これより少なければ配布側の異常とみなし、前日のデータを残す

def title_deadline(t):
    """題名の「〜2026年9月18日」のような終わりの日付を読む（締切欄が空の行用）。"""
    m = re.search(r"[～〜~]\s*(20\d\d)年(\d{1,2})月(\d{1,2})日", t)
    return valid_date(f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}") if m else ""

def valid_date(v):
    try: return datetime.date.fromisoformat(str(v)).isoformat()
    except ValueError: return ""

def sk_item(x):
    """公開データの1行 → 掲載用の項目。載せない行は None。"""
    t, u, end = (x.get("title") or "").strip(), x.get("detailed_url") or "", valid_date(x.get("application_deadline"))
    if not t or not re.match(r"https?://", u) or not x.get("is_open", True): return None
    end = end or title_deadline(t)
    host = urllib.parse.urlparse(u).hostname or ""
    if host.endswith("smrj.go.jp") or SK_JNET_STYLE.search(t): return None
    if host.endswith("jgrants-portal.go.jp"): return None  # jGrantsは本家のAPIから取る
    if x.get("support_type") not in SK_TYPES or SK_NOT_SUBSIDY.search(t) or SK_CLOSED.search(t): return None
    prefs = [p for p in x.get("prefectures") or [] if p in PREFS or p == "全国"]
    if not prefs: return None
    m = x.get("maximum_amount")
    return {"id": f"sk-{x['id']}", "title": t, "target_area_search": " / ".join(prefs),
            "subsidy_max_limit": int(m) if isinstance(m, (int, float)) and m > 1 else 0,
            "acceptance_end_datetime": end, "institution_name": x.get("institution_name") or "",
            "_purpose": " / ".join(PURPS[k] for k in x.get("purposes") or [] if k in PURPS),
            "_industry": " / ".join(CATS[k] for k in x.get("categories") or [] if k in CATS),
            "_url": u, "_updated": (x.get("updated_at") or "")[:10], "_src": "saita"}

def fetch_saita():
    """サイタくん補助金公開データ（募集中の全件）。取れない・少なすぎる日は None を返し、前日のデータを使い続ける。"""
    try:
        d = json.loads(get_text(SAITA)); rows = d["subsidies"]
        gen = datetime.datetime.fromisoformat(d["generated_at"].replace("Z", "+00:00"))
        items = {i["id"]: i for i in map(sk_item, rows) if i}
    except Exception as e:
        WARN.append(f"サイタくん公開データの取得に失敗（前日のデータを表示中）: {e}"); return None
    if len(items) < SK_MIN:
        WARN.append(f"サイタくん公開データが{len(items)}件しかありません（前日のデータを表示中）"); return None
    if (datetime.datetime.now(JST) - gen).days >= 3: WARN.append(f"サイタくん公開データが{gen.date()}から更新されていません")
    return items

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
    db = {k: v for k, v in db.items() if not k.startswith("jn-")}  # J-Net21分は使わない
    sk = None if use_mock else fetch_saita()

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
        if sid not in current and not sid.startswith("sk-"): db[sid]["active"] = False
    if sk is not None:
        first = not any(k.startswith("sk-") for k in db)  # 初回の取り込みは全件が「新着」にならないよう、配布元の更新日を使う
        yesterday = (datetime.date.fromisoformat(today) - datetime.timedelta(days=1)).isoformat()
        old = {k: v for k, v in db.items() if k.startswith("sk-")}
        for k, v in old.items():
            if k not in sk: db[k] = {"id": k, "first_seen": v["first_seen"], "active": False}  # 再掲載時に新着扱いしないための控え
        for k, v in sk.items():
            seen = old[k]["first_seen"] if k in old else min(v["_updated"] or yesterday, yesterday) if first else today
            db[k] = {**v, "first_seen": seen, "active": True}
    # 締切が過ぎたもの、jGrantsに同じ題名があるものは出さない
    norm = lambda t: re.sub(r"[\s　]", "", t or "")
    jg = {norm(s.get("title")) for k, s in db.items() if s.get("active") and not k.startswith("sk-")}
    for k, s in db.items():
        if k.startswith("sk-") and s.get("title"):
            end = s.get("acceptance_end_datetime") or ""
            s["active"] = (sk is None or k in sk) and not (end and end < today) and norm(s["title"]) not in jg
    (SITE / "license_cdla_permissive_2_0.txt").write_bytes((BASE / "license_cdla_permissive_2_0_20261227_Ver001.txt").read_bytes())
    db_path.write_text(json.dumps(db, ensure_ascii=False, indent=1), "utf-8")

    active = [s for s in db.values() if s.get("active")]
    new = [s for s in active if s["first_seen"] == today]
    build_site(active, today)
    build_rss(active)
    build_pref_pages(active, today)
    if not use_mock:
        if not current: WARN.append("jGrantsから1件も取得できません")
    write_status(active, new, today, len(current), len(sk or {}))
    print(f"受付中 {len(active)}件 / 本日の新着 {len(new)}件 → {SITE/'index.html'}")
    for w in WARN: print("警告:", w)

def write_status(active, new, today, n_jg, n_sk):
    """毎朝の実行結果。失敗通知とX投稿がこれを読む（公開しても困らない集計値だけ）。"""
    local = {}
    for s in new:
        a = areas(s)
        if len(a) < len(PREFS):
            for p in a: local[p] = local.get(p, 0) + 1
    st = {"date": today, "updated_at": datetime.datetime.now(JST).isoformat(timespec="seconds"),
          "active": len(active), "new": len(new),
          "new_jgrants": sum(1 for s in new if not s["id"].startswith("sk-")),
          "new_saita": sum(1 for s in new if s["id"].startswith("sk-")),
          "new_by_pref": dict(sorted(local.items(), key=lambda kv: (-kv[1], PREFS.index(kv[0])))),
          "fetched": {"jgrants": n_jg, "saita": n_sk}, "warnings": WARN}
    (SITE / "status.json").write_text(json.dumps(st, ensure_ascii=False, indent=1), "utf-8")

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
            f"<link>{SITE_URL}</link><description>受付中の補助金（出典：jGrants、サイタくん www.subsidy-support.tech）</description>{x}</channel></rss>", "utf-8")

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
    tpl = (BASE / "template_20261227_Ver005.html").read_text("utf-8")
    out = tpl.replace("/*DATA*/[]", json.dumps(rows, ensure_ascii=False)).replace("{{UPDATED}}", today).replace("{{SITE}}", SITE_URL)
    (SITE / "index.html").write_text(out, "utf-8")

SLUG = ["hokkaido","aomori","iwate","miyagi","akita","yamagata","fukushima","ibaraki","tochigi","gunma","saitama","chiba","tokyo","kanagawa",
 "niigata","toyama","ishikawa","fukui","yamanashi","nagano","gifu","shizuoka","aichi","mie","shiga","kyoto","osaka","hyogo","nara",
 "wakayama","tottori","shimane","okayama","hiroshima","yamaguchi","tokushima","kagawa","ehime","kochi","fukuoka","saga","nagasaki","kumamoto",
 "oita","miyazaki","kagoshima","okinawa"]
NATIONAL_MAX = 60  # 県ページに載せる全国対象の件数（残りは一覧ページへ誘導）

def item_html(s, today, local):
    e = jst_date(s.get("acceptance_end_datetime")); m = s.get("subsidy_max_limit") or 0
    b = ('<span class="badge b-new">新着</span>' if s["first_seen"] == today else "") + ('<span class="badge b-loc">地域限定</span>' if local else "")
    if e:
        dl = (datetime.date.fromisoformat(e) - datetime.date.fromisoformat(today)).days
        if 0 <= dl <= 14: b += f'<span class="badge b-due">締切まで{dl}日</span>'
    meta = [f"締切 {html.escape(e) if e else '要確認'}"] + ([f"上限 {int(m):,}円"] if m else []) + \
           ([html.escape(s["institution_name"])] if s.get("institution_name") else []) + \
           [f"掲載 {s['first_seen']}", "出典：" + ("サイタくん公開データ" if s.get("_src") == "saita" else "jGrants")]
    return (f'<li class="item">{b}<a href="{html.escape(link(s))}" target="_blank" rel="noopener">{html.escape(s.get("title",""))}</a>'
            f'<div class="meta">{"".join(f"<span>{x}</span>" for x in meta)}</div></li>')

def build_pref_pages(active, today):
    """都道府県ごとの静的ページ（中身をHTMLに直接書く＝検索エンジンが読める）＋ sitemap.xml / robots.txt"""
    tpl = (BASE / "template_pref_20261227_Ver005.html").read_text("utf-8")
    ym = f"{today[:4]}年{int(today[5:7])}月"
    order = lambda s: (s.get("first_seen", ""), )
    nav = "".join(f'<a href="../{g}/">{stem(q)}</a>' for q, g in zip(PREFS, SLUG))
    urls = [f"{SITE_URL}/"]
    counts = {}
    for p, slug in zip(PREFS, SLUG):
        loc = sorted([s for s in active if len(areas(s)) < 47 and p in areas(s)], key=order, reverse=True)
        nat = sorted([s for s in active if len(areas(s)) >= 47], key=order, reverse=True)
        new = sum(1 for s in loc + nat if s["first_seen"] == today)
        counts[p] = len(loc)
        soon = sorted([s for s in loc if jst_date(s.get("acceptance_end_datetime"))], key=lambda s: jst_date(s.get("acceptance_end_datetime")))[:3]
        desc_ = (f"{p}内の自治体・支援機関が募集中の補助金・助成金{len(loc)}件と、{p}の事業者も使える国の補助金を毎朝自動で更新。"
                 + (f"締切が近いもの：{'、'.join(s.get('title','')[:30] for s in soon)}。" if soon else ""))
        rep = {"{{PREF}}": p, "{{STEM}}": stem(p), "{{SLUG}}": slug, "{{YM}}": ym, "{{UPDATED}}": today, "{{SITE}}": SITE_URL,
               "{{NLOC}}": str(len(loc)), "{{NNAT}}": str(len(nat)), "{{NNEW}}": str(new), "{{DESC}}": html.escape(desc_[:160]),
               "{{PREF_Q}}": urllib.parse.quote(p), "{{NAV}}": nav,
               "{{LOCAL}}": "".join(item_html(s, today, True) for s in loc) or "<li>現在、受付中の地域限定の補助金は見つかっていません。</li>",
               "{{NATIONAL}}": "".join(item_html(s, today, False) for s in nat[:NATIONAL_MAX])}
        out = tpl
        for k, v in rep.items(): out = out.replace(k, v)
        d = SITE / slug; d.mkdir(parents=True, exist_ok=True); (d / "index.html").write_text(out, "utf-8")
        urls.append(f"{SITE_URL}/{slug}/")
    (SITE / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{u}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq></url>" for u in urls) + "</urlset>", "utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n", "utf-8")
    links = "".join(f'<a href="{g}/">{stem(q)}<small>{counts[q]}</small></a>' for q, g in zip(PREFS, SLUG))
    ip = SITE / "index.html"; ip.write_text(ip.read_text("utf-8").replace("<!--PREFLINKS-->", links), "utf-8")

if __name__ == "__main__":
    main()
