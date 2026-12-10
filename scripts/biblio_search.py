# -*- coding: utf-8 -*-
"""
書籍・雑誌・論文の候補リストを作る（method/04_非特許情報.md）。

  - 国立国会図書館サーチ（NDLサーチ）OpenSearch API：書籍・雑誌（号）
  - J-STAGE WebAPI（記事検索 service=3）：論文・学会発表。所属（affil）で会社に絞れる
  （CiNii Research は別途、画面か API で検索する）

使い方（例）：
  python3 biblio_search.py --company "{会社名}" --alias "{略称}" \
      --out ./work/{会社名}/reading/candidates.md

決まり（2026-10-09 確認）：
  - NDLサーチ：個人・非営利で収益を得ない利用は申請不要。APIを使っていることを明記する（出力の先頭に書く）。
    同時に何本も投げない。1回ごとに --wait 秒空ける。429・503・タイムアウトは待ち時間を伸ばして最大3回まで再試行
  - 著者名（個人）は出さない。NDL は「個人N名」、J-STAGE は「N名」に置き換える
  - J-STAGE WebAPI：キー不要。1回の取得は最大1,000件だが、ここでは --max 件まで
  - 結果は「候補」。読む価値（A/B/C）は人またはAIが本文を見てつける
"""

import argparse
import datetime as dt
import html
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

NDL_URL = "https://ndlsearch.ndl.go.jp/api/opensearch"
JSTAGE_URL = "https://api.jstage.jst.go.jp/searchapi/do"
UA = "ipl-method/0.1 (personal non-commercial research)"

NS = {
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "dcndl": "http://ndl.go.jp/dcndl/terms/",
    "atom": "http://www.w3.org/2005/Atom",
    "prism": "http://prismstandard.org/namespaces/basic/2.0/",
}

# NDLサーチで会社名と組み合わせる語
# 知財部の寄稿が無い会社もふつうにある（1本目のデモ）ので、連携・提携の語も入れる
NDL_TOPICS = ["知的財産", "特許", "技術戦略", "研究開発", "IPランドスケープ", "オープンイノベーション", "提携", "共同研究"]
# J-STAGE（所属＝会社）で組み合わせる語。空文字＝所属だけ
JSTAGE_KEYWORDS = ["特許", "知的財産", "知財", ""]


RETRY_STATUS = {429, 500, 502, 503, 504}
RETRIES = 3
RETRY_BASE_WAIT = 5.0  # 秒。再試行ごとに 5 → 10 → 20 秒と伸ばす


def fetch(url: str, timeout: int = 30) -> bytes:
    """取得する。429・5xx・タイムアウトは待ち時間を伸ばして最大3回まで再試行する（NDL は混むと 429 を返す）"""
    last: Optional[Exception] = None
    for attempt in range(RETRIES + 1):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return res.read()
        except urllib.error.HTTPError as ex:
            if ex.code not in RETRY_STATUS:
                raise
            last = ex
        except (urllib.error.URLError, TimeoutError) as ex:
            last = ex
        if attempt < RETRIES:
            wait = RETRY_BASE_WAIT * (2 ** attempt)
            print(f"… 再試行 {attempt + 1}/{RETRIES}（{wait:.0f}秒待つ）：{last}", file=sys.stderr)
            time.sleep(wait)
    raise last if last else RuntimeError("取得できませんでした")


def total_results(root: ET.Element) -> Optional[int]:
    """OpenSearch の totalResults（全体の件数）。上限で打ち切ったときの記録に使う"""
    for el in root.iter():
        if el.tag.endswith("totalResults") and (el.text or "").strip().isdigit():
            return int(el.text.strip())
    return None


ORG_HINT = re.compile(r"会社|協会|学会|研究所|研究会|大学|編集|法人|部|局|庁|省|センター|機構|委員会|財団|組合|"
                      r"Inc|Corp|Ltd|Co\.|Society|Association|University|Institute")


def mask_creators(creators: List[str]) -> str:
    """個人の著者名を出さない。団体名は残し、個人は「個人N名」にする"""
    orgs: List[str] = []
    persons = 0
    for c in creators:
        c = clean(c)
        if not c:
            continue
        if ORG_HINT.search(c):
            orgs.append(c)
        else:
            persons += 1
    parts = orgs[:2] + ([f"個人{persons}名"] if persons else [])
    return "・".join(parts)


