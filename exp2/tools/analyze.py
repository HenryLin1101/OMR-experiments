"""Stage 5：分析人工評分（計畫見 實驗二_stage5_plan.md，2026-10-16 使用者確認）。

只讀 results/ 底下的 JSON；所有隨機性都有固定 seed，重跑結果逐位元相同。

用法（在 exp2/ 底下）：.venv/bin/python tools/analyze.py
產出：results/analysis/{analysis.json, tables.md, figures/*.png|pdf}
"""
import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

EXP2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP2))
from tools import stats  # noqa: E402

RES = EXP2 / "results"
OUT = RES / "analysis"

CATS = ["pitch", "rhythm", "accidental", "key_time", "clef", "voice_staff",
        "tie_slur", "expression", "missing", "extra"]          # 與 rating/index.html 的 CATS 相同
MINOR = {"tie_slur", "expression"}                              # 事後換算：只勾這些又 < 4 分 → 4
TEXTURE = {"kern-P": "P", "musicxml-P": "P", "kern-M": "M", "musicxml-M": "M", "abc-M": "M"}
TEXTURE_PAIRS = [("kern-P", "kern-M"), ("musicxml-P", "musicxml-M")]
THRESH = (0.9, 0.8)                                             # 可用引擎：成功率、端到端可用率
THRESH_ALT = [(0.8, 0.7), (1.0, 0.9)]
FORMATS = ["kern", "musicxml", "abc", "lmx"]
VARIANTS_AUTO = ("C", "M")                                     # 指標的 parser 方案，第一個為主（見 auto_metrics.py）
PRIMARY = VARIANTS_AUTO[0]                                      # 2026-10-17 由 M 改為 C（M 會讀錯合格的 ABC 與移調的 kern）

SCENARIOS = {   # 計畫 §4；S5 與 render_fix 是 2026-10-18 加的（渲染器稽核，見 tools/render_audit.py）
    "S0": dict(recode=True, raters=("R1", "R2"), overlap="mean", drop_gt_mismatch=False, render_fix=True),
    "S1": dict(recode=False, raters=("R1", "R2"), overlap="mean", drop_gt_mismatch=False, render_fix=True),
    "S2": dict(recode=True, raters=("R1",), overlap="mean", drop_gt_mismatch=False, render_fix=True),
    "S3": dict(recode=True, raters=("R1", "R2"), overlap="R1", drop_gt_mismatch=False, render_fix=True),
    "S4": dict(recode=True, raters=("R1", "R2"), overlap="mean", drop_gt_mismatch=True, render_fix=True),
    "S5": dict(recode=True, raters=("R1", "R2"), overlap="mean", drop_gt_mismatch=False, render_fix=False),
}
SCENARIO_NOTE = {"S0": "主要結果（換算、重疊頁取平均、渲染器修正）", "S1": "不換算", "S2": "只用 R1",
                 "S3": "重疊頁用 R1", "S4": "拿掉 GT 與原圖不一致的頁", "S5": "不做渲染器修正"}
VERDICTS = {"only_renderer", "other_diff", "unsure"}             # results/render_review.json 的判斷

# RQ2：每個工具實際經過的元件（不分版本）。依據見 ENGINE_EVIDENCE，2026-10-16 逐一查證。
CHAINS = {
    "music21": ["music21 Humdrum reader", "music21 MusicXML writer"],
    "converter21": ["converter21 Humdrum reader", "music21 MusicXML writer"],
    "hum2xml": ["humextra hum2xml"],
    "musicxml2hum": ["humlib musicxml2hum"],
    "converter21:xml2kern": ["music21 MusicXML reader", "converter21 Humdrum writer"],
    "verovio:xml2kern": ["Verovio MusicXML importer", "humlib mei2hum"],
    "abc2xml": ["Vree abc2xml"],
    "legato:abc2xml": ["LEGATO cleanup_abc", "Vree abc2xml"],
    "music21:abc2xml": ["music21 ABC reader", "music21 MusicXML writer"],
    "xml2abc": ["Vree xml2abc"],
    "converter21:xml2abc": ["music21 MusicXML reader", "music21 MusicXML writer", "Vree xml2abc"],
    "hum2abc": ["humextra hum2abc"],
    "converter21:kern2abc": ["converter21 Humdrum reader", "music21 MusicXML writer", "Vree xml2abc"],
    "music21+xml2abc": ["music21 Humdrum reader", "music21 MusicXML writer", "Vree xml2abc"],
    "converter21:abc2kern": ["Vree abc2xml", "music21 MusicXML reader", "converter21 Humdrum writer"],
    "abc2xml+musicxml2hum": ["Vree abc2xml", "humlib musicxml2hum"],
    "olimpic:delinearize": ["olimpic Delinearizer"],
    "olimpic:linearize": ["olimpic Linearizer"],
}
ENGINE_EVIDENCE = [
    "各工具的步驟：tools/converters.py 的 TOOLS、tools/py_tools.py",
    "converter21.register(HUMDRUM／ABC) 只替換指定的 subconverter，MusicXML 讀寫仍是 music21"
    "（converter21/__init__.py:55–63）",
    "converter21 ABC reader = 內附 Vree abc2xml（VERSION 268）→ music21 MusicXML reader"
    "（converter21/abc/abcreader.py:17、74、95；abc2xml.py:24）",
    "converter21 ABC writer = music21 ScoreExporter → 內附 Vree xml2abc（VERSION 172）"
    "（converter21/abc/abcwriter.py:16、19、44、76；xml2abc.py:23）",
    "Verovio 的 MEI → Humdrum 是內嵌的 humlib mei2hum（_verovio.abi3.so 含符號 hum::Tool_mei2hum）",
    "olimpic Linearizer／Delinearizer 只用 xml.etree，不經 music21（app/linearization/*.py）",
]
MISSING_REASON = {"no_tool": "沒有直接工具", "lmx_mono": "LMX 只做鋼琴譜", "abc_piano": "沒有 ABC 鋼琴譜的原生語料"}


def load_json(path):
    return json.loads(path.read_text(encoding="utf8"))


def item_done(it):
    """與 rating/index.html 的 itemDone 相同。"""
    return bool(it and it["score"] and (it["score"] == 5 or it["cats"] or it["note"].strip()))


def recode(it):
    s = it["score"]
    return 4 if s < 4 and it["cats"] and set(it["cats"]) <= MINOR else s


# ── 載入與一致性檢查（計畫 §1）──

