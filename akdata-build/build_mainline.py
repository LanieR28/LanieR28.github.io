#!/usr/bin/env python3
"""主线章节数据 → mainline.json。
每章：所属篇章（觉醒/幻灭/残阳/裂变）、剧情梗概/作战记录/作战环境文字（来自 mainline_prts.json）、
分组关卡（主线/支线/训练/绝境作战/隐藏剧情）、敌人、本章蚀刻章。
用法：python3 build_mainline.py <原始表目录> <输出目录>"""
import json, os, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor

SRC, OUT = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
def load(n): return json.load(open(os.path.join(SRC, n + '.json'), encoding='utf8'))
def maybe(n):
    p = os.path.join(SRC, n + '.json'); return load(n) if os.path.exists(p) else None
S, Z, I = load('stage_table')['stages'], load('zone_table')['zones'], load('item_table')['items']
HB, DB = maybe('enemy_handbook_table'), maybe('enemy_database')
MED = maybe('medal_table')['medalList'] if maybe('medal_table') else []
PRTS = json.load(open(os.path.join(HERE, 'mainline_prts.json'), encoding='utf8'))
OCC = {'ALWAYS': '固定', 'ALMOST': '必定', 'USUAL': '大概率', 'OFTEN': '概率', 'SOMETIMES': '小概率'}
ACTS = [(0, 3, '觉醒', 'Act initium'), (4, 8, '幻灭', 'Act Ⅰ'), (9, 14, '残阳', 'Act Ⅱ'), (15, 17, '裂变', 'Act Ⅲ')]
CN = '零一二三四五六七八九十'

def clean(t):
    t = (t or '').replace('\\n', '\n')
    return re.sub(r'<[^>]*>', '', t).strip()

LEVELS = 'https://raw.githubusercontent.com/Kengxxiao/ArknightsGameData/master/zh_CN/gamedata/levels/'
def level_enemies(level_id):
    path = os.path.join(SRC, 'levels', level_id.lower() + '.json')
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try: open(path, 'wb').write(urllib.request.urlopen(LEVELS + level_id.lower() + '.json', timeout=60).read())
        except Exception as e: print('level miss', level_id, e); return []
    try: return [r['id'] for r in json.load(open(path, encoding='utf8')).get('enemyDbRefs', []) if r.get('id')]
    except Exception:
        try: os.remove(path)
        except OSError: pass
        return []

IMM = {'stunImmune': '眩晕', 'silenceImmune': '沉默', 'sleepImmune': '睡眠', 'frozenImmune': '冻结', 'levitateImmune': '浮空', 'disarmedCombatImmune': '缴械',
       'fearedImmune': '恐惧', 'palsyImmune': '麻痹', 'attractImmune': '吸引', 'teleportImmune': '传送', 'groundBoundImmune': '禁锢', 'isolateImmune': '孤立'}
DMG = {'PHYSIC': '物理', 'MAGIC': '法术', 'HEAL': '治疗', 'NO_DAMAGE': '无伤害'}
def enemy_info(eid):
    h = (HB or {}).get('enemyData', {}).get(eid)
    d = next((x for x in (DB or {}).get('enemies', []) if x['Key'] == eid), None)
    if not h or not d: return None
    ed = d['Value'][0]['enemyData']; a = ed['attributes']
    def v(k):
        x = a.get(k) or {}
        return x.get('m_value') if x.get('m_defined') else None
    return {'id': eid, 'name': h['name'], 'index': h['enemyIndex'], 'level': h['enemyLevel'], 'desc': (h.get('description') or '').replace('\r', '').strip(),
            'dmg': [DMG.get(x, x) for x in (h.get('damageType') or [])], 'atkType': h.get('attackType') or '',
            'motion': (ed.get('motion') or {}).get('m_value'), 'abilities': [re.sub(r'<[^>]*>', '', x['text']) for x in (h.get('abilityList') or [])],
            'imm': [n for k, n in IMM.items() if v(k)],
            'hp': v('maxHp'), 'atk': v('atk'), 'def': v('def'), 'mr': v('magicResistance'), 'mov': v('moveSpeed'), 'bat': v('baseAttackTime'),
            'hpr': v('hpRecoveryPerSec'), 'mass': v('massLevel'), 'taunt': v('tauntLevel'), 'range': (ed.get('rangeRadius') or {}).get('m_value'),
            'life': (ed.get('lifePointReduce') or {}).get('m_value')}

def stage(sid, s):
    drops = []
    for r in (s.get('stageDropInfo') or {}).get('displayDetailRewards') or []:
        it = I.get(r['id'], {})
        drops.append({'id': r['id'], 'name': it.get('name', r['id']), 'icon': it.get('iconId'), 'type': r['type'],
                      'occ': '三星获得' if r.get('dropType') in ('COMPLETE', 'FIRST') else OCC.get(r.get('occPercent'), ''), 'first': False})
    return {'id': sid, 'code': s.get('code') or '', 'name': (s.get('name') or '').strip(), 'ap': s['apCost'], 'danger': s.get('dangerLevel'),
            'desc': clean(s.get('description')), 'drops': drops, 'exp': s.get('expGain'), 'favor': s.get('passFavor'),
            'story': s['apCost'] == 0 and not drops}

