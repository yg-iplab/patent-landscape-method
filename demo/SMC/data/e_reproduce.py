#!/usr/bin/env python3 -I
"""工程E 集計・図：J-PlatPat の CSV から図までを1本で再現する（標準ライブラリだけ）。

使い方（demo/SMC/ で実行）：
    python3 -I data/e_reproduce.py

流れ
  1. data/c_build_results.py を回して data/results.tsv を作り直す（CSV が無いときは既存の results.tsv を使う）
  2. リポジトリの scripts/ipl_aggregate.py を2回回す
       charts/          筆頭FI（重複なし）の構成比・p.1用・出願年推移
       charts/all_fi/   全FI（付いているFIを全部数える）。B70J はここで見える
  3. 電動・温調・半導体向けの出願年別の図と表（筆頭FI／全FI）
  4. 共同出願人は「種類別」だけを図と表に出す（会社名はどこにも書かない）
  5. 工程Cの件数と突き合わせて data/e_reconcile.md に書く

CSV 本体（jplatpat/*.csv）は git に入らない。置き場所は jplatpat/smc_20160101-20261210_国内文献.csv。
"""
import csv, os, re, subprocess, sys, json, math, importlib.util, collections

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                                   # demo/SMC
AGG = os.path.abspath(os.path.join(ROOT, '..', '..', 'scripts', 'ipl_aggregate.py'))
SRC = os.path.join(ROOT, 'jplatpat', 'smc_20160101-20261210_国内文献.csv')
RES = os.path.join(HERE, 'results.tsv')
CH = os.path.join(ROOT, 'charts')
AS_OF = '2026-12-10'
PARTIAL_FROM = 2024          # 取得日の2年前の年から「未公開分あり」（--partial-years 2）

NOTES = [
    '母集団：J-PlatPat CSV（2026-12-10）416行→特許320件（出願番号1件＝1件）',
    '筆頭FI＝CSVのFI欄の並びの先頭と読んだ（CSVに筆頭の印は無い）',
    '2024〜2025年は未公開の出願が残る。比べるのは2023年出願まで',
    '件数が少なく、差は偶然の幅（電動or温調 3.3%→7.5%、p≈0.14）',
]
INK, MUTED = '#1f2937', '#6b7280'
FONT = "Hiragino Sans, 'Hiragino Kaku Gothic ProN', 'Noto Sans JP', sans-serif"
COL = {'電動': '#2563eb', '温調': '#f59e0b', '半導体向け': '#059669'}


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


# ---------------------------------------------------------------- 1. results.tsv
if os.path.exists(SRC):
    subprocess.run([sys.executable, '-I', os.path.join(HERE, 'c_build_results.py')], check=True, stdout=subprocess.DEVNULL)
else:
    print('⚠ CSV が見つからないので、既存の data/results.tsv を使う：', SRC)
rows = list(csv.DictReader(open(RES, encoding='utf-8'), delimiter='\t'))
N = len(rows)

# ---------------------------------------------------------------- 2. ipl_aggregate.py
def run_agg(out, fi_mode, extra_notes=()):
    cmd = [sys.executable, '-I', AGG, '--input', RES, '--name-map', os.path.join(ROOT, 'name_map.csv'),
           '--out', out, '--company', 'SMC', '--as-of', AS_OF, '--col', 'FI=' + ('筆頭FI' if fi_mode == 'first' else '全FI'),
           '--fi-mode', fi_mode, '--split-year', '2021', '--p1-top', '5', '--chart-top', '10',
           '--partial-years', '2', '--top', '12']
    for n in list(NOTES) + list(extra_notes):
        cmd += ['--note', n]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

run_agg(CH, 'first')
run_agg(os.path.join(CH, 'all_fi'), 'all', ['B70J＝IPC 2027.01 で新設のサブクラス（マニピュレータ・産業用ロボット等。B25J から移る）'])