def load():
    key = load_json(RES / "rating_key.json")
    conv = load_json(RES / "conversions.json")["runs"]
    rend = load_json(RES / "renders.json")["renders"]
    raw = {"R1": load_json(RES / "ratings/rating_R1_slot1.json"),
           "R2": load_json(RES / "ratings/rating_R2_slot2.json")}
    asg = key["assignment"]
    pages_of = {"R1": asg["rater1"], "R2": asg["rater2_done"]}

    ok_versions = {key["version"], *asg["same_pages_as"]}
    for n, slot in [("R1", "1"), ("R2", "2")]:
        if raw[n]["pack_version"] not in ok_versions or raw[n]["slot"] != slot:
            raise ValueError(f"{n} 的結果檔與答案檔不符：{raw[n]['pack_version']} slot={raw[n]['slot']}")
    if set(pages_of["R1"]) | set(pages_of["R2"]) != set(key["pages"]):
        raise ValueError("兩人合計沒有涵蓋全部頁面")
    if set(pages_of["R1"]) & set(pages_of["R2"]) != set(asg["overlap"]):
        raise ValueError("兩人的交集不等於重疊頁")

    items_of = defaultdict(list)
    for iid, it in key["items"].items():
        items_of[it["page"]].append(iid)
    ratings = defaultdict(dict)        # iid → rater → {raw, rec, cats, note}
    for n, pids in pages_of.items():
        for p in pids:
            for iid in items_of[p]:
                it = raw[n]["answers"][p]["items"].get(iid)
                if not item_done(it):
                    raise ValueError(f"{n} 的 {p}/{iid} 沒評完")
                ratings[iid][n] = {"raw": it["score"], "rec": recode(it), "cats": it["cats"],
                                   "note": it["note"]}
    if set(ratings) != set(key["items"]):
        raise ValueError("有 item 沒有任何評分")

    by_cell = {}                       # (set, tool, sid) → iid（非控制題）
    for iid, it in key["items"].items():
        pg = key["pages"][it["page"]]
        if not it["tool"].startswith("control:"):
            k = (pg["set"], it["tool"], pg["sid"])
            if f"{k[0]}/{k[1]}/{k[2]}" not in rend or rend[f"{k[0]}/{k[1]}/{k[2]}"]["status"] != "ok":
                raise ValueError(f"item {iid} 沒有對應的成功渲染：{k}")
            by_cell[k] = iid
    rendered = {tuple(k.split("/", 2)) for k, v in rend.items()
                if v["status"] == "ok" and k.split("/")[1] != "gt"}
    if rendered != set(by_cell):
        raise ValueError(f"渲染成功的輸出與 item 不是一對一：{len(rendered)} vs {len(by_cell)}")
    for k, run in conv.items():
        if len(run["items"]) != 20:
            raise ValueError(f"{k} 不是 20 個 system")

    flagged = sorted(p for n, pids in pages_of.items() for p in pids
                     if raw[n]["answers"][p].get("gt_mismatch"))
    secs = {n: [(raw[n]["answers"][p]["seconds"], len(items_of[p])) for p in pids]
            for n, pids in pages_of.items()}

    # 渲染器稽核：候選（規則產生）與使用者看圖的判斷必須一一對應
    cand = load_json(RES / "render_audit.json")["candidates"]
    review = load_json(RES / "render_review.json")
    if set(cand) != set(review):
        raise ValueError(f"render_review.json 與 render_audit.json 的候選不一致：{set(cand) ^ set(review)}")
    for iid, r in review.items():
        if r["verdict"] not in VERDICTS or r["key"] != cand[iid]["key"]:
            raise ValueError(f"render_review.json 的 {iid} 不合格：{r}")
    render_fix = {iid for iid, r in review.items() if r["verdict"] == "only_renderer"}
    return dict(key=key, conv=conv, rend=rend, ratings=ratings, by_cell=by_cell, asg=asg,
                items_of=items_of, flagged=flagged, secs=secs, pages_of=pages_of,
                render_audit=cand, render_review=review, render_fix=render_fix)


# ── 每個 item 在某個情境下的分數 ──

def used_ratings(D, iid, sc):
    page = D["key"]["items"][iid]["page"]
    if sc["drop_gt_mismatch"] and page in D["flagged"]:
        return []
    rs = [(n, v) for n, v in D["ratings"][iid].items() if n in sc["raters"]]
    if len(rs) == 2 and sc["overlap"] == "R1":
        rs = [(n, v) for n, v in rs if n == "R1"]
    return rs


def fixed(D, iid, sc):
    """扣分全部來自渲染器（使用者看圖確認）→ 這個 item 算 5 分、勾的類別不計。"""
    return sc["render_fix"] and iid in D["render_fix"]


def value(D, iid, v, sc):
    return 5 if fixed(D, iid, sc) else v["rec" if sc["recode"] else "raw"]


def score(D, iid, sc):
    rs = used_ratings(D, iid, sc)
    if not rs:
        return None
    return sum(value(D, iid, v, sc) for _, v in rs) / len(rs)


# ── RQ1：每一格 ──

def cells(D):
    out = []
    for k, run in D["conv"].items():
        statuses = {}
        for sid, it in run["items"].items():
            s = it["status"]
            if s == "ok" and D["rend"][f"{run['set']}/{run['tool']}/{sid}"]["status"] != "ok":
                s = "render_fail"
            statuses[sid] = s
        out.append(dict(set=run["set"], tool=run["tool"], direction=run["direction"],
                        statuses=statuses))
    return out


def dropped_sids(D, cell, sc):
    if not sc["drop_gt_mismatch"]:
        return set()
    return {D["key"]["pages"][p]["sid"] for p in D["flagged"]
            if D["key"]["pages"][p]["set"] == cell["set"]
            and D["key"]["pages"][p]["direction"] == cell["direction"]}


def cell_stats(D, cell, sc, name):
    label = f"{name}/{cell['set']}/{cell['tool']}"
    drop = dropped_sids(D, cell, sc)
    sids = [s for s in cell["statuses"] if s not in drop]
    fails = Counter(cell["statuses"][s] for s in sids if cell["statuses"][s] != "ok")
    ok = [s for s in sids if cell["statuses"][s] == "ok"]
    iids = [D["by_cell"][(cell["set"], cell["tool"], s)] for s in ok]
    scored = [(s, i, score(D, i, sc)) for s, i in zip(ok, iids)]
    scored = [(s, i, v) for s, i, v in scored if v is not None]
    xs = [v for _, _, v in scored]
    n_in, n_ok, n = len(sids), len(ok), len(xs)

    dist, cats, note_only = Counter(), Counter(), 0.0
    comp = Counter()
    for _, i, _ in scored:
        rs = used_ratings(D, i, sc)
        comp["+".join(sorted(r for r, _ in rs))] += 1
        for _, v in rs:
            w = 1 / len(rs)
            dist[value(D, i, v, sc)] += w
            if fixed(D, i, sc):
                continue
            for c in v["cats"]:
                cats[c] += w
            if v["raw"] < 5 and not v["cats"]:
                note_only += w
    cat_share = {c: cats[c] / n for c in CATS} if n else {}
    top = max(cat_share.values(), default=0)
    by_rater = {}
    for r in sc["raters"]:
        ys = [value(D, i, D["ratings"][i][r], sc) for _, i, _ in scored if r in D["ratings"][i]]
        by_rater[r] = {"n": len(ys), "mean": st.mean(ys) if ys else None}
    full = n == n_ok
    usable = sum(v >= 4 for v in xs)
    return {
        "set": cell["set"], "texture": TEXTURE[cell["set"]], "direction": cell["direction"],
        "tool": cell["tool"], "n_inputs": n_in, "n_rendered": n_ok, "failures": dict(sorted(fails.items())),
        "success_rate": n_ok / n_in, "success_ci": stats.wilson(n_ok, n_in),
        "n_scored": n, "mean": st.mean(xs) if xs else None,
        "mean_ci": stats.bootstrap_mean(xs, label), "median": st.median(xs) if xs else None,
        "dist": {k: dist[k] for k in range(1, 6)},
        "perfect_rate": sum(v == 5 for v in xs) / n if n else None,
        "perfect_ci": stats.wilson(sum(v == 5 for v in xs), n),
        "e2e_usable": usable / n_in if full else None,
        "e2e_ci": stats.wilson(usable, n_in) if full else None,
        "categories": cat_share, "note_only": note_only,
        "main_error": [c for c in CATS if top > 0 and cat_share[c] == top],
        "raters": dict(sorted(comp.items())), "by_rater": by_rater,
        "_scores": {s: v for s, _, v in scored},
    }


# ── 同方向內的比較（計畫 §3）──

def groups(table):
    g = defaultdict(list)
    for c in table:
        g[(c["set"], c["direction"])].append(c)
    return g


def ranking(cs):
    rated = [c for c in cs if c["n_scored"]]
    return [c["tool"] for c in sorted(rated, key=lambda c: (-c["mean"], c["tool"]))]


