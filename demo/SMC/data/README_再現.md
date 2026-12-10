# 再現の手順（SMC デモ・工程 C〜E）

CSV から図までを1本で再現する。標準ライブラリだけの Python 3（外部パッケージなし）。

## 置き場所（CSV は git に入らない）
- `jplatpat/smc_20160101-20261210_国内文献.csv`（J-PlatPat の CSV 出力・2026-12-10・416行。`.gitignore` の対象）
- 無いときは、J-PlatPat の検索ログ `jplatpat/search_log.md` の式（S1）で同じ範囲を出し直して、同じ名前で置く

## 実行（demo/SMC/ で）
```
python3 -I data/e_reproduce.py
```
1. `data/c_build_results.py` が CSV から `data/results.tsv`（320件）と `data/c_counts.json` を作る（工程C。results.tsv は共同出願人の会社名を含むので、このリポジトリには入れていない。CSV を置いてから実行する）
2. リポジトリの `scripts/ipl_aggregate.py` を2回回す：`charts/`（筆頭FI）・`charts/all_fi/`（全FI。B70J はこちらで見える）
3. 電動・温調・半導体向けの出願年別（`charts/field_by_year.svg|csv`）、共同出願人の種類別（`charts/coapplicants_by_type.svg|csv`）
4. 工程Cの件数と突き合わせて `data/e_reconcile.md` に書く（共同出願人の会社名はどこにも書き出さない）
5. `charts/aggregate.md` の末尾に 5〜7 節を足す

## 前提
- 数え方の定義は付録 F と `data/c_build_results.py` の関数。筆頭FIは CSV の FI 欄の先頭（CSV に筆頭の印は無い）
- 未公開分の印：取得日 2026-12-10 の2年前＝2024年出願から（`--partial-years 2`）
- 実行すると `charts/` と `data/` の出力は上書きされる
