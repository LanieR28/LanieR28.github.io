#!/usr/bin/env python3 -I
"""卡池一览：从 PRTS「卡池一览」各页的 wikitext 解析出历代寻访卡池（限时 / 常驻标准 / 常驻中坚），写 pools.json。
用法：build_pools.py <原始目录> <输出目录>   原始目录缓存 PRTS 页面（pools_*.json），不存在就联网取。
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

RAW, OUT = sys.argv[1], sys.argv[2]
UA = {"User-Agent": "ArknightsPlanner/1.0"}
CST = timezone(timedelta(hours=8))
PAGES = [("limited", "卡池一览/限时寻访")]
PAGES += [("norm", f"卡池一览/常驻标准寻访/{y}") for y in range(2019, 2027)]
PAGES += [("classic", f"卡池一览/常驻中坚寻访&中坚甄选/{y}") for y in range(2023, 2027)]


def fetch(title):
    f = os.path.join(RAW, "pools_" + re.sub(r"[^\w]", "_", title) + ".txt")
    if os.path.exists(f) and time.time() - os.path.getmtime(f) < 3600:
        return open(f, encoding="utf-8").read()
    u = "https://prts.wiki/api.php?" + urllib.parse.urlencode(
        {"action": "parse", "page": title, "prop": "wikitext", "format": "json"})
    for _ in range(3):
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60))
            w = d["parse"]["wikitext"]["*"]
            open(f, "w", encoding="utf-8").write(w)
            return w
        except Exception as e:
            err = e; time.sleep(2)
    print("取不到", title, err, file=sys.stderr)
    return ""


def split_rows(w):
    """按最外层表格的 |- 切行，再按行首 | 切格（嵌套的 {| ... |} 整体算格内内容）。"""
    rows, cur, depth = [], None, 0
    for ln in w.split("\n"):
        s = ln.strip()
        if s.startswith("{|"):
            depth += 1
            if depth > 1 and cur is not None: cur[-1] += "\n" + ln
            continue
        if s.startswith("|}"):
            if depth > 1 and cur is not None: cur[-1] += "\n" + ln
            depth -= 1
            continue
        if depth == 1:
            if s.startswith("|-"):
                if cur: rows.append(cur)
                cur = []
            elif s.startswith("!") or s.startswith("<!--"):
                continue
            elif s.startswith("|") and cur is not None:
                cur.append(s[1:])
            elif cur:
                cur[-1] += "\n" + ln
        elif depth > 1 and cur is not None and cur:
            cur[-1] += "\n" + ln
    if cur: rows.append(cur)
    return rows


HEAD = re.compile(r"\{\{干员头像\|([^|}]+)((?:\|[^}]*)?)\}\}")


def heads(t):
    out = []
    for m in HEAD.finditer(t):
        fl = m.group(2)
        out.append({"n": m.group(1).strip(),
                    **({"lim": 1} if "limited=1" in fl else {}),
                    **({"shop": 1} if "shop=1" in fl or "shop2=1" in fl else {})})
    return out


def parse_cell_heads(t):
    """格内：外层的头像是「本期 UP」；嵌套折叠表里的头像是「卡池范围/可甄选」。"""
    nested = re.findall(r"\{\|.*?\n\|\}", t, flags=re.S)
    outer = t
    for n in nested: outer = outer.replace(n, "")
    pool = []
    for n in nested:
        title = re.search(r"!\s*([^\n]*)", n)
        pool.append({"title": title.group(1).strip() if title else "", "ops": heads(n)})
    notes = [x.strip("※ ").strip() for x in outer.split("\n") if x.strip().startswith("※")]
    return heads(outer), pool, notes


def parse_time(t):
    m = re.findall(r"(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)", t)
    if len(m) < 2: return None
    f = lambda x: int(datetime(*map(int, x), tzinfo=CST).timestamp())
    return f(m[0]), f(m[1]) + 60


def parse_row(kind, cells):
    off = 0 if kind == "limited" else 1
    if len(cells) < 4 + off: return None
    no = ""
    if off:
        no = re.sub(r'^[^|]*\|(?=[^|]*$)', "", cells[0]).strip() if "style=" in cells[0] else cells[0].strip()
    page = cells[off]
    img = re.search(r"\[\[文件:([^|\]]+)", page)
    link = re.search(r"link=([^\]|]+)", page)
    tl = re.findall(r"\[\[(?!文件)([^\]|]+)(?:\|([^\]]+))?\]\]", page)
    title = ""
    if tl: title = (tl[-1][1] or tl[-1][0]).strip()
    tm = parse_time(cells[off + 1])
    if not tm: return None
    six, p6, n6 = parse_cell_heads(cells[off + 2])
    five, p5, n5 = parse_cell_heads(cells[off + 3])
    if not title:
        title = {"norm": "标准寻访", "classic": "中坚寻访"}[kind] + (no and f" {no}")
    kernal = "#var:kernal" in page
    return {"kind": kind, "no": no, "title": re.sub(r"\{\{[^}]*\}\}", "", title).strip(),
            "start": tm[0], "end": tm[1],
            "art": img.group(1).strip() if img else "", "link": link.group(1).strip() if link else "",
            "kernal": kernal, "six": six, "five": five,
            "pool6": p6, "pool5": p5, "notes": n6 + n5}


pools = []
for kind, title in PAGES:
    w = fetch(title)
    n0 = len(pools)
    for r in split_rows(w):
        try:
            p = parse_row(kind, r)
        except Exception as e:
            print("行解析失败", title, e, file=sys.stderr); p = None
        if p: pools.append(p)
    print(title, len(pools) - n0)
pools.sort(key=lambda p: -p["start"])
# 联动寻访：游戏数据里 gachaRuleType == LINKAGE 的卡池（按卡池名，复刻也算；PRTS 把它们放在限时寻访页里）
_nz = lambda t: re.sub(r"[·、，,\s]", "", t)
try:
    _gt = json.load(open(os.path.join(RAW, "gacha_table.json"), encoding="utf-8"))
    _ln = {c["gachaPoolName"] for c in _gt["gachaPoolClient"] if c["gachaRuleType"] == "LINKAGE"}
    for p in pools:
        if p["kind"] == "limited" and any(_nz(p["title"]).startswith(_nz(n)) for n in _ln):
            p["linkage"] = True
except Exception as e:
    print("联动卡池标记失败", e, file=sys.stderr)
os.makedirs(OUT, exist_ok=True)
json.dump(pools, open(os.path.join(OUT, "gachapools.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("共", len(pools), "个卡池 →", os.path.join(OUT, "gachapools.json"))


# ---------- 干员池元数据：规则页的「移出 / 收录」批次 + 角色表，给模拟寻访算卡池范围 ----------
def batches(rule):
    """返回 {'norm': [{t, six, five}], 'classic': [{t, six, five, four, three}]}"""
    out = {"norm": [], "classic": []}
    sec = None; cur = None; star = None
    for ln in rule.split("\n"):
        s = ln.strip()
        if s.startswith("===寻访移出干员==="): sec = "norm"
        elif s.startswith("===寻访收录干员==="): sec = "classic"
        elif s.startswith("==") and not s.startswith("==="): sec = None if "寻访" not in s or s.startswith("==限定") else sec
        if sec is None: continue
        if s.startswith("!colspan=2|第"):
            cur = {"t": 0, "six": [], "five": [], "four": [], "three": []}; out[sec].append(cur); continue
        m = re.match(r"!colspan=2\|(?:移出|收录)时间：(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d)", s)
        if m and cur is not None:
            cur["t"] = int(datetime(*map(int, m.groups()), tzinfo=CST).timestamp()); continue
        m = re.match(r"!(★+)$", s)
        if m: star = {6: "six", 5: "five", 4: "four", 3: "three"}.get(len(m.group(1))); continue
        if s.startswith("|") and star and cur is not None and "/" in s or (s.startswith("|") and star and cur is not None and len(s) > 1 and not s.startswith("|-") and not s.startswith("|}")):
            cur[star] += [x.strip() for x in s[1:].split("/") if x.strip()]; star = None
    return out

rule = fetch("寻访规则")
bt = batches(rule)
ct = json.load(open(os.path.join(RAW, "character_table.json"), encoding="utf-8"))
ops = []
first = {}
for p in pools:
    for o in p["six"] + p["five"]:
        first[o["n"]] = min(first.get(o["n"], 1 << 60), p["start"])
RAR = {"TIER_1": 1, "TIER_2": 2, "TIER_3": 3, "TIER_4": 4, "TIER_5": 5, "TIER_6": 6}
for cid, c in ct.items():
    if not cid.startswith("char_") or c.get("isNotObtainable"): continue
    if "招募寻访" not in (c.get("itemObtainApproach") or ""): continue
    ops.append({"n": c["name"], "id": cid, "r": RAR.get(c["rarity"], 0), "sp": 1 if c.get("isSpChar") else 0})
# 初始干员池：开服第一期标准寻访的「全部可能出现的干员」；限定/联动：PRTS 头像带 limited=1 的干员
orig = []
try:
    gt = json.load(open(os.path.join(RAW, "gacha_table.json"), encoding="utf-8"))
    det = next(c["gachaPoolDetail"] for c in gt["gachaPoolClient"] if c["gachaPoolId"] == "NORM_0_1_1")
    for blk in re.split(r"-{5,}", det.split("※全部可能出现的干员※")[1]):
        m = re.search(r"(★+)(?:\((\d+)%\))?\\?n?(.*)", blk.replace("\\n", "\n"), re.S)
        if m and len(m.group(1)) >= 5:
            orig += [re.sub(r"（.*?）|\(.*?\)", "", x).strip() for x in m.group(3).split("\n\n")[0].replace("\n", " ").split("/") if x.strip()]
except Exception as e:
    print("初始干员池取不到", e, file=sys.stderr)
limited = sorted({o["n"] for p in pools for o in p["six"] + p["five"] if o.get("lim")})
json.dump({"ops": ops, "firstUp": first, "orig": orig, "lim": limited, "norm": bt["norm"], "classic": bt["classic"]},
          open(os.path.join(OUT, "gachameta.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("干员池元数据：", len(ops), "名；移出批次", len(bt["norm"]), "收录批次", len(bt["classic"]))