# B70J のラベルに「2027新設」を足す（左の余白を広げる）
for d in (CH, os.path.join(CH, 'all_fi')):
    for fn in ('fi_share.svg', 'fi_share_p1.svg'):
        p = os.path.join(d, fn)
        if not os.path.exists(p):
            continue
        s = open(p, encoding='utf-8').read()
        if re.search(r'>B70J\d+<', s):
            s = re.sub(r'>(B70J\d+)<', r'>\1（2027新設）<', s)
            m = re.search(r'viewBox="0 0 (\d+) (\d+)" width="(\d+)"', s)
            w, h = int(m.group(1)), int(m.group(2))
            s = s.replace(m.group(0), f'viewBox="-100 0 {w + 100} {h}" width="{w + 100}"', 1)
            open(p, 'w', encoding='utf-8').write(s)

# ---------------------------------------------------------------- 3. 電動・温調・半導体向けの出願年別
years = list(range(2016, 2026))
def cnt(flag, y=None, fn=None):
    return sum(1 for r in rows if (y is None or int(r['出願年']) == y) and (fn(r) if fn else r[flag] == '1'))

series_first = {'電動': '筆頭_電動', '温調': '筆頭_温調', '半導体向け': '筆頭_半導体'}
series_all = {'電動': '電動_狭', '温調': '温調', '半導体向け': '半導体向け'}
by_year = {'筆頭FI': {k: [cnt(v, y) for y in years] for k, v in series_first.items()},
           '全FI': {k: [cnt(v, y) for y in years] for k, v in series_all.items()}}
n_year = [cnt(None, y, lambda r: True) for y in years]
or_year = [cnt(None, y, lambda r: r['電動_狭'] == '1' or r['温調'] == '1') for y in years]

with open(os.path.join(CH, 'field_by_year.csv'), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['出願年', '出願数', '未公開分あり', '電動(筆頭FI)', '温調(筆頭FI)', '半導体向け(筆頭FI)',
                '電動(全FI)', '温調(全FI)', '電動or温調(全FI)', '半導体向け(全FI)'])
    for i, y in enumerate(years):
        w.writerow([y, n_year[i], '1' if y >= PARTIAL_FROM else '',
                    by_year['筆頭FI']['電動'][i], by_year['筆頭FI']['温調'][i], by_year['筆頭FI']['半導体向け'][i],
                    by_year['全FI']['電動'][i], by_year['全FI']['温調'][i], or_year[i], by_year['全FI']['半導体向け'][i]])


def svg_field(by_year, years, notes):
    w = 760
    left, right = 150, 16
    ph, gap = 120, 56
    top0 = 74
    h = top0 + 2 * ph + gap + 64 + 16 * len(notes)
    step = (w - left - right) / len(years)
    bw = step * 0.26
    vmax = max(max(v) for p in by_year.values() for v in p.values()) or 1
    vmax = max(vmax, 2)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="{FONT}">',
           f'<text x="16" y="24" font-size="15" font-weight="bold" fill="{INK}">SMC：電動・温調・半導体向けの分類を持つ出願（出願年別・件数）</text>']
    lx = 16
    for k, c in COL.items():
        out.append(f'<rect x="{lx}" y="36" width="10" height="10" fill="{c}"/><text x="{lx + 14}" y="45" font-size="11" fill="{MUTED}">{k}</text>')
        lx += 14 + 12 * len(k) + 18
    out.append(f'<rect x="{lx}" y="36" width="10" height="10" fill="#9ca3af" fill-opacity="0.45" stroke="#6b7280" stroke-dasharray="2 2"/>'
               f'<text x="{lx + 14}" y="45" font-size="11" fill="{MUTED}">薄い色＝未公開分あり（参考値）</text>')
    for pi, (pname, label) in enumerate([('筆頭FI', '筆頭FIで数える（重複なし）'), ('全FI', '全FIで数える（どこかに持てば1件）')]):
        top = top0 + pi * (ph + gap)
        out.append(f'<text x="16" y="{top - 8}" font-size="12" font-weight="bold" fill="{INK}">{esc(label)}</text>')
        for t in range(vmax + 1):
            y = top + ph - ph * t / vmax
            out.append(f'<line x1="{left}" y1="{y:.1f}" x2="{w - right}" y2="{y:.1f}" stroke="#e5e7eb"/>'
                       f'<text x="{left - 6}" y="{y + 4:.1f}" font-size="11" text-anchor="end" fill="{MUTED}">{t}</text>')
        for yi, yv in enumerate(years):
            gx = left + step * yi + (step - bw * 3) / 2
            partial = yv >= PARTIAL_FROM
            for si, (k, c) in enumerate(COL.items()):
                v = by_year[pname][k][yi]
                bh = ph * v / vmax
                x = gx + bw * si
                y = top + ph - bh
                if v:
                    attrs = f'fill="{c}" fill-opacity="0.45" stroke="{c}" stroke-dasharray="2 2"' if partial else f'fill="{c}"'
                    out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" {attrs}/>')
                    out.append(f'<text x="{x + bw / 2:.1f}" y="{y - 3:.1f}" font-size="10" text-anchor="middle" fill="{INK}">{v}</text>')
            out.append(f'<text x="{left + step * yi + step / 2:.1f}" y="{top + ph + 15}" font-size="11" text-anchor="middle" fill="{MUTED}">{yv}</text>')
            if partial:
                out.append(f'<text x="{left + step * yi + step / 2:.1f}" y="{top + ph + 28}" font-size="9" text-anchor="middle" fill="{MUTED}">未公開あり</text>')
    y = top0 + 2 * ph + gap + 36
    for n in notes:
        out.append(f'<text x="16" y="{y}" font-size="11" fill="{MUTED}">{esc(n)}</text>')
        y += 16
    out.append('</svg>')
    return '\n'.join(out)