def pairwise(D, tables, cell_list):
    out = []
    by = {name: {(c["set"], c["tool"]): c for c in t} for name, t in tables.items()}
    for (st_, direction), cs in groups(tables["S0"]).items():
        tools = [c["tool"] for c in cs if c["n_scored"]]
        fam = []
        for i, a in enumerate(tools):
            for b in tools[i + 1:]:
                ca, cb = by["S0"][(st_, a)], by["S0"][(st_, b)]
                common = sorted(set(ca["_scores"]) & set(cb["_scores"]))
                d = [ca["_scores"][s] - cb["_scores"][s] for s in common]
                sa = next(c for c in cell_list if c["set"] == st_ and c["tool"] == a)["statuses"]
                sb = next(c for c in cell_list if c["set"] == st_ and c["tool"] == b)["statuses"]
                only_a = sum(sa[s] == "ok" and sb[s] != "ok" for s in sa)
                only_b = sum(sb[s] == "ok" and sa[s] != "ok" for s in sa)
                same_sign = {}
                for name in tables:
                    xa, xb = by[name][(st_, a)]["_scores"], by[name][(st_, b)]["_scores"]
                    cm = set(xa) & set(xb)
                    same_sign[name] = (sum(xa[s] - xb[s] for s in cm) / len(cm)) if cm else None
                fam.append({
                    "set": st_, "direction": direction, "a": a, "b": b, "n_pairs": len(d),
                    "mean_diff": st.mean(d) if d else None,
                    "diff_ci": stats.bootstrap_mean(d, f"pair/{st_}/{a}/{b}"),
                    "p": stats.sign_flip_p(d) if d else None,
                    "success_only_a": only_a, "success_only_b": only_b,
                    "success_p": stats.mcnemar_exact(only_a, only_b),
                    "mean_diff_by_scenario": same_sign,
                })
        adj = stats.holm([f["p"] for f in fam])
        for f, q in zip(fam, adj):
            f["p_holm"] = q
            ds = [v for v in f["mean_diff_by_scenario"].values() if v is not None]
            f["sign_robust"] = all(v > 0 for v in ds) or all(v < 0 for v in ds)
        out += fam
    return out


# ── 評分品質（計畫 §5）──

def rater_quality(D):
    key = D["key"]
    ctrl = {}
    for r, pids in D["pages_of"].items():
        ids = [i for p in pids for i in D["items_of"][p]]
        ident = [D["ratings"][i][r]["raw"] for i in ids if key["items"][i]["tool"] == "control:identity"]
        plant = [D["ratings"][i][r] for i in ids if key["items"][i]["tool"] == "control:planted"]
        k = sum(v["raw"] < 5 for v in plant)
        per_item = [s / n for s, n in D["secs"][r] for _ in range(n)]
        ctrl[r] = {
            "pages": len(pids), "items": len(ids),
            "identity_scores": sorted(ident), "identity_mean": st.mean(ident),
            "planted_scores": sorted(v["raw"] for v in plant), "planted_detected": k,
            "planted_n": len(plant), "planted_ci": stats.clopper_pearson(k, len(plant)),
            "planted_pitch_ticked": sum("pitch" in v["cats"] for v in plant),
            "seconds_per_item_median": st.median(per_item),
            "total_minutes": sum(s for s, _ in D["secs"][r]) / 60,
            "score_dist_raw": dict(sorted(Counter(D["ratings"][i][r]["raw"] for i in ids).items())),
            "recoded_items": sum(D["ratings"][i][r]["raw"] != D["ratings"][i][r]["rec"] for i in ids),
            "gt_mismatch_pages": sum(p in D["flagged"] for p in pids),
        }

    pages = D["asg"]["overlap"]
    clusters = [[(D["ratings"][i]["R1"], D["ratings"][i]["R2"]) for i in D["items_of"][p]] for p in pages]
    flat = [u for c in clusters for u in c]

    def alpha_of(field):
        return lambda cl: stats.krippendorff_alpha([(a[field], b[field]) for c in cl for a, b in c])

    agree = {"pages": len(pages), "items": len(flat)}
    for field in ("raw", "rec"):
        a = [x[field] for x, _ in flat]
        b = [y[field] for _, y in flat]
        ci, undefined = stats.bootstrap_clusters(clusters, alpha_of(field), f"alpha/{field}")
        diff_ci, _ = stats.bootstrap_clusters(
            clusters, lambda cl: st.mean([x[field] - y[field] for c in cl for x, y in c]), f"diff/{field}")
        agree[field] = {
            "alpha_ordinal": stats.krippendorff_alpha(list(zip(a, b))), "alpha_ci": ci,
            "alpha_boot_undefined": undefined,
            "exact": sum(x == y for x, y in zip(a, b)) / len(a),
            "within1": sum(abs(x - y) <= 1 for x, y in zip(a, b)) / len(a),
            "mean_R1": st.mean(a), "mean_R2": st.mean(b),
            "mean_diff_R1_minus_R2": st.mean([x - y for x, y in zip(a, b)]), "mean_diff_ci": diff_ci,
            "crosstab": [[sum(x == i and y == j for x, y in zip(a, b)) for j in range(1, 6)]
                         for i in range(1, 6)],          # 列 = R1、欄 = R2
        }
    a5 = [x["raw"] == 5 for x, _ in flat]
    b5 = [y["raw"] == 5 for _, y in flat]
    agree["binary_5"] = {"kappa": stats.cohen_kappa(a5, b5), "pabak": stats.pabak(a5, b5),
                         "prevalence_5": (sum(a5) + sum(b5)) / (2 * len(a5))}
    both = [(x, y) for x, y in flat if x["raw"] < 5 and y["raw"] < 5]
    cat = {}
    for c in CATS:
        a = [c in x["cats"] for x, _ in both]
        b = [c in y["cats"] for _, y in both]
        cat[c] = {"n_R1": sum(a), "n_R2": sum(b), "n_both": sum(x and y for x, y in zip(a, b)),
                  "kappa": stats.cohen_kappa(a, b) if min(sum(a), sum(b)) >= 5 else None}
    agree["categories"] = {"n_items_both_below_5": len(both), "per_category": cat}
    return ctrl, agree


# ── RQ2：引擎 ──

def engines(table):
    out = {}
    for (st_, direction), cs in groups(table).items():
        parent = {c["tool"]: c["tool"] for c in cs}

        def find(x):
            while parent[x] != x:
                x = parent[x]
            return x
        tools = [c["tool"] for c in cs]
        for i, a in enumerate(tools):
            for b in tools[i + 1:]:
                if set(CHAINS[a]) & set(CHAINS[b]):
                    parent[find(b)] = find(a)
        grp = defaultdict(list)
        for t in tools:
            grp[find(t)].append(t)
        grp = sorted(grp.values())

        def usable(th):
            ok = {c["tool"] for c in cs if c["success_rate"] >= th[0] and (c["e2e_usable"] or 0) >= th[1]}
            return sum(any(t in ok for t in g) for g in grp)
        shared = set.intersection(*[set(CHAINS[t]) for t in tools])
        out[f"{st_}|{direction}"] = {
            "set": st_, "direction": direction, "tools": tools,
            "chains": {t: CHAINS[t] for t in tools}, "engine_groups": grp,
            "n_engines": len(grp), "shared_by_all": sorted(shared) if len(tools) > 1 else [],
            "usable_engines": usable(THRESH),
            "usable_engines_alt": {f"{a:.1f}/{b:.1f}": usable((a, b)) for a, b in THRESH_ALT},
        }
    return out


# ── RQ3：織度 ──

def texture(D, table):
    by = {(c["set"], c["tool"]): c for c in table}
    out = []
    for p, m in TEXTURE_PAIRS:
        for c in table:
            if c["set"] != p or (m, c["tool"]) not in by:
                continue
            cm = by[(m, c["tool"])]
            xs, ys = list(cm["_scores"].values()), list(c["_scores"].values())
            out.append({
                "direction": c["direction"], "tool": c["tool"], "P_set": p, "M_set": m,
                "mean_P": c["mean"], "mean_M": cm["mean"],
                "diff_M_minus_P": (cm["mean"] - c["mean"]) if xs and ys else None,
                "diff_ci": stats.bootstrap_mean_diff(xs, ys, f"tex/{c['tool']}/{p}"),
                "success_P": c["success_rate"], "success_M": cm["success_rate"],
                "e2e_P": c["e2e_usable"], "e2e_M": cm["e2e_usable"],
            })
    notes = {}
    for k, run in D["conv"].items():
        notes.setdefault(run["set"], st.mean(it["gt_notes"] for it in run["items"].values()))
    return out, notes


# ── 成熟度矩陣 ──