STAGE_CODE = re.compile(r'^(TR-S-\d+|TR-\d+|[A-Z]{0,3}\d{1,2}-\d{1,2}|EG-\d+)$')
def natural(code):
    return [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', code)]

def group_of(code):
    c = code.upper()
    if c.startswith('TR'): return '训练'
    if re.match(r'H\d', c): return '绝境作战'
    if re.match(r'S\d', c): return '支线'
    if c.startswith('EG'): return '隐藏剧情'
    return '主线'

def chapter_of_medal(m):
    g = m.get('getMethod') or ''
    x = re.search(r'关卡[A-Z]*(\d+)-', g) or re.search(r'第(.+?)章', g)
    if not x: return None
    t = x.group(1)
    if t.isdigit(): return int(t)
    if t in CN: return CN.index(t)
    if t == '十' : return 10
    if t.startswith('十'): return 10 + CN.index(t[1:])
    if t.endswith('十'): return CN.index(t[0]) * 10
    return None

def medals_for(n):
    out = []
    for m in MED:
        mid = m['medalId']
        if not mid.startswith(('medal_stage_normal', 'medal_stage_hard', 'medal_stage_fourstar')): continue
        g = m.get('getMethod') or ''
        ch = 0 if '序章至第三章' in g else chapter_of_medal(m)
        if ch != n: continue
        out.append({'id': mid, 'name': m['medalName'].strip('"“”'), 'tier': m['rarity'], 'get': re.sub(r'[\[\]]', '', g), 'desc': (m.get('description') or '').strip(), 'plated': False})
    return out

def zone_ids():
    ids = {}
    for k, v in Z.items():
        if v['type'] == 'MAINLINE': ids[int(k.split('_')[1])] = k
    for n, k in ((15, 'act2mainss_zone1'), (16, 'act3mainss_zone1'), (17, 'act4mainss_zone1')):
        if k in Z: ids[n] = k
    return ids

def build():
    res = {}
    zids = zone_ids()
    # 关卡文件先并发取下来
    lids = sorted({s['levelId'] for s in S.values() if s.get('zoneId') in set(zids.values()) and s.get('levelId')})
    if HB and DB and len(lids) > 3:
        with ThreadPoolExecutor(16) as ex: list(ex.map(level_enemies, lids))
    for n, zid in sorted(zids.items()):
        z = Z[zid]
        groups = {k: [] for k in ('主线', '支线', '隐藏剧情', '绝境作战', '训练')}
        raids = {}
        for sid, s in S.items():
            if s.get('zoneId') != zid: continue
            pre = sid.split('_')[0]
            if pre in ('easy', 'tough') or sid.endswith('#s'): continue
            st = stage(sid, s)
            if not STAGE_CODE.match(st['code'].strip()): continue   # 表里挂在主线区域下的别的活动关（SW-EV、AF、SA 等）不要
            if '#f#' in sid: raids[sid.split('#')[0]] = st; continue
            groups[group_of(st['code'])].append(st)
        for g, lst in groups.items():
            for st in lst:
                r = raids.get(st['id'])
                if r: st['raid'] = {'ap': r['ap'], 'drops': r['drops'], 'exp': r['exp'], 'favor': r['favor']}
            lst.sort(key=lambda s: natural(s['code']))
        enemies = {}
        for lst in groups.values():
            for st in lst:
                lid = S[st['id']].get('levelId')
                for eid in (level_enemies(lid) if lid else []):
                    for e in (eid, eid + '_2', eid.rsplit('_2', 1)[0] if eid.endswith('_2') else None):
                        if e and e not in enemies:
                            ei = enemy_info(e)
                            if ei: enemies[e] = ei
        act = next(a for a in ACTS if a[0] <= n <= a[1])
        p = PRTS.get(str(n), {})
        name = z.get('zoneNameSecond') or ''
        res[zid] = {'id': zid, 'no': n, 'act': act[2], 'actEn': act[3], 'name': name,
                    'title': ('序章' if n == 0 else '第%s章' % ('十' + CN[n - 10] if 10 < n < 20 else '十' if n == 10 else CN[n])),
                    'recall': p.get('recall', []), 'recordPlace': p.get('recordPlace'), 'record': p.get('record', []),
                    'envPlace': p.get('envPlace'), 'env': [l for l in p.get('env', []) if not l.startswith(('术语', '※', '累计满时'))],
                    'groups': [{'name': g, 'stages': lst} for g, lst in groups.items() if lst],
                    'medals': medals_for(n),
                    'enemies': sorted(enemies.values(), key=lambda e: e['index'])}
    return res

out = build()
os.makedirs(OUT, exist_ok=True)
json.dump(out, open(os.path.join(OUT, 'mainline.json'), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print('mainline', len(out), 'chapters', sum(len(g['stages']) for e in out.values() for g in e['groups']), 'stages',
      sum(len(e['enemies']) for e in out.values()), 'enemies', sum(len(e['medals']) for e in out.values()), 'medals')