field_notes = NOTES + ['数え方：電動＝H02K41・H02K7/06・F16H25/20〜24・H02P／温調＝F25B・F25D・F28D・F28F・G05D23',
                       '半導体向け＝H01L21/67・68・H10P・F16K51/02、ゲートバルブ系（F16K3＋題名）。分類と題名からの読み']
open(os.path.join(CH, 'field_by_year.svg'), 'w', encoding='utf-8').write(svg_field(by_year, years, field_notes))

# ---------------------------------------------------------------- 4. 共同出願人（種類別だけ）
spec = importlib.util.spec_from_file_location('ipl_aggregate', AGG)
agg = importlib.util.module_from_spec(spec); spec.loader.exec_module(agg)
names = agg.NameMap(__import__('pathlib').Path(os.path.join(ROOT, 'name_map.csv')))
PERIODS = [('2016〜2020年出願', 2016, 2020), ('2021〜2023年出願', 2021, 2023), ('2024〜2025年出願', 2024, 2025)]
kind_count = collections.Counter({'企業': 0, '大学・研究機関': 0, '個人': 0})
kind_period = {k: collections.Counter() for k in kind_count}
memo = collections.Counter()
joint_n = 0
for r in rows:
    if not r['共同出願人']:
        continue
    joint_n += 1
    for nm in r['共同出願人'].split(';'):
        nm = agg.norm_text(nm)
        target, kind, hit = names.resolve(nm)
        if agg.is_person(nm):
            k = '個人'
        elif agg.ACADEMIC_WORDS.search(nm):
            k = '大学・研究機関'
        else:
            k = '企業'
        kind_count[k] += 1
        for pn, a, b in PERIODS:
            if a <= int(r['出願年']) <= b:
                kind_period[k][pn] += 1
        memo[(nm, k)] += 1

with open(os.path.join(CH, 'coapplicants_by_type.csv'), 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['種類', '件数'] + [p[0] for p in PERIODS])
    for k in kind_count:
        w.writerow([k, kind_count[k]] + [kind_period[k][p[0]] for p in PERIODS])

