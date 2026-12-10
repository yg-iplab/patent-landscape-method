#!/usr/bin/env python3 -I
"""工程C：国内文献CSV → data/results.tsv（出願番号1件＝1行）と集計 data/c_counts.json。
使い方：python3 -I data/c_build_results.py   （_demo_SMC/ で実行）
CSV 本文（要約）は results.tsv に写さない。要約はキーワード判定にだけ使う。"""
import csv, re, json, collections, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, 'jplatpat', 'smc_20160101-20261210_国内文献.csv')
rows = list(csv.DictReader(open(SRC, encoding='utf-8-sig')))
FI_RE = re.compile(r'^([A-HY]\d{2}[A-Z])(\d+)([/:])(\d+)')

def parse_fi(s):
    out = []
    for t in s.split(','):
        t = t.strip()
        m = FI_RE.match(t)
        if m:
            out.append((m.group(1), int(m.group(2)), m.group(3), m.group(4), t.split('@')[0]))
    return out

def sub_between(sub, lo, hi):  # 小数として比較（'2'=0.2, '20'=0.20, '24'=0.24）
    v = float('0.' + sub)
    return lo <= v < hi

def is_narrow_elec(f):
    sc, g, sep, sub, _ = f
    if sep != '/': return False
    return (sc == 'H02K' and g == 41) or (sc == 'H02K' and g == 7 and sub.startswith('06')) \
        or (sc == 'F16H' and g == 25 and sub_between(sub, 0.20, 0.25)) or sc == 'H02P'
def is_wide_elec(f):
    return f[0] in ('H02K', 'H02P', 'F16H')   # 検索 S5 の式
def is_temp(f):
    sc, g, sep, sub, _ = f
    return sc in ('F25B', 'F25D', 'F28D', 'F28F') or (sc == 'G05D' and g == 23)   # F25D は工程Cで追加（チラー・温調装置が F25D17/02 で出る）
def is_temp_design(f):  # design.md §5-2 の案どおり（F25D なし）
    sc, g, sep, sub, _ = f
    return sc in ('F25B', 'F28D', 'F28F') or (sc == 'G05D' and g == 23)
def is_temp_wide(f):  # S6 の式
    return f[0] in ('F25B', 'G05D', 'F28D', 'F28F')
def is_semi_strict(f):  # 半導体装置・ウエハ処理の分類（H01L21/67・68 と、その後継の H10P）＋高真空弁 F16K51/02
    sc, g, sep, sub, _ = f
    if sc == 'H01L' and g == 21 and sub.startswith(('67', '68')): return True
    if sc == 'H10P': return True
    if sc == 'F16K' and g == 51 and sub.startswith('02'): return True
    return False
def is_f16k3(f):  # ゲート弁・すべり弁（半導体専用ではない）
    return f[0] == 'F16K' and f[1] == 3
GATE_TITLE = re.compile(r'ゲート|スリット|弁板')
def is_semi(f):  # 互換用（使わない）
    return is_semi_strict(f)
def is_semi_s7(f):  # S7 の式（H10 全体＋H01L21/67＋F16K51/02）
    sc, g, sep, sub, _ = f
    return sc.startswith('H10') or (sc == 'H01L' and g == 21 and sub.startswith('67')) or (sc == 'F16K' and g == 51 and sub.startswith('02'))
def is_pneu(f):
    sc, g, sep, sub, _ = f
    return sc == 'F15B' or (sc == 'F16K' and g in (11, 27)) or (sc == 'F16K' and g == 31) or sc in ('F16L', 'B01D', 'F04F')
KW_ELEC = re.compile(r'電動|モータ|モーター|ボールねじ|ボールネジ|ステッピング')  # サーボは空圧サーボ弁もあるので入れない