def matrix(table, eng):
    out = {}
    for tex in ("P", "M"):
        for s in FORMATS:
            for d in FORMATS:
                if s == d:
                    continue
                cs = [c for c in table if c["texture"] == tex and c["direction"] == f"{s} → {d}"]
                k = f"{tex}|{s} → {d}"
                if not cs:
                    why = ("no_tool" if "lmx" in (s, d) and "musicxml" not in (s, d)
                           else "lmx_mono" if "lmx" in (s, d) else "abc_piano")
                    out[k] = {"missing": why, "reason": MISSING_REASON[why]}
                    continue
                best = max(cs, key=lambda c: ((c["e2e_usable"] or 0), c["mean"] or 0))
                e = eng[f"{cs[0]['set']}|{cs[0]['direction']}"]
                out[k] = {"set": cs[0]["set"], "n_tools": len(cs), "n_engines": e["n_engines"],
                          "usable_engines": e["usable_engines"], "best_tool": best["tool"],
                          "best_success": best["success_rate"], "best_mean": best["mean"],
                          "best_e2e": best["e2e_usable"], "best_main_error": best["main_error"]}
    return out


# ── RQ4：自動指標（計畫見 實驗二_stage4_plan.md）──

SET_FORMAT = {"kern-P": "kern", "kern-M": "kern", "musicxml-P": "musicxml", "musicxml-M": "musicxml",
              "abc-M": "abc"}
READERS = {   # 指標讀各格式時經過的元件
    "M": {"kern": ["music21 Humdrum reader"], "abc": ["music21 ABC reader"],
          "musicxml": ["music21 MusicXML reader"],
          "lmx": ["olimpic Delinearizer", "music21 MusicXML reader"]},
    "C": {"kern": ["converter21 Humdrum reader"], "abc": ["Vree abc2xml", "music21 MusicXML reader"],
          "musicxml": ["music21 MusicXML reader"],
          "lmx": ["olimpic Delinearizer", "music21 MusicXML reader"]},
}
NED_DETAILS = ("Default", "NoSlurs", "NotesAndRests")
# musicdiff 的 edit 類別 → 人工的錯誤類別（近似對應；chord symbol、barline、note head、kern syntax 沒有對應）
EDIT_TO_CAT = {
    "wrong note": "pitch", "wrong dot": "rhythm", "wrong flag/beam": "rhythm", "wrong tuplet": "rhythm",
    "wrong graceness": "rhythm", "wrong accidental": "accidental", "wrong keysig": "key_time",
    "wrong timesig": "key_time", "wrong clef": "clef", "entire staff insert/delete": "voice_staff",
    "wrong staff group": "voice_staff", "wrong tie": "tie_slur", "wrong slur": "tie_slur",
    "wrong articulation": "expression", "wrong ornament": "expression", "wrong dynamic": "expression",
    "wrong crescendo": "expression", "wrong diminuendo": "expression", "wrong direction": "expression",
    "wrong tempo": "expression", "wrong fingered tremolo": "expression",
    "entire measure insert/delete": "missing",
}


def circularity(cell, v):
    """GT 端循環：工具元件 ∩ 指標讀 GT 的元件；輸出端同源：工具最後一個元件與指標讀輸出的元件同函式庫。"""
    chain = CHAINS[cell["tool"]]
    gt_side = sorted(set(chain) & set(READERS[v][SET_FORMAT[cell["set"]]]))
    dst = cell["direction"].split(" → ")[1]
    out_side = chain[-1].split()[0] in {c.split()[0] for c in READERS[v][dst]}
    return gt_side, out_side


def order_agrees(hm, mm):
    """人工平均（越高越好）與指標平均（越低越好）在每一對人工分得出高低的工具上都同向；
    比較不到任何一對（工具 < 2 或人工全部打平）時回傳 None。"""
    pairs = [(a, b) for a in hm for b in hm if a < b and b in mm and a in mm and hm[a] != hm[b]]
    if not pairs:
        return None
    return all((hm[a] - hm[b]) * (mm[b] - mm[a]) > 0 for a, b in pairs)


