"""工程F：report_v0 で新しく使った数（筆頭サブクラスの群×期間・Fisher の p・電動の中身）を
results.tsv から出し直す。標準ライブラリだけ。_demo_SMC/ で `python3 -I data/f_extra_counts.py`。
出力：data/f_extra_counts.md（上書き）"""
import csv, collections, pathlib
from math import comb

HERE = pathlib.Path(__file__).resolve().parent
rows = list(csv.DictReader(open(HERE / "results.tsv", encoding="utf-8-sig"), delimiter="\t"))


def period(r):
    y = int(r["出願年"])
    return "A" if y <= 2020 else ("B" if y <= 2023 else "C")


def fisher(a, n1, b, n2):
    """両側の正確確率検定（Fisher）。a/n1 と b/n2 を比べる"""
    k, n = a + b, n1 + n2
    p = lambda x: comb(n1, x) * comb(n2, k - x) / comb(n, k)
    p0 = p(a)
    return sum(p(x) for x in range(max(0, k - n2), min(k, n1) + 1) if p(x) <= p0 * (1 + 1e-9))


tot = collections.Counter(period(r) for r in rows)
groups = [
    ("シリンダ・流体圧（筆頭 F15B）", lambda r: r["筆頭サブクラス"] == "F15B"),
    ("弁（筆頭 F16K。ゲートバルブ系を除く）", lambda r: r["筆頭サブクラス"] == "F16K" and r["ゲートバルブ系"] != "1"),
    ("ゲートバルブ系（半導体向けの印）", lambda r: r["ゲートバルブ系"] == "1"),
    ("グリッパ・吸着＝ロボット周辺（筆頭 B25J）", lambda r: r["筆頭サブクラス"] in ("B25J", "B70J")),
    ("測定・センサ（筆頭 G01）", lambda r: r["筆頭サブクラス"].startswith("G01")),
    ("通信（筆頭 H04）", lambda r: r["筆頭サブクラス"].startswith("H04")),
    ("電動（筆頭FIが電動の分類）", lambda r: r["筆頭_電動"] == "1"),
    ("温調（筆頭FIが温調の分類）", lambda r: r["筆頭_温調"] == "1"),
    ("電動 or 温調（全FI・狭い式）", lambda r: r["電動_狭"] == "1" or r["温調"] == "1"),
]
# 上の筆頭の群（電動 or 温調の行を除く8群）は1出願1群で重ならない。どれにも入らないものを「その他」に
_disjoint = groups[:8]
groups.append(("その他（上の8群のどれにも入らない筆頭。電磁石・フィルタ・継手ほか）",
               lambda r: not any(f(r) for _, f in _disjoint)))
out = ["# 工程F で足した数（results.tsv から再計算）", "",
       f"- 入力：data/results.tsv（{len(rows)}件）。再現：`python3 -I data/f_extra_counts.py`",
       f"- 期間：A＝2016〜2020年出願（{tot['A']}件）／B＝2021〜2023年出願（{tot['B']}件）／C＝2024〜2025年出願（{tot['C']}件・未公開分あり。比べない）",
       "- p＝A と B の割合の差の両側の正確確率検定（Fisher）。小さいほど偶然では説明しにくい", "",
       "## 1. 筆頭サブクラスの群×期間", "",
       "| 群 | 計 | A | B | C | A の割合 | B の割合 | p（A vs B） |", "|---|---|---|---|---|---|---|---|"]
for name, f in groups:
    c = collections.Counter(period(r) for r in rows if f(r))
    p = fisher(c["A"], tot["A"], c["B"], tot["B"])
    ps = "<0.001" if p < 0.001 else f"{p:.3f}"
    out.append(f"| {name} | {sum(c.values())} | {c['A']} | {c['B']} | {c['C']} | {c['A']/tot['A']*100:.1f}% | {c['B']/tot['B']*100:.1f}% | {ps} |")
out += ["", "- 筆頭サブクラスの上位3（F15B・F16K・B25J）の合計：" +
        str(sum(1 for r in rows if r["筆頭サブクラス"] in ("F15B", "F16K", "B25J"))) + f"／{len(rows)}件", ""]
out += ["## 2. 電動（全FI・狭い式）の中身", "", "| 出願年 | 筆頭FI |", "|---|---|"]
for r in sorted((r for r in rows if r["電動_狭"] == "1"), key=lambda r: r["出願年"]):
    out.append(f"| {r['出願年']} | {r['筆頭FI']} |")
out += ["", "## 3. 通信・流量制御の題名（製品の文献との突き合わせ）", ""]
h04 = [r for r in rows if r["筆頭サブクラス"].startswith("H04")]
wl = sum(1 for r in h04 if "無線" in r["発明の名称"])
io = sum(1 for r in rows if any(k in r["発明の名称"] for k in ("IO-Link", "ＩＯ－Ｌｉｎｋ", "IOリンク")))
fc = [r for r in rows if "流量コントローラ" in r["発明の名称"]]
den = [r for r in rows if "電動" in r["発明の名称"]]
den_in = sum(1 for r in den if r["電動_狭"] == "1")
out += [f"- 題名に「電動」を含む出願：{len(den)}件（出願年 {', '.join(sorted(r['出願年'] for r in den))}）。うち狭い式の電動6件に入るもの {den_in}件。狭い式のほうが題名検索より {sum(1 for r in rows if r['電動_狭'] == '1') - len(den)}件多い（題名が「回転ユニット」などで「電動」の語が無いもの）",
        f"- 通信（筆頭 H04）の出願の題名の「無線」の裏づけ：{wl}／{len(h04)}件。電動の最初の出願年：{min(r['出願年'] for r in rows if r['電動_狭'] == '1')}、2023年以降の電動の件数：{sum(1 for r in rows if r['電動_狭'] == '1' and int(r['出願年']) >= 2023)}（うち筆頭が H02P：{sum(1 for r in rows if r['電動_狭'] == '1' and int(r['出願年']) >= 2023 and r['筆頭FI'].startswith('H02P'))}）",
        f"- 筆頭 H04 の出願 {len(h04)}件のうち、題名に「無線」を含むもの {wl}件。初出 {min(r['出願年'] for r in h04)}年",
        f"- 題名に IO-Link を含む出願：{io}件",
        f"- H02K41（リニアモータ）を持つ出願：{sum(1 for r in rows if r['リニア_H02K41'] == '1')}件",
        f"- 題名に「流量コントローラ」を含む出願：{len(fc)}件（出願年 {', '.join(sorted(r['出願年'] for r in fc))}、筆頭 {', '.join(sorted(set(r['筆頭サブクラス'] for r in fc)))}）。請求項は読んでいない", ""]
(HERE / "f_extra_counts.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