def svg_coapp():
    w, h = 640, 190 + 16 * 2
    left = 130
    vmax = max(max(kind_count.values()), 1)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="{FONT}">',
           f'<text x="16" y="24" font-size="15" font-weight="bold" fill="{INK}">SMC：共同出願人の種類（出願件数）</text>',
           f'<text x="16" y="44" font-size="11" fill="{MUTED}">共同出願 {joint_n}件／{N}件（{100 * joint_n / N:.1f}%）。会社名は図に出さない</text>']
    for i, (k, v) in enumerate(kind_count.items()):
        y = 64 + i * 32
        bw = (w - left - 60) * v / vmax
        out.append(f'<text x="{left - 8}" y="{y + 15}" font-size="12" text-anchor="end" fill="{INK}">{k}</text>')
        out.append(f'<rect x="{left}" y="{y}" width="{max(bw, 0):.1f}" height="20" fill="#2563eb"/>')
        out.append(f'<text x="{left + bw + 6:.1f}" y="{y + 15}" font-size="12" fill="{INK}">{v}</text>')
    y = 64 + 3 * 32 + 14
    for n in ['出願単位・出願日。J-PlatPat CSV（2026-12-10）の出願人欄から。自社（SMC）以外を数えた',
              '大学・個人は0件。1件に複数の相手がいる場合は相手ごとに数える（今回は1件1社）']:
        out.append(f'<text x="16" y="{y}" font-size="11" fill="{MUTED}">{esc(n)}</text>')
        y += 16
    out.append('</svg>')
    return '\n'.join(out)
open(os.path.join(CH, 'coapplicants_by_type.svg'), 'w', encoding='utf-8').write(svg_coapp())

# 公開版：共同出願人の会社名の一覧は書き出さない（種類別の図と表だけ）

# ---------------------------------------------------------------- p値（両側の正確確率）
def fisher_two_sided(a, n1, c, n2):
    k = a + c; tot = n1 + n2
    def pr(x):
        return math.comb(n1, x) * math.comb(n2, k - x) / math.comb(tot, k)
    p0 = pr(a)
    return sum(pr(x) for x in range(max(0, k - n2), min(n1, k) + 1) if pr(x) <= p0 * (1 + 1e-9))

def period_n(a, b, fn=None):
    return sum(1 for r in rows if a <= int(r['出願年']) <= b and (fn is None or fn(r)))
orf = lambda r: r['電動_狭'] == '1' or r['温調'] == '1'
n_a, k_a = period_n(2016, 2020), period_n(2016, 2020, orf)
n_b, k_b = period_n(2021, 2023), period_n(2021, 2023, orf)
p_val = fisher_two_sided(k_a, n_a, k_b, n_b)

# ---------------------------------------------------------------- 5. 突き合わせ
EXPECT_YEAR = {  # c_notes.md §4：出願年, 出願数, 電動(狭), 温調, 電動or温調, 半導体向け, 半導体厳, B70J
    2016: (37, 0, 0, 0, 0, 0, 1), 2017: (41, 1, 1, 2, 0, 0, 6), 2018: (36, 0, 0, 0, 3, 1, 7),
    2019: (42, 0, 2, 2, 2, 1, 4), 2020: (25, 0, 2, 2, 4, 4, 4), 2021: (38, 0, 2, 2, 4, 1, 9),
    2022: (26, 0, 1, 1, 1, 1, 9), 2023: (29, 2, 2, 4, 2, 1, 6), 2024: (26, 1, 0, 1, 1, 0, 7), 2025: (20, 2, 0, 2, 1, 1, 4)}
EXPECT_TOTAL = {'件数': 320, '電動(狭・全FI)': 6, '温調(全FI)': 10, '電動or温調': 16, '半導体向け(採用)': 18, '半導体向け(厳)': 10,
                '筆頭FI 電動': 6, '筆頭FI 温調': 7, '筆頭FI 半導体向け': 14, '半導体向け×温調': 1, '半導体向け×電動': 0,
                'B70J を持つ': 57, '電動かつ温調': 0, '共同出願': 11}
ACT_TOTAL = {'件数': N, '電動(狭・全FI)': cnt('電動_狭'), '温調(全FI)': cnt('温調'), '電動or温調': sum(or_year),
             '半導体向け(採用)': cnt('半導体向け'), '半導体向け(厳)': cnt('半導体_厳'),
             '筆頭FI 電動': cnt('筆頭_電動'), '筆頭FI 温調': cnt('筆頭_温調'), '筆頭FI 半導体向け': cnt('筆頭_半導体'),
             '半導体向け×温調': cnt(None, None, lambda r: r['半導体向け'] == '1' and r['温調'] == '1'),
             '半導体向け×電動': cnt(None, None, lambda r: r['半導体向け'] == '1' and r['電動_狭'] == '1'),
             'B70J を持つ': cnt('B70J'), '電動かつ温調': cnt(None, None, lambda r: r['電動_狭'] == '1' and r['温調'] == '1'),
             '共同出願': joint_n}