def title_key(title: str, year: str) -> str:
    """NDL と J-STAGE の同じ題名を1行にまとめるための鍵（記号・空白・全角半角の違いを無視）"""
    t = unicodedata.normalize("NFKC", title or "").lower()
    t = re.sub(r"[（(][^）)]*[）)]$", "", t)  # 末尾の巻号「（12巻3号）」
    t = re.sub(r"[\s\W_]+", "", t)
    return f"{t}|{year}"


def clean(s: str) -> str:
    s = html.unescape(s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s.replace("|", "／")


def ndl_search(query: str, year_from: int, cnt: int) -> Tuple[List[Dict[str, str]], Optional[int]]:
    params = {"any": query, "cnt": str(cnt), "from": str(year_from)}
    url = NDL_URL + "?" + urllib.parse.urlencode(params)
    root = ET.fromstring(fetch(url))
    total = total_results(root)
    items = []
    for it in root.iter("item"):
        cats = [c.text or "" for c in it.findall("category")]
        kind = next((c for c in cats if c not in ("紙", "電子", "デジタル")), "")
        title = clean(it.findtext("dc:title", default="", namespaces=NS) or it.findtext("title", default=""))
        vol = clean(it.findtext("dcndl:volume", default="", namespaces=NS))
        issued = clean(it.findtext("dcterms:issued", default="", namespaces=NS))
        creator = mask_creators([c.text or "" for c in it.findall("dc:creator", NS)])
        publisher = clean(it.findtext("dc:publisher", default="", namespaces=NS))
        link = (it.findtext("link") or "").strip()
        items.append({
            "source": "NDL",
            "kind": kind or "不明",
            "title": title + (f"（{vol}）" if vol else ""),
            "where": publisher,
            "year": issued[:4],
            "author": creator,
            "link": link,
            "query": query,
        })
    return items, total


def jstage_search(affil: str, keyword: str, year_from: int, cnt: int) -> Tuple[List[Dict[str, str]], Optional[int]]:
    params = {"service": "3", "affil": affil, "pubyearfrom": str(year_from), "count": str(cnt)}
    if keyword:
        params["keyword"] = keyword
    url = JSTAGE_URL + "?" + urllib.parse.urlencode(params)
    root = ET.fromstring(fetch(url))
    total = total_results(root)
    status = root.findtext("atom:result/atom:status", default="", namespaces=NS) or root.findtext("result/status", default="")
    if status == "ERR_001":
        return [], 0  # 該当なし（J-STAGE は0件のとき ERR_001 を返す）
    if status and status != "0":
        print(f"⚠ J-STAGE status={status}（{affil} {keyword}）", file=sys.stderr)
        return [], None
    items = []
    for e in root.findall("atom:entry", NS):
        title = clean(e.findtext("atom:article_title/atom:ja", default="", namespaces=NS)) or \
            clean(e.findtext("atom:article_title/atom:en", default="", namespaces=NS))
        journal = clean(e.findtext("atom:material_title/atom:ja", default="", namespaces=NS)) or \
            clean(e.findtext("atom:material_title/atom:en", default="", namespaces=NS))
        year = clean(e.findtext("atom:pubyear", default="", namespaces=NS))
        names = [clean(n.text or "") for n in e.findall("atom:author/atom:ja/atom:name", NS)]
        link = clean(e.findtext("atom:article_link/atom:ja", default="", namespaces=NS)) or \
            clean(e.findtext("atom:article_link/atom:en", default="", namespaces=NS))
        items.append({
            "source": "J-STAGE",
            "kind": "論文・発表",
            "title": title,
            "where": journal,
            "year": year,
            "author": f"{len(names)}名" if names else "",
            "link": link,
            "query": f"所属={affil}" + (f"・{keyword}" if keyword else ""),
        })
    return [it for it in items if it["title"] or it["link"]], total


def main() -> int:
    ap = argparse.ArgumentParser(description="書籍・雑誌・論文の候補リスト（NDLサーチ・J-STAGE）")
    ap.add_argument("--company", required=True, help="会社名（正式名）")
    ap.add_argument("--alias", action="append", default=[], help="別表記（略称・旧社名など）。複数可")
    ap.add_argument("--years", type=int, default=10, help="何年前から（既定10年）")
    ap.add_argument("--max", type=int, default=20, help="1つの検索で取る件数の上限")
    ap.add_argument("--wait", type=float, default=3.0, help="検索の間隔（秒）。NDL が 429 を返すなら 10 以上に")
    ap.add_argument("--out", required=True, help="出力する Markdown のパス（例：./work/{会社名}/reading/candidates.md）")
    args = ap.parse_args()

    year_from = dt.date.today().year - args.years
    names = [args.company] + [a for a in args.alias if a and a != args.company]
    found: List[Dict[str, str]] = []
    log: List[str] = []

    def total_note(n: int, total: Optional[int]) -> str:
        if total is None:
            return f"{n}件"
        cut = "（上限で打ち切り）" if total > n else ""
        return f"{n}件／全{total}件{cut}"

    for name in names:
        for topic in NDL_TOPICS:
            q = f"{name} {topic}"
            try:
                items, total = ndl_search(q, year_from, args.max)
                found += items
                log.append(f"NDL any=「{q}」 from={year_from} → {total_note(len(items), total)}")
            except Exception as ex:  # 通信エラーは記録して続ける
                log.append(f"NDL any=「{q}」 → エラー {ex}")
            time.sleep(args.wait)
        for kw in JSTAGE_KEYWORDS:
            try:
                items, total = jstage_search(name, kw, year_from, args.max)
                found += items
                log.append(f"J-STAGE affil=「{name}」 keyword=「{kw}」 from={year_from} → {total_note(len(items), total)}")
            except Exception as ex:
                log.append(f"J-STAGE affil=「{name}」 keyword=「{kw}」 → エラー {ex}")
            time.sleep(args.wait)

    # 同じ資料を1行にまとめる（リンク、または題名＋年で判定。NDL と J-STAGE の同じ記事も1行に）。どの検索で出たかは残す
    merged: Dict[str, Dict[str, str]] = {}
    alias_of: Dict[str, str] = {}
    for it in found:
        keys = [k for k in (it["link"], title_key(it["title"], it["year"]) if it["title"] else "") if k]
        key = next((alias_of[k] for k in keys if k in alias_of), None)
        if key is None:
            key = keys[0] if keys else str(len(merged))
            merged[key] = dict(it)
        else:
            m = merged[key]
            if it["query"] not in m["query"]:
                m["query"] += "／" + it["query"]
            if it["source"] not in m["source"]:
                m["source"] += "＋" + it["source"]
                if it["source"] == "J-STAGE":
                    m["link"] = it["link"] or m["link"]  # 本文に近い J-STAGE のリンクを優先
        for k in keys:
            alias_of.setdefault(k, key)
    # J-STAGE（会社の人が書いたもの）を先に、それぞれ新しい順
    rows = list(merged.values())
    rows = sorted([r for r in rows if "J-STAGE" in r["source"]], key=lambda r: r["year"], reverse=True) + \
        sorted([r for r in rows if "J-STAGE" not in r["source"]], key=lambda r: r["year"], reverse=True)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# 文献の候補：{args.company}",
        "",
        f"- 作成：{dt.date.today().isoformat()}（`biblio_search.py`）。対象：{year_from}年以降",
        "- 出典：国立国会図書館サーチのAPIを利用（https://ndlsearch.ndl.go.jp/help/api）／J-STAGE WebAPI",
        "- **これは候補。** 優先度（A＝その会社の知財・研究の人が書いたもの、経営者インタビュー／B＝業界誌・技報・特集／C＝古い・関係が薄い）は本文を見てつける",
        "- NDLの雑誌は「号」単位で出る（目次に語が含まれる号）。記事名は号の目次で確かめる",
        "- J-STAGE は所属で絞った結果。所属欄が空の記事は拾えない（NDL の連携・提携の語で補う）",
        "- 著者は個人名を出さず人数だけ（NDL は「個人N名」、J-STAGE は「N名」）。団体名は残す",
        "- 検索ログの「全N件」は検索全体の件数。上限で打ち切った検索は「（上限で打ち切り）」と書いた",
        "",
        "| 優先 | 出どころ | 種類 | タイトル | 誌名・出版者 | 年 | 著者 | どの検索で | リンク |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"|  | {r['source']} | {r['kind']} | {r['title'][:80]} | {r['where'][:40]} | {r['year']} | {r['author'][:30]} | {r['query']} | {r['link']} |")
    lines += ["", "## 検索ログ", ""] + [f"- {l}" for l in log]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"書き出し：{out}（{len(rows)}件）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