def rq4(D, tables, pairs):
    auto = load_json(RES / "auto_metrics.json")
    items = auto["items"]
    cells_ = [c for c in tables["S0"] if c["n_scored"]]
    for c in cells_:
        for sid in c["_scores"]:
            for v in VARIANTS_AUTO:
                if f"{c['set']}/{c['tool']}/{sid}" not in items[v]:
                    raise ValueError(f"auto_metrics.json 缺 {v} {c['set']}/{c['tool']}/{sid}")

    def rec(v, c, sid):
        return items[v][f"{c['set']}/{c['tool']}/{sid}"]

    def rows(v, d, scope="all", unparse_as_one=False, cs=None):
        out = []
        for c in cs or cells_:
            if scope == "no_circular" and circularity(c, v)[0]:
                continue
            for sid, h in c["_scores"].items():
                r = rec(v, c, sid)
                if r["status"] == "ok":
                    m = r["detail"][d]["omr_ned"]
                elif unparse_as_one and r["status"] in ("unparseable_pred", "unscorable_pred", "misparsed_pred"):
                    m = 1.0
                else:
                    continue
                out.append(((c["set"], c["direction"], sid), h, m))
        return out

    def corr(rws, label):
        if len(rws) < 3:
            return {"n": len(rws), "spearman": None, "spearman_ci": None, "kendall_tau_b": None}
        by_page = defaultdict(list)
        for p, h, m in rws:
            by_page[p].append((h, m))
        cl = list(by_page.values())
        h = [r[1] for r in rws]
        m = [r[2] for r in rws]

        def rho(cs):
            return stats.spearman([a for x in cs for a, _ in x], [b for x in cs for _, b in x])
        point = stats.spearman(h, m)
        ci = stats.bootstrap_clusters(cl, rho, f"rq4/{label}")[0] if len(cl) >= 5 and point is not None else None
        return {"n": len(rws), "pages": len(cl), "spearman": point, "spearman_ci": ci,
                "kendall_tau_b": stats.kendall_tau_b(h, m)}

    R = {"versions": auto["versions"], "checks": auto["checks"]}
    # 指標讀不了、人卻評過的輸出
    R["status"] = {v: dict(sorted(Counter(rec(v, c, sid)["status"] for c in cells_ for sid in c["_scores"]).items()))
                   for v in VARIANTS_AUTO}
    R["unscorable_by_cell"] = {
        f"{c['set']}|{c['tool']}": {v: sum(rec(v, c, s)["status"] != "ok" for s in c["_scores"]) for v in VARIANTS_AUTO}
        for c in cells_ if any(rec(v, c, s)["status"] != "ok" for v in VARIANTS_AUTO for s in c["_scores"])}
    R["circularity"] = {f"{c['set']}|{c['tool']}": {v: dict(zip(("gt_side", "out_side"), circularity(c, v)))
                                                     for v in VARIANTS_AUTO} for c in cells_}
    # 1. 逐 item 相關
    R["correlation"] = {f"{v}|{d}|{scope}": corr(rows(v, d, scope), f"{v}/{d}/{scope}")
                        for v in VARIANTS_AUTO for d in NED_DETAILS for scope in ("all", "no_circular")}
    R["correlation_unparse_as_one"] = {v: corr(rows(v, "Default", unparse_as_one=True), f"{v}/one")
                                       for v in VARIANTS_AUTO}
    R["correlation_by_direction"] = {
        f"{st_}|{direction}": {v: corr(rows(v, "Default", cs=[c for c in cs if c["n_scored"]]), f"{v}/{st_}/{direction}")
                               for v in VARIANTS_AUTO}
        for (st_, direction), cs in groups(tables["S0"]).items()}
    # 2. 工具排名（只用指標算得出來的 item，人工平均也用同一批）
    R["ranking"] = {}
    for (st_, direction), cs in groups(tables["S0"]).items():
        cs = [c for c in cs if c["n_scored"]]
        if len(cs) < 2:
            continue
        e = {}
        for v in VARIANTS_AUTO:
            hm, mm = {}, {}
            for c in cs:
                r = [(h, m) for _, h, m in rows(v, "Default", cs=[c])]
                if r:
                    hm[c["tool"]] = st.mean(h for h, _ in r)
                    mm[c["tool"]] = st.mean(m for _, m in r)
            th = sorted(hm, key=lambda t: (-hm[t], t))
            tm = sorted(mm, key=lambda t: (mm[t], t))
            e[v] = {"human": th, "metric": tm, "same_order": order_agrees(hm, mm),
                    "same_top": bool(th) and bool(tm) and th[0] == tm[0],
                    "human_means": hm, "metric_means": mm}
        mc, mm_ = e["C"]["metric_means"], e["M"]["metric_means"]
        e["M_vs_C_same_order"] = order_agrees({t: -m for t, m in mc.items()}, mm_) if set(mc) == set(mm_) else None
        R["ranking"][f"{st_}|{direction}"] = e
    # 3. 配對方向是否一致（指標越低越好，所以同向 = 人工差與指標差異號）
    by_cell = {(c["set"], c["tool"]): c for c in cells_}
    R["pairwise"] = []
    for f in pairs:
        row = {"set": f["set"], "direction": f["direction"], "a": f["a"], "b": f["b"],
               "human_diff": f["mean_diff"], "human_p_holm": f["p_holm"]}
        for v in VARIANTS_AUTO:
            ca, cb = by_cell[(f["set"], f["a"])], by_cell[(f["set"], f["b"])]
            d = [rec(v, ca, s)["detail"]["Default"]["omr_ned"] - rec(v, cb, s)["detail"]["Default"]["omr_ned"]
                 for s in sorted(set(ca["_scores"]) & set(cb["_scores"]))
                 if rec(v, ca, s)["status"] == "ok" and rec(v, cb, s)["status"] == "ok"]
            md = st.mean(d) if d else None
            hs = (f["mean_diff"] > 0) - (f["mean_diff"] < 0)
            ms = 0 if md is None else (md < 0) - (md > 0)
            row[v] = {"n": len(d), "metric_diff": md,
                      "agree": None if hs == 0 or ms == 0 else hs == ms}
        R["pairwise"].append(row)
    # 4. 換 parser：每格平均 OMR-NED（各方案用自己算得出來的 item）與算不出來的數目
    R["parser_effect"] = []
    for c in cells_:
        e = {"set": c["set"], "tool": c["tool"], "gt_circular": {v: circularity(c, v)[0] for v in VARIANTS_AUTO}}
        for v in VARIANTS_AUTO:
            ok = [rec(v, c, s)["detail"]["Default"]["omr_ned"] for s in c["_scores"] if rec(v, c, s)["status"] == "ok"]
            e[v] = {"n": len(ok), "mean": st.mean(ok) if ok else None, "not_ok": len(c["_scores"]) - len(ok)}
        R["parser_effect"].append(e)
    # 5. 不一致的個案（主要方案、Default）
    allrows = [(c, sid, h, rec(PRIMARY, c, sid)) for c in cells_ for sid, h in c["_scores"].items()]
    allrows = [(c, sid, h, r["detail"]["Default"]["omr_ned"], r) for c, sid, h, r in allrows if r["status"] == "ok"]

    def case(c, sid, h, m, r):
        return {"set": c["set"], "direction": c["direction"], "tool": c["tool"], "sid": sid, "human": h,
                "omr_ned": m, "edits": {k: v for k, v in r["detail"]["Default"]["edits"].items() if v}}
    R["discordant"] = {
        "metric_low_human_low": [case(*x) for x in sorted((x for x in allrows if x[2] <= 3 and x[3] <= 0.01),
                                                          key=lambda x: (x[3], x[2], x[0]["tool"], x[1]))],
        "metric_high_human_5": [case(*x) for x in sorted((x for x in allrows if x[2] == 5),
                                                         key=lambda x: (-x[3], x[0]["tool"], x[1]))[:10]],
    }
    R["points"] = [{"set": c["set"], "tool": c["tool"], "sid": sid, "human": h,
                    **{v: (rec(v, c, sid)["detail"]["Default"]["omr_ned"] if rec(v, c, sid)["status"] == "ok" else None)
                       for v in VARIANTS_AUTO}} for c in cells_ for sid, h in c["_scores"].items()]
    # 6. 錯誤類別對照（主要方案、Default）：人工有勾（S0 用到的評分者任一人）vs 指標該類 edit > 0
    sc0 = SCENARIOS["S0"]
    tab = {c: Counter() for c in sorted(set(EDIT_TO_CAT.values()))}
    for c, sid, h, m, r in allrows:
        iid = D["by_cell"][(c["set"], c["tool"], sid)]
        human = set() if fixed(D, iid, sc0) else {k for _, v in used_ratings(D, iid, sc0) for k in v["cats"]}
        metric = {EDIT_TO_CAT[k.removesuffix(" OMR-ED")] for k, v in r["detail"]["Default"]["edits"].items()
                  if v and k.removesuffix(" OMR-ED") in EDIT_TO_CAT}
        for cat in tab:
            tab[cat][("H" if cat in human else "h") + ("M" if cat in metric else "m")] += 1
    R["category_map"] = EDIT_TO_CAT
    R["categories"] = {cat: {"human_and_metric": t["HM"], "human_only": t["Hm"], "metric_only": t["hM"],
                             "neither": t["hm"],
                             "metric_recall": t["HM"] / (t["HM"] + t["Hm"]) if t["HM"] + t["Hm"] else None}
                       for cat, t in tab.items()}
    return R


RENDER_KIND = {"harte": "和弦記號寫在 `**harte`，Verovio 不畫",
               "tremolo": "ABC 兩音震音 `!///-!`，abcm2ps 不支援",
               "dangling_slur": "GT 有跨出裁切範圍的圓滑線：Verovio 不畫、abcm2ps 會畫",
               "gapped_tie": "GT 的連結線跨過中間的音：MuseScore 與 Verovio 畫法不同"}


def render_summary(D):
    by = defaultdict(Counter)
    for iid, c in D["render_audit"].items():
        by[c["kind"]]["n"] += 1
        by[c["kind"]][D["render_review"][iid]["verdict"]] += 1
    fixed_items = [{"key": D["render_audit"][i]["key"], "scores": [v["raw"] for v in D["ratings"][i].values()]}
                   for i in sorted(D["render_fix"], key=lambda i: D["render_audit"][i]["key"])]
    return {"by_kind": {k: {f: by[k][f] for f in ("n", *sorted(VERDICTS))} for k in RENDER_KIND if k in by},
            "kind_note": RENDER_KIND, "fixed": fixed_items, "n_fixed": len(fixed_items)}


# ── 輸出 ──

def tidy(x):
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {k: tidy(v) for k, v in x.items() if not str(k).startswith("_")}
    if isinstance(x, (list, tuple)):
        return [tidy(v) for v in x]
    return x


def fmt(x, pct=False, nd=2):
    if x is None:
        return "—"
    return f"{100 * x:.0f}%" if pct else f"{x:.{nd}f}"


def fci(ci, pct=False):
    return "" if not ci else f" [{fmt(ci[0], pct)}, {fmt(ci[1], pct)}]"


