"""改評分者分配（2026-10-14 與使用者確認）：3 人各評 2/3、每題 2 人 → 2 人、每題 1 人＋20 頁重疊。

原因：評分者 2 號評完 133 頁就不再評，3 號不參加。新規則：
    2 號  維持原本的頁序，只算他評完的 133 頁（照用，見 spec 的揭露事項）
    1 號  其餘 107 頁 ＋ 從 2 號評完的頁裡純隨機抽 20 頁（重疊頁，用來算兩人的一致性），
          全部打散；評分者看不出哪些是重疊頁
    3 號  拿掉

頁面、圖、每個結果的題號都不動（不重建題目包），2 號已匯出的結果檔照樣對得上；
只改 pack.js 的 orders 與 version，並把分配寫進答案檔。

用法（在 exp2/ 底下）：.venv/bin/python tools/reassign_raters.py results/ratings/<2 號的結果檔>.json
產出：data/rating_pack/pack.js（覆寫）、data/rating_key.json 的 "assignment"
"""
import hashlib
import json
import random
import re
import sys
from pathlib import Path

EXP2 = Path(__file__).resolve().parents[1]
PACK = EXP2 / "data/rating_pack/pack.js"
KEY = EXP2 / "data/rating_key.json"
SEED = 20261014
N_OVERLAP = 20


def item_done(it):
    """與 rating/index.html 的 itemDone 相同：有分數；給 1–4 分時要勾類別或寫備註。"""
    return bool(it and it["score"] and (it["score"] == 5 or it["cats"] or it["note"].strip()))


def main():
    rating = json.load(open(sys.argv[1], encoding="utf8"))
    pack = json.loads(re.fullmatch(r"window\.PACK = (.*);\s*", PACK.read_text(encoding="utf8"), re.S).group(1))
    key = json.load(open(KEY, encoding="utf8"))
    if rating["slot"] != "2" or rating["pack_version"] != pack["version"]:
        sys.exit(f"結果檔不是這個題目包的 2 號：slot={rating['slot']} version={rating['pack_version']}")

    order2 = pack["orders"]["2"]
    done = [p for p in order2 if p in rating["answers"]
            and all(item_done(rating["answers"][p]["items"].get(i)) for i in pack["pages"][p]["items"])]
    rng = random.Random(SEED)
    overlap = rng.sample(done, N_OVERLAP)
    rest = [p for p in pack["pages"] if p not in set(done)]
    order1 = rest + overlap
    rng.shuffle(order1)

    old_version = pack["version"]
    pack["orders"] = {"1": order1, "2": order2}
    version = hashlib.sha256((old_version + json.dumps(pack["orders"])).encode()).hexdigest()[:12]
    pack["version"] = version
    PACK.write_text("window.PACK = " + json.dumps(pack, ensure_ascii=False) + ";\n", encoding="utf8")

    key["version"] = version
    key["slots"] = {"1": "其餘頁＋重疊頁", "2": "原本的 B+C 頁序，只算評完的頁"}
    key["assignment"] = {
        "note": "2026-10-14 改為 2 人、每題 1 人＋重疊頁；頁面與題號未變，"
                f"{old_version} 的結果檔（2 號）照樣適用",
        "same_pages_as": [old_version], "seed": SEED,
        "rater2_done": done, "overlap": overlap, "rater1": order1}
    json.dump(key, open(KEY, "w", encoding="utf8"), ensure_ascii=False, indent=1)

    n = lambda pids: sum(len(pack["pages"][p]["items"]) for p in pids)  # noqa: E731
    print(f"題目包 {old_version} → {version}")
    print(f"  2 號：評完 {len(done)} 頁／{n(done)} 個（照用）")
    print(f"  1 號：{len(order1)} 頁／{n(order1)} 個 = 其餘 {len(rest)} 頁 + 重疊 {len(overlap)} 頁")


if __name__ == "__main__":
    main()