sub_first = collections.Counter(r['筆頭サブクラス'] for r in rows)
ACT_TOTAL['筆頭サブクラス F15B'] = sub_first['F15B']; EXPECT_TOTAL['筆頭サブクラス F15B'] = 76
ACT_TOTAL['筆頭サブクラス F16K'] = sub_first['F16K']; EXPECT_TOTAL['筆頭サブクラス F16K'] = 70
ACT_TOTAL['筆頭サブクラス B25J'] = sub_first['B25J']; EXPECT_TOTAL['筆頭サブクラス B25J'] = 42
agg_year = {int(r['年']): int(r['件数']) for r in csv.DictReader(open(os.path.join(CH, 'yearly.csv'), encoding='utf-8-sig'))}
c_counts = json.load(open(os.path.join(HERE, 'c_counts.json'), encoding='utf-8'))

ng = 0
n_explained = 0
EXPLAINED = {'筆頭FI 温調': 'c_notes.md §3・§4 の「7」「合わせて13件」は数え違い。温調10件はすべて筆頭FIが温調の分類（F25B 7・F25D 2・F28D 1）なので、筆頭も10件・電動と合わせて16件（5.0%）。results.tsv の列と目視で確認済み。c_notes の訂正は工程Fで反映'}
lines = ['# 工程E 突き合わせ（工程Cの件数 vs 今回のスクリプトの数字）', '',
         '再現：`python3 -I data/e_reproduce.py`（このファイルも作り直される）', '',
         f'- 工程C：data/c_counts.json の kept＝{c_counts["kept"]}／今回の results.tsv の行数＝{N}／ipl_aggregate の件数（yearly.csv 合計）＝{sum(agg_year.values())}',
         '', '## 合計', '', '| 項目 | 工程C（c_notes.md） | 今回 | 判定 |', '|---|---|---|---|']
for k, e in EXPECT_TOTAL.items():
    a = ACT_TOTAL[k]; ok = (a == e)
    if not ok and k in EXPLAINED:
        n_explained += 1
        lines.append(f'| {k} | {e} | {a} | **ずれ（理由あり・下記）** |')
        continue
    ng += (not ok)
    lines.append(f'| {k} | {e} | {a} | {"一致" if ok else "**ずれ**"} |')
for k, why in EXPLAINED.items():
    lines += ['', f'- ずれの理由（{k}）：{why}']
lines += ['', '## 出願年別', '', '| 出願年 | 項目 | 工程C | 今回 | 判定 |', '|---|---|---|---|---|']
labels = ['出願数', '電動(狭)', '温調', '電動or温調', '半導体向け(採用)', '半導体向け(厳)', 'B70J']
for i, y in enumerate(years):
    act = (n_year[i], by_year['全FI']['電動'][i], by_year['全FI']['温調'][i], or_year[i], by_year['全FI']['半導体向け'][i],
           cnt('半導体_厳', y), cnt('B70J', y))
    exp = EXPECT_YEAR[y]
    for lb, e, a in zip(labels, exp, act):
        if e != a:
            ng += 1
            lines.append(f'| {y} | {lb} | {e} | {a} | **ずれ** |')
    if agg_year.get(y) != n_year[i]:
        ng += 1
        lines.append(f'| {y} | ipl_aggregate の年別件数 | {n_year[i]} | {agg_year.get(y)} | **ずれ** |')