def figures(A):
    fig_dir = OUT / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 8, "svg.hashsalt": "exp2", "pdf.fonttype": 42})

    def save(fig, name):
        fig.savefig(fig_dir / f"{name}.png", dpi=200, bbox_inches="tight", metadata={"Software": None})
        fig.savefig(fig_dir / f"{name}.pdf", bbox_inches="tight", metadata={"CreationDate": None})
        plt.close(fig)

    # 1. 成熟度矩陣
    fig, axes = plt.subplots(1, 2, figsize=(9, 4), layout="constrained")
    for ax, tex, title in zip(axes, ("P", "M"), ("Pianoform", "Monophonic")):
        grid = [[None] * 4 for _ in range(4)]
        for i, s in enumerate(FORMATS):
            for j, d in enumerate(FORMATS):
                c = A["matrix"].get(f"{tex}|{s} → {d}")
                if c and "missing" not in c:
                    grid[i][j] = c["best_e2e"]
        ax.imshow([[v if v is not None else float("nan") for v in r] for r in grid],
                  vmin=0, vmax=1, cmap="viridis")
        for i, s in enumerate(FORMATS):
            for j, d in enumerate(FORMATS):
                c = A["matrix"].get(f"{tex}|{s} → {d}")
                if s == d:
                    txt, col = "", "black"
                elif "missing" in c:
                    txt, col = {"no_tool": "no tool", "lmx_mono": "n/a", "abc_piano": "no data"}[c["missing"]], "grey"
                else:
                    txt = f"{100 * c['best_e2e']:.0f}%\n{c['n_tools']}t/{c['n_engines']}e/{c['usable_engines']}u"
                    col = "white" if c["best_e2e"] < 0.6 else "black"
                ax.text(j, i, txt, ha="center", va="center", color=col, fontsize=7)
        ax.set_xticks(range(4), FORMATS)
        ax.set_yticks(range(4), FORMATS)
        ax.set_xlabel("target")
        ax.set_title(title)
    axes[0].set_ylabel("source")
    fig.suptitle("Best tool's end-to-end usable rate (outputs scored ≥ 4, of 20 inputs)\n"
                 "t = tools, e = independent engines, u = usable engines")
    save(fig, "maturity_matrix")

    # 2. 每格的結果分佈（失敗＋1–5 分），單位：20 個輸入
    cs = A["cells"]["S0"]
    labels = [f"{c['set']} | {c['tool']}" for c in cs]
    fig, ax = plt.subplots(figsize=(7, 0.22 * len(cs) + 1))
    left = [0.0] * len(cs)
    segs = [("failed", "#bbbbbb", lambda c: c["n_inputs"] - c["n_rendered"])] + [
        (str(k), plt.cm.RdYlGn((k - 1) / 4), lambda c, k=k: c["dist"][k]) for k in range(1, 6)]
    for name, color, f in segs:
        w = [f(c) for c in cs]
        ax.barh(range(len(cs)), w, left=left, color=color, label=name)
        left = [a + b for a, b in zip(left, w)]
    ax.set_yticks(range(len(cs)), labels)
    ax.invert_yaxis()
    ax.set_xlabel("outputs (of 20 inputs)")
    ax.legend(ncol=6, loc="lower center", bbox_to_anchor=(0.5, 1.0), frameon=False)
    save(fig, "score_dist")

    # 3. 錯誤類別（可複選，所以用熱圖，不用堆疊）
    rated = [c for c in cs if c["n_scored"]]
    fig, ax = plt.subplots(figsize=(7, 0.22 * len(rated) + 1.2))
    ax.imshow([[c["categories"][k] for k in CATS] for c in rated], vmin=0, vmax=1, cmap="Reds", aspect="auto")
    for i, c in enumerate(rated):
        for j, k in enumerate(CATS):
            v = c["categories"][k]
            if v >= 0.05:
                ax.text(j, i, f"{100 * v:.0f}", ha="center", va="center", fontsize=6,
                        color="white" if v > 0.6 else "black")
    ax.set_xticks(range(len(CATS)), CATS, rotation=45, ha="right")
    ax.set_yticks(range(len(rated)), [f"{c['set']} | {c['tool']}" for c in rated])
    ax.set_title("Share of rendered outputs tagged with each error category (%)")
    save(fig, "error_categories")

    # 4. 重疊頁的交叉表
    fig, axes = plt.subplots(1, 2, figsize=(6, 2.8))
    for ax, field, title in zip(axes, ("raw", "rec"), ("raw", "recoded")):
        ct = A["agreement"][field]["crosstab"]
        ax.imshow(ct, cmap="Blues")
        for i in range(5):
            for j in range(5):
                ax.text(j, i, ct[i][j], ha="center", va="center", fontsize=7)
        ax.set_xticks(range(5), range(1, 6))
        ax.set_yticks(range(5), range(1, 6))
        ax.set_xlabel("R2")
        ax.set_ylabel("R1")
        ax.set_title(f"{title}: α = {A['agreement'][field]['alpha_ordinal']:.3f}")
    save(fig, "rater_agreement")

    # 5. RQ4：OMR-NED vs 人工分數
    fig, axes = plt.subplots(1, 2, figsize=(7, 3), sharey=True, layout="constrained")
    rng = stats.rng_for("fig/rq4")
    for ax, v, title in zip(axes, VARIANTS_AUTO, ("C: converter21 (primary)", "M: music21 built-in")):
        pts = [(x["human"], x[v]) for x in A["rq4"]["points"] if x[v] is not None]
        ax.scatter([h + rng.uniform(-0.15, 0.15) for h, _ in pts], [m for _, m in pts], s=6, alpha=0.4)
        rho = A["rq4"]["correlation"][f"{v}|Default|all"]["spearman"]
        ax.set_title(f"{title}\nρ = {rho:.2f}, n = {len(pts)}")
        ax.set_xlabel("human score (S0)")
        ax.set_xticks(range(1, 6))
    axes[0].set_ylabel("OMR-NED (Default)")
    save(fig, "rq4_scatter")