recs = []
excl = collections.Counter()
for x in rows:
    doc = x['文献番号']
    kind = re.match(r'^(特開|再表|特表|特許|実登)', doc).group(1)
    ad = x['出願日'].replace('/', '-')
    if kind == '実登':
        excl['実用新案（外す）'] += 1; continue
    if not ('2016-01-01' <= ad <= '2025-12-31'):
        excl['出願日が期間外（' + ('2015年以前' if ad < '2016' else '2026年') + '）'] += 1
        excl['  うち文献種：' + kind + '（' + ('2015年以前' if ad < '2016' else '2026年') + '）'] += 1
        continue
    fis = parse_fi(x['FI'])
    subs = []
    for f in fis:
        if f[0] not in subs: subs.append(f[0])
    head = fis[0] if fis else None
    apps = [a.strip() for a in x['出願人/権利者'].split(',') if a.strip()]
    co = [a for a in apps if a != 'ＳＭＣ株式会社']
    text = x['発明の名称'] + x['要約']
    rec = dict(
        出願番号=x['出願番号'], 文献番号=doc, 文献種=kind, 出願日=ad, 出願年=ad[:4], 公知日=x['公知日'].replace('/', '-'),
        発明の名称=x['発明の名称'], 共同出願人=';'.join(co) if co else '', 共同数=len(co),
        筆頭FI=head[4] if head else '', 筆頭サブクラス=head[0] if head else '',
        全FI=';'.join(sorted(set(f[4] for f in fis))), 全サブクラス=';'.join(subs),
        電動_狭=int(any(is_narrow_elec(f) for f in fis)),
        電動_広=int(any(is_wide_elec(f) for f in fis)),
        温調=int(any(is_temp(f) for f in fis)),
        温調_設計案=int(any(is_temp_design(f) for f in fis)),
        温調_広=int(any(is_temp_wide(f) for f in fis)),
        半導体_厳=int(any(is_semi_strict(f) for f in fis)),
        ゲートバルブ系=int(any(is_f16k3(f) for f in fis) and bool(GATE_TITLE.search(x['発明の名称']))),
        半導体向け=int(any(is_semi_strict(f) for f in fis) or (any(is_f16k3(f) for f in fis) and bool(GATE_TITLE.search(x['発明の名称'])))),
        F16K3全て=int(any(is_f16k3(f) for f in fis)),
        半導体向け_S7式=int(any(is_semi_s7(f) for f in fis)),
        筆頭_電動=int(bool(head) and is_narrow_elec(head)),
        筆頭_温調=int(bool(head) and is_temp(head)),
        筆頭_半導体=int(bool(head) and (is_semi_strict(head) or (is_f16k3(head) and bool(GATE_TITLE.search(x['発明の名称']))))),
        別枠_電動語=int((any(f[0] in ('F15B', 'F16C') or (f[0] == 'B25J' and f[1] == 15) or (f[0] == 'F16K' and f[1] == 31 and f[3].startswith('04')) for f in fis))
                    and bool(KW_ELEC.search(text)) and not any(is_wide_elec(f) for f in fis)),
        リニア_H02K41=int(any(f[0] == 'H02K' and f[1] == 41 for f in fis)),
        弁操作_F16K31=int(any(f[0] == 'F16K' and f[1] == 31 for f in fis)),
        B70J=int(any(f[0] == 'B70J' for f in fis)),
        B25J15=int(any(f[0] == 'B25J' and f[1] == 15 for f in fis)),
        ステージ=x['ステージ'],
    )
    recs.append(rec)
keys = list(recs[0].keys())
with open(os.path.join(HERE, 'results.tsv'), 'w', encoding='utf-8', newline='') as fh:
    w = csv.writer(fh, delimiter='\t'); w.writerow(keys)
    for r in recs: w.writerow([r[k] for k in keys])
json.dump(dict(total_rows=len(rows), kept=len(recs), excluded=excl), open(os.path.join(HERE, 'c_counts.json'), 'w'), ensure_ascii=False, indent=1)
print('rows', len(rows), 'kept', len(recs)); [print(k, v) for k, v in excl.items()]

# ---- 検索 S5〜S7（工程B）との突き合わせ：実用新案を除く381件・期間で切らない
def recon():
    out = {}
    allp = [x for x in rows if not x['文献番号'].startswith('実登')]
    for name, fn in [('S5電動(H02K+H02P+F16H)', is_wide_elec), ('S6温調(F25B+G05D+F28D+F28F)', is_temp_wide), ('S7半導体(H10+H01L21/67+F16K51/02)', is_semi_s7)]:
        out[name] = sum(1 for x in allp if any(fn(f) for f in parse_fi(x['FI'])))
    out['特許（実用新案を除く）'] = len(allp)
    return out
print('突き合わせ', recon())