lines.append(f'| （全{len(years)}年×{len(labels)}項目） | | | | {"すべて一致" if ng == 0 else "上の行がずれ"} |')
lines += ['', '## 期間でまとめた差の検定（p値）', '',
          f'- 電動or温調：2016〜2020年出願 {k_a}/{n_a}（{100 * k_a / n_a:.1f}%）、2021〜2023年出願 {k_b}/{n_b}（{100 * k_b / n_b:.1f}%）',
          f'- 両側の正確確率検定（Fisher）：p＝{p_val:.3f}（工程Cの p≈0.14 と{"一致" if abs(p_val - 0.14) < 0.005 else "ずれ"}）',
          '- 2024〜2025年は未公開分があるので検定に入れない', '',
          f'## 判定：{("原因不明のずれ0・理由つきのずれ %d 件（筆頭FI 温調 7→10）" % n_explained) if ng == 0 else f"原因不明のずれ {ng} 件（上の表）"}']
open(os.path.join(HERE, 'e_reconcile.md'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')

# ---------------------------------------------------------------- aggregate.md に節を足す
ext = ['', '## 5. 電動・温調・半導体向けの出願年別（工程Cの列から。図：field_by_year.svg）', '',
       '| 出願年 | 出願数 | 電動 筆頭 | 電動 全FI | 温調 筆頭 | 温調 全FI | 電動or温調 全FI | 半導体向け 筆頭 | 半導体向け 全FI | 印 |', '|---|---|---|---|---|---|---|---|---|---|']
for i, y in enumerate(years):
    ext.append(f'| {y} | {n_year[i]} | {by_year["筆頭FI"]["電動"][i]} | {by_year["全FI"]["電動"][i]} | {by_year["筆頭FI"]["温調"][i]} | '
               f'{by_year["全FI"]["温調"][i]} | {or_year[i]} | {by_year["筆頭FI"]["半導体向け"][i]} | {by_year["全FI"]["半導体向け"][i]} | '
               f'{"未公開分あり" if y >= PARTIAL_FROM else ""} |')
ext += ['', '| 合計 | ' + ' | '.join(str(x) for x in [N, sum(by_year['筆頭FI']['電動']), sum(by_year['全FI']['電動']), sum(by_year['筆頭FI']['温調']),
        sum(by_year['全FI']['温調']), sum(or_year), sum(by_year['筆頭FI']['半導体向け']), sum(by_year['全FI']['半導体向け'])]) + ' | |',
        '', f'- 期間：2016〜2020年出願 {k_a}/{n_a}（{100 * k_a / n_a:.1f}%）→ 2021〜2023年出願 {k_b}/{n_b}（{100 * k_b / n_b:.1f}%）。差は偶然の幅（両側の正確確率 p≈{p_val:.2f}）',
        '- 筆頭FI＝CSV のFI欄の並びの先頭と読んだもの（CSV に筆頭の印は無い）。全FI＝どこかに持てば数える',
        '- 2024〜2025年は未公開の出願が残る。割合の比べには使わない',
        '- 半導体向けは分類と題名からの読み（用途の確認ではない）。B70J（57件・17.8%）は IPC 2027.01 で新設のサブクラス（全FI版 all_fi/ で見える）',
        '', '## 6. 共同出願人（種類別。会社名は出さない）', '',
        f'- 共同出願 {joint_n}件／{N}件（{100 * joint_n / N:.1f}%）。相手の種類：企業 {kind_count["企業"]}・大学・研究機関 {kind_count["大学・研究機関"]}・個人 {kind_count["個人"]}',
        '', '| 種類 | 件数 | ' + ' | '.join(p[0] for p in PERIODS) + ' |', '|---|---|---|---|---|']
for k in kind_count:
    ext.append(f'| {k} | {kind_count[k]} | ' + ' | '.join(str(kind_period[k][p[0]]) for p in PERIODS) + ' |')
ext += ['', '- 相手の会社名は出さない（公開版）',
        '', '## 7. 工程Cとの突き合わせ', '',
        f'- {("原因不明のずれ0。理由つきのずれ %d 件：筆頭FIの温調は工程Cの記載7件に対し10件（c_notes の数え違い。温調10件はすべて筆頭FIが温調）" % n_explained) if ng == 0 else f"原因不明のずれ {ng} 件"}。表は data/e_reconcile.md', '']
with open(os.path.join(CH, 'aggregate.md'), 'a', encoding='utf-8') as f:
    f.write('\n'.join(ext))

print('件数', N, '／ずれ', ng, '／p値', round(p_val, 3))
print('出力：', CH)