def tables_md(A):
    L = ["# 實驗二 Stage 5 分析結果", "",
         "由 `tools/analyze.py` 產生，不要手改；數字的完整版在 `analysis.json`。計畫見 `實驗二_stage5_plan.md`。", "",
         "分數一律是 1–5；「換算」= 只勾連結線／圓滑線或表情記號卻 < 4 分的改成 4（S0 的預設）。CI 都是 95%：比例用 Wilson、"
         "平均分用 bootstrap（以 system 重抽、B = 10,000）、植入錯誤偵出率用 Clopper–Pearson。", ""]

    L += ["## 1. 評分品質", "", "| | R1 | R2 |", "|---|---|---|"]
    q = A["raters"]
    rows = [("頁／結果", lambda r: f"{r['pages']}／{r['items']}"),
            ("原始分數分佈 1–5", lambda r: " / ".join(str(r["score_dist_raw"].get(k, 0)) for k in range(1, 6))),
            ("換算改到的結果", lambda r: str(r["recoded_items"])),
            ("恆等控制平均（≥ 4.5）", lambda r: f"{r['identity_mean']:.2f}（n = {len(r['identity_scores'])}）"),
            ("植入錯誤偵出（≥ 80%）", lambda r: f"{r['planted_detected']}/{r['planted_n']} = "
             f"{fmt(r['planted_detected'] / r['planted_n'], True)}{fci(r['planted_ci'], True)}；勾音高 {r['planted_pitch_ticked']}"),
            ("每個結果秒數（中位數）", lambda r: f"{r['seconds_per_item_median']:.1f}"),
            ("總時間（分）", lambda r: f"{r['total_minutes']:.0f}"),
            ("標 GT 與原圖不一致的頁", lambda r: str(r["gt_mismatch_pages"]))]
    for name, f in rows:
        L.append(f"| {name} | {f(q['R1'])} | {f(q['R2'])} |")
    g = A["agreement"]
    L += ["", f"重疊頁 {g['pages']} 頁／{g['items']} 個結果（含控制題）：", "",
          "| | 原始 | 換算後 |", "|---|---|---|",
          f"| Krippendorff's α（ordinal，以頁 bootstrap）| {fmt(g['raw']['alpha_ordinal'], nd=3)}{fci(g['raw']['alpha_ci'])} "
          f"| {fmt(g['rec']['alpha_ordinal'], nd=3)}{fci(g['rec']['alpha_ci'])} |",
          f"| 完全一致／差 1 分內 | {fmt(g['raw']['exact'], True)}／{fmt(g['raw']['within1'], True)} "
          f"| {fmt(g['rec']['exact'], True)}／{fmt(g['rec']['within1'], True)} |",
          f"| 平均 R1／R2 | {fmt(g['raw']['mean_R1'])}／{fmt(g['raw']['mean_R2'])} | {fmt(g['rec']['mean_R1'])}／{fmt(g['rec']['mean_R2'])} |",
          f"| R1 − R2（以頁 bootstrap）| {fmt(g['raw']['mean_diff_R1_minus_R2'])}{fci(g['raw']['mean_diff_ci'])} "
          f"| {fmt(g['rec']['mean_diff_R1_minus_R2'])}{fci(g['rec']['mean_diff_ci'])} |", "",
          f"「5 分 vs < 5 分」：κ = {fmt(g['binary_5']['kappa'], nd=3)}、PABAK = {fmt(g['binary_5']['pabak'], nd=3)}、"
          f"5 分的比例 = {fmt(g['binary_5']['prevalence_5'], True)}。", "",
          f"錯誤類別（只看兩人都給 < 5 分的 {g['categories']['n_items_both_below_5']} 個；任一人勾選 < 5 次不算 κ）：", "",
          "| 類別 | R1 勾 | R2 勾 | 都勾 | κ |", "|---|---|---|---|---|"]
    for c, v in g["categories"]["per_category"].items():
        if v["n_R1"] or v["n_R2"]:
            L.append(f"| {c} | {v['n_R1']} | {v['n_R2']} | {v['n_both']} | {fmt(v['kappa'], nd=3)} |")

    ra = A["render_audit"]
    L += ["", "### 渲染器稽核（2026-10-18，`tools/render_audit.py`）", "",
          "人工看的是渲染圖：檔案裡有、但渲染器沒畫出來的內容會被誤扣。依規則列出候選，由 R1 看圖回答"
          "「除了渲染器那一處，GT 圖與輸出圖還有沒有其他差異」；沒有的，S0–S4 改成 5 分、勾的類別不計（S5 不改）。"
          "α 一律用原始評分。", "",
          "| 原因 | 候選 | 只差在渲染器（修正）| 有其他差異 | 看不出來 |", "|---|---|---|---|---|"]
    for kind, v in ra["by_kind"].items():
        L.append(f"| {ra['kind_note'][kind]} | {v['n']} | {v['only_renderer']} | {v['other_diff']} | {v['unsure']} |")
    L += ["", "修正的 item：" + "、".join(f"{x['key']}（{'/'.join(map(str, x['scores']))} → 5）" for x in ra["fixed"]) + "。"]

    L += ["", "## 2. RQ1：每一格（S0）", "",
          "| 集 | 方向 | 工具 | 成功 | 評分數 | 平均分 | 5 分率 | 端到端可用率 | 主要錯誤 | 評分者 |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for c in A["cells"]["S0"]:
        fails = "、".join(f"{k} {v}" for k, v in c["failures"].items())
        L.append(f"| {c['set']} | {c['direction']} | {c['tool']} | {c['n_rendered']}/{c['n_inputs']}"
                 f"{'（' + fails + '）' if fails else ''} | {c['n_scored']} | {fmt(c['mean'])}{fci(c['mean_ci'])} "
                 f"| {fmt(c['perfect_rate'], True)} | {fmt(c['e2e_usable'], True)}{fci(c['e2e_ci'], True)} "
                 f"| {'、'.join(c['main_error']) or '—'} | {'、'.join(f'{k} {v}' for k, v in c['raters'].items()) or '—'} |")

    L += ["", "## 3. 同方向內的配對比較（S0，以 system 配對、同頁同一位評分者）", "",
          "差 = 工具 a − 工具 b（只取兩邊都有評分的 system）；p 是 sign-flip 精確置換檢定，p_holm 在同一個（集, 方向）內校正；"
          "「穩健」= S0–S4 的差都同號；成功差是「只有 a 成功／只有 b 成功」的 system 數與精確 McNemar p。", "",
          "| 集 | 方向 | a | b | n | 差 | p | p_holm | 穩健 | 成功差 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for f in A["pairwise"]:
        L.append(f"| {f['set']} | {f['direction']} | {f['a']} | {f['b']} | {f['n_pairs']} | {fmt(f['mean_diff'])}{fci(f['diff_ci'])} "
                 f"| {fmt(f['p'], nd=3)} | {fmt(f['p_holm'], nd=3)} | {'是' if f['sign_robust'] else '否'} "
                 f"| {f['success_only_a']}／{f['success_only_b']}（p = {fmt(f['success_p'], nd=3)}）|")

    L += ["", "## 4. 敏感度分析：各情境的平均分與排名", "",
          "| 情境 | 說明 |", "|---|---|"] + [f"| {k} | {v} |" for k, v in SCENARIO_NOTE.items()]
    L += ["", "| 集 | 方向 | 工具 | " + " | ".join(SCENARIOS) + " |", "|---|---|---|" + "---|" * len(SCENARIOS)]
    by = {k: {(c["set"], c["tool"]): c for c in v} for k, v in A["cells"].items()}
    for c in A["cells"]["S0"]:
        L.append(f"| {c['set']} | {c['direction']} | {c['tool']} | " + " | ".join(
            f"{fmt(by[k][(c['set'], c['tool'])]['mean'])}（{by[k][(c['set'], c['tool'])]['n_scored']}）" for k in SCENARIOS) + " |")
    L += ["", "| 集 | 方向 | S0 排名 | 與 S0 不同的情境 |", "|---|---|---|---|"]
    for k, r in A["rankings"].items():
        diff = [s for s in SCENARIOS if r[s] != r["S0"]]
        L.append(f"| {k.split('|')[0]} | {k.split('|')[1]} | {' > '.join(r['S0']) or '—'} | "
                 f"{'、'.join(f'{s}：' + ' > '.join(r[s]) for s in diff) or '無'} |")

    L += ["", "## 5. RQ2：引擎", "", "依據：", ""] + [f"- {e}" for e in ENGINE_EVIDENCE]
    L += ["", f"可用 = 成功率 ≥ {THRESH[0]:.0%} 且端到端可用率 ≥ {THRESH[1]:.0%}（括號內是門檻 "
          + "、".join(f"{a:.0%}/{b:.0%}" for a, b in THRESH_ALT) + " 的結果）。", "",
          "| 集 | 方向 | 工具數 | 獨立引擎（群）| 全部共用 | 可用引擎 |", "|---|---|---|---|---|---|"]
    for e in A["engines"].values():
        grp = "；".join("{" + "、".join(g) + "}" for g in e["engine_groups"])
        L.append(f"| {e['set']} | {e['direction']} | {len(e['tools'])} | {e['n_engines']}：{grp} | "
                 f"{'、'.join(e['shared_by_all']) or '—'} | {e['usable_engines']}（"
                 + "、".join(str(v) for v in e["usable_engines_alt"].values()) + "）|")
    L += ["", "| 工具 | 元件 |", "|---|---|"] + [f"| {t} | {' → '.join(c)} |" for t, c in CHAINS.items()]

    L += ["", "## 6. RQ3：織度（M − P）", "",
          "⚠️ P 與 M 的語料不同（SMB 鋼琴譜 vs SMB 莫札特單手聲部；OLiMPiC vs PDMX），差距混了織度與語料。"
          "GT 平均音符數：" + "、".join(f"{k} {v:.1f}" for k, v in A["gt_notes"].items()) + "。", "",
          "| 方向 | 工具 | 平均 P | 平均 M | M − P | 成功 P／M | 端到端 P／M |", "|---|---|---|---|---|---|---|"]
    for t in A["texture"]:
        L.append(f"| {t['direction']} | {t['tool']} | {fmt(t['mean_P'])} | {fmt(t['mean_M'])} | "
                 f"{fmt(t['diff_M_minus_P'])}{fci(t['diff_ci'])} | {fmt(t['success_P'], True)}／{fmt(t['success_M'], True)} "
                 f"| {fmt(t['e2e_P'], True)}／{fmt(t['e2e_M'], True)} |")

    L += ["", "## 7. 成熟度矩陣（S0）", ""]
    for tex, name in (("P", "鋼琴譜"), ("M", "單聲部")):
        L += [f"**{name}**（每格：工具數／獨立引擎／可用引擎；最佳工具的端到端可用率、平均分、主要錯誤）", "",
              "| 來源 \\ 目標 | " + " | ".join(FORMATS) + " |", "|---|" + "---|" * 4]
        for s in FORMATS:
            row = []
            for d in FORMATS:
                c = A["matrix"].get(f"{tex}|{s} → {d}")
                if s == d:
                    row.append("")
                elif "missing" in c:
                    row.append(f"（{c['reason']}）")
                else:
                    row.append(f"{c['n_tools']}／{c['n_engines']}／{c['usable_engines']}；{c['best_tool']} "
                               f"{fmt(c['best_e2e'], True)}、{fmt(c['best_mean'])}、{'、'.join(c['best_main_error']) or '—'}")
            L.append(f"| {s} | " + " | ".join(row) + " |")
        L.append("")
    return "\n".join(L + rq4_md(A["rq4"]))


def rq4_md(R):
    L = ["## 8. RQ4：自動指標（musicdiff OMR-NED）", "",
         f"版本：{'、'.join(f'{k} {v}' for k, v in R['versions'].items())}。OMR-NED 越低越好，所以和人工分數的相關**應為負**。"
         "方案 C = converter21（主要，musicdiff 預設）；M = music21 內建 parser（spec 原訂，2026-10-17 改作對照：它會讀錯合格的 ABC 與移調的 kern）。細節等級 Default = AllObjects（主要）、"
         "NoSlurs = 不含圓滑線、NotesAndRests = 只看音符與休止符。ρ 的 CI 以頁 bootstrap。", "",
         "**健全檢查**：" + "；".join(f"{v}：" + "、".join(f"{k} {n}" for k, n in c.items()) for v, c in R["checks"].items()), "",
         "**人評過、指標的狀態**：" + "；".join(f"{v}：" + "、".join(f"{k} {n}" for k, n in c.items()) for v, c in R["status"].items()), ""]
    if R["unscorable_by_cell"]:
        L += ["| 格 | " + " | ".join(VARIANTS_AUTO) + " |", "|---|" + "---|" * len(VARIANTS_AUTO)]
        L += [f"| {k} | " + " | ".join(str(v[x]) for x in VARIANTS_AUTO) + " |" for k, v in R["unscorable_by_cell"].items()]
        L.append("")
    L += ["### 8.1 逐 item 相關", "", "| 方案 | 細節 | 範圍 | n | Spearman ρ | Kendall τ-b |", "|---|---|---|---|---|---|"]
    for k, c in R["correlation"].items():
        v, d, scope = k.split("|")
        L.append(f"| {v} | {d} | {'全部' if scope == 'all' else '排除 GT 端循環'} | {c['n']} | "
                 f"{fmt(c['spearman'], nd=3)}{fci(c['spearman_ci'])} | {fmt(c['kendall_tau_b'], nd=3)} |")
    for v, c in R["correlation_unparse_as_one"].items():
        L.append(f"| {v} | Default | 讀不了的輸出當 1.0 | {c['n']} | {fmt(c['spearman'], nd=3)}{fci(c['spearman_ci'])} "
                 f"| {fmt(c['kendall_tau_b'], nd=3)} |")
    L += ["", "各方向（Default）：", "", "| 集 | 方向 | n（C）| ρ（C）| ρ（M）|", "|---|---|---|---|---|"]
    for k, e in R["correlation_by_direction"].items():
        L.append(f"| {k.split('|')[0]} | {k.split('|')[1]} | {e['C']['n']} | {fmt(e['C']['spearman'], nd=3)}{fci(e['C']['spearman_ci'])} "
                 f"| {fmt(e['M']['spearman'], nd=3)}{fci(e['M']['spearman_ci'])} |")
    L += ["", "### 8.2 工具排名是否一致（Default；人工與指標都只用指標算得出來的 item）", "",
          "同序 = 人工平均分得出高低的每一對工具，指標都指向同一邊（人工打平的配對不比；比不到任何一對記為 —）。", "",
          "| 集 | 方向 | 人工（C 算得出的 item）| 指標 C | 同序（C）| 指標 M | 同序（M）| M、C 同序 |", "|---|---|---|---|---|---|---|---|"]
    yn = {True: "是", False: "**否**", None: "—"}
    for k, e in R["ranking"].items():
        L.append(f"| {k.split('|')[0]} | {k.split('|')[1]} | {' > '.join(e['C']['human'])} | {' > '.join(e['C']['metric'])} "
                 f"| {yn[e['C']['same_order']]} | {' > '.join(e['M']['metric']) or '—'} | {yn[e['M']['same_order']]} "
                 f"| {yn[e['M_vs_C_same_order']]} |")
    L += ["", "### 8.3 配對方向是否一致（Default）", "",
          "人工差 = a − b（分數，越高越好）；指標差 = a − b（OMR-NED，越低越好）。一致 = 兩者指向同一個較好的工具。", "",
          "| 集 | 方向 | a | b | 人工差 | p_holm | 指標差 C | 一致 C | 指標差 M | 一致 M |", "|---|---|---|---|---|---|---|---|---|---|"]
    for f in R["pairwise"]:
        L.append(f"| {f['set']} | {f['direction']} | {f['a']} | {f['b']} | {fmt(f['human_diff'])} | {fmt(f['human_p_holm'], nd=3)} "
                 f"| {fmt(f['C']['metric_diff'], nd=3)} | {yn[f['C']['agree']]} | {fmt(f['M']['metric_diff'], nd=3)} | {yn[f['M']['agree']]} |")
    L += ["", "### 8.4 換 parser 的影響：每格平均 OMR-NED（Default）", "",
          "| 集 | 工具 | C 平均（n）| M 平均（n）| M 算不出 | GT 端循環（C／M）|", "|---|---|---|---|---|---|"]
    for e in R["parser_effect"]:
        L.append(f"| {e['set']} | {e['tool']} | {fmt(e['C']['mean'], nd=3)}（{e['C']['n']}）| {fmt(e['M']['mean'], nd=3)}（{e['M']['n']}）"
                 f"| {e['M']['not_ok']} | "
                 f"{'、'.join(e['gt_circular']['C']) or '—'}／{'、'.join(e['gt_circular']['M']) or '—'} |")
    L += ["", "### 8.5 錯誤類別對照（C、Default）", "",
          "人工 = S0 用到的評分者有勾；指標 = 對應的 edit 類別 > 0。對應表見 `analysis.json` 的 `rq4.category_map`。", "",
          "| 類別 | 兩者都有 | 只有人工 | 只有指標 | 都沒有 | 指標抓到人工的比例 |", "|---|---|---|---|---|---|"]
    for cat, t in R["categories"].items():
        L.append(f"| {cat} | {t['human_and_metric']} | {t['human_only']} | {t['metric_only']} | {t['neither']} "
                 f"| {fmt(t['metric_recall'], True)} |")
    L += ["", "### 8.6 不一致的個案（C、Default）", ""]
    for name, title in (("metric_low_human_low", "指標 ≤ 0.01 但人工 ≤ 3（全部）"),
                        ("metric_high_human_5", "人工 5 分但指標最高的 10 個")):
        L += [f"**{title}**", "", "| 集 | 工具 | sid | 人工 | OMR-NED | 指標的 edit |", "|---|---|---|---|---|---|"]
        for x in R["discordant"][name]:
            L.append(f"| {x['set']} | {x['tool']} | {x['sid']} | {fmt(x['human'])} | {fmt(x['omr_ned'], nd=3)} | "
                     + "、".join(f"{k.removesuffix(' OMR-ED')} {v}" for k, v in x["edits"].items()) + " |")
        L.append("")
    return L


def main():
    D = load()
    cell_list = cells(D)
    tables = {name: [cell_stats(D, c, sc, name) for c in cell_list] for name, sc in SCENARIOS.items()}
    ctrl, agree = rater_quality(D)
    eng = engines(tables["S0"])
    tex, gt_notes = texture(D, tables["S0"])
    pw = pairwise(D, tables, cell_list)
    A = {
        "note": "由 tools/analyze.py 產生；計畫見 實驗二_stage5_plan.md",
        "counts": {"cells": len(cell_list), "outputs": 20 * len(cell_list),
                   "rendered": len(D["by_cell"]), "items": len(D["ratings"]),
                   "overlap_items": sum(len(v) == 2 for v in D["ratings"].values()),
                   "gt_mismatch_pages": D["flagged"]},
        "scenarios": {k: {**v, "note": SCENARIO_NOTE[k]} for k, v in SCENARIOS.items()},
        "raters": ctrl, "agreement": agree,
        "cells": tables,
        "pairwise": pw,
        "rankings": {f"{k[0]}|{k[1]}": {name: ranking(groups(t)[k]) for name, t in tables.items()}
                     for k in groups(tables["S0"])},
        "engines": eng, "engine_evidence": ENGINE_EVIDENCE,
        "texture": tex, "gt_notes": gt_notes,
        "matrix": matrix(tables["S0"], eng),
        "rq4": rq4(D, tables, pw),
        "render_audit": render_summary(D),
    }
    A = tidy(A)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "analysis.json").write_text(json.dumps(A, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    (OUT / "tables.md").write_text(tables_md(A) + "\n", encoding="utf8")
    figures(A)
    c = A["counts"]
    print(f"{c['cells']} 格、{c['outputs']} 個輸出、{c['rendered']} 個渲染成功、{c['items']} 個 item"
          f"（重疊 {c['overlap_items']}）→ {OUT.relative_to(EXP2)}/")


if __name__ == "__main__":
    main()
