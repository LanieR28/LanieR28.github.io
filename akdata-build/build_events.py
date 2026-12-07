#!/usr/bin/env python3
"""关卡活动数据：从 activity_table / stage_table / zone_table / item_table 生成 events.json。
用法：python3 build_events.py <原始表目录> <输出目录> [活动 id ...]（不给 id 就取最近开始的一个带关卡的 SideStory）"""
import json, os, re, sys, urllib.request

SRC, OUT = sys.argv[1], sys.argv[2]
def load(n): return json.load(open(os.path.join(SRC, n + '.json'), encoding='utf8'))
A, S, Z, I = load('activity_table'), load('stage_table'), load('zone_table'), load('item_table')['items']
def maybe(n):
    return load(n) if os.path.exists(os.path.join(SRC, n + '.json')) else None
HB, DB = maybe('enemy_handbook_table'), maybe('enemy_database')
MED = load('medal_table')['medalList'] if os.path.exists(os.path.join(SRC, 'medal_table.json')) else []
info = A['basicInfo']
ids = sys.argv[3:]
def is_ss(v):
    # 2025 起不少 SideStory 在表里 displayType 是 NONE（如 众生行记、墟、无忧梦呓…），只能靠 id 形态认
    return v.get('displayType') in ('SIDESTORY', 'BRANCHLINE') or bool(re.fullmatch(r'act\d+(side|sre)', v['id']) and v.get('hasStage'))

def collab_names():
    # PRTS 的「联动活动」分类；取不到就退回已知名单
    known = {'落叶逐火', '泡影苍霆', '水晶箭行动', '泰拉饭', '无忧梦呓', '源石尘行动', '月行水上', '亘古长明', '好久不见', '吉兆呈祥'}
    try:
        import urllib.parse
        q = urllib.parse.urlencode({'action': 'query', 'list': 'categorymembers', 'cmtitle': '分类:联动活动', 'cmlimit': 500, 'format': 'json'})
        r = urllib.request.Request('https://prts.wiki/api.php?' + q, headers={'User-Agent': 'ArknightsPlanner/1.0'})
        got = {re.sub(r'20\d\d$', '', x['title']) for x in json.load(urllib.request.urlopen(r, timeout=30))['query']['categorymembers']}
        return known | got
    except Exception as e:
        print('collab fallback', e); return known
COLLAB = collab_names()

if ids == ['all']:
    # 全部 SideStory（不含复刻），按开始时间排
    ids = [v['id'] for v in sorted((v for v in info.values() if is_ss(v) and '复刻' not in v['name'] and 'sre' not in v['id']
                                                 and not re.search(r'autochess|sandbox', v['id'])), key=lambda v: v['startTime'])]
if not ids:
    side = [v for v in info.values() if v.get('displayType') == 'SIDESTORY' and v.get('hasStage')]
    ids = [max(side, key=lambda v: v['startTime'])['id']]

LEVELS = 'https://raw.githubusercontent.com/Kengxxiao/ArknightsGameData/master/zh_CN/gamedata/levels/'
def level_enemies(level_id):
    # 关卡文件里的 enemyDbRefs：这一关出现的全部敌人 id
    path = os.path.join(SRC, 'levels', level_id.lower() + '.json')
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try: open(path, 'wb').write(urllib.request.urlopen(LEVELS + level_id.lower() + '.json', timeout=60).read())
        except Exception as e: print('level miss', level_id, e); return []
    try: return [r['id'] for r in json.load(open(path, encoding='utf8')).get('enemyDbRefs', []) if r.get('id')]
    except Exception:
        # 文件半截/为空（上次下载中断）：删掉重取一次
        os.remove(path)
        return level_enemies(level_id) if not getattr(level_enemies, '_retry', False) and not setattr(level_enemies, '_retry', True) else []

IMM = {'stunImmune': '眩晕', 'silenceImmune': '沉默', 'sleepImmune': '睡眠', 'frozenImmune': '冻结', 'levitateImmune': '浮空', 'disarmedCombatImmune': '缴械',
       'fearedImmune': '恐惧', 'palsyImmune': '麻痹', 'attractImmune': '吸引', 'teleportImmune': '传送', 'groundBoundImmune': '禁锢', 'isolateImmune': '孤立'}
DMG = {'PHYSIC': '物理', 'MAGIC': '法术', 'HEAL': '治疗', 'NO_DAMAGE': '无伤害'}
def enemy_info(eid):
    h = (HB or {}).get('enemyData', {}).get(eid)
    d = next((x for x in (DB or {}).get('enemies', []) if x['Key'] == eid), None)
    if not h or not d: return None
    ed = d['Value'][0]['enemyData']
    a = ed['attributes']
    def v(k):
        x = a.get(k) or {}
        return x.get('m_value') if x.get('m_defined') else None
    imm = [n for k, n in IMM.items() if v(k)]
    abil = [re.sub(r'<[^>]*>', '', x['text']) for x in (h.get('abilityList') or [])]
    return {'id': eid, 'name': h['name'], 'index': h['enemyIndex'], 'level': h['enemyLevel'], 'desc': (h.get('description') or '').replace('\r', '').strip(),
            'dmg': [DMG.get(x, x) for x in (h.get('damageType') or [])], 'atkType': h.get('attackType') or '',
            'motion': (ed.get('motion') or {}).get('m_value'), 'abilities': abil, 'imm': imm,
            'hp': v('maxHp'), 'atk': v('atk'), 'def': v('def'), 'mr': v('magicResistance'), 'mov': v('moveSpeed'), 'bat': v('baseAttackTime'),
            'hpr': v('hpRecoveryPerSec'), 'mass': v('massLevel'), 'taunt': v('tauntLevel'), 'epd': v('epDamageResistance'), 'epr': v('epResistance'),
            'range': (ed.get('rangeRadius') or {}).get('m_value'), 'life': (ed.get('lifePointReduce') or {}).get('m_value')}

OCC = {'ALWAYS': '固定', 'ALMOST': '必定', 'USUAL': '大概率', 'OFTEN': '概率', 'SOMETIMES': '小概率'}
def clean(t):
    t = (t or '').replace('\\n', '\n')
    return re.sub(r'<[^>]*>', '', t).strip()

# 关卡文件先并发取下来（SideStory 全量有 700 多个，逐个取太慢）
def _prefetch():
    from concurrent.futures import ThreadPoolExecutor
    zs = {z for z, a in A['zoneToActivity'].items() if a in {v['id'] for v in info.values() if is_ss(v)}}
    lids = sorted({s['levelId'] for s in S['stages'].values() if s.get('zoneId') in zs and s.get('levelId')})
    with ThreadPoolExecutor(16) as ex: list(ex.map(level_enemies, lids))
if HB and DB and len(ids) > 3: _prefetch()

out = {}
for aid in ids:
    b = info[aid]
    tokens = {k: v for k, v in (A['activityItems'].get(aid) or {}).items()} if isinstance(A['activityItems'].get(aid), dict) else {}
    zones = []
    # 复刻活动不单独展示，但原版活动的关卡区域在表里常被改挂到复刻的 id 下：把同名复刻的区域一并算给原版
    def base_name(n): return n.replace('·复刻', '').replace(' 复刻', '').replace('复刻', '').strip()
    owners = {aid} | {v['id'] for v in info.values() if is_ss(v) and v['id'] != aid and base_name(v['name']) == b['name']}
    for zid, act in A['zoneToActivity'].items():
        if act not in owners: continue
        z = Z['zones'].get(zid, {})
        stages = []
        for sid, s in S['stages'].items():
            if s.get('zoneId') != zid: continue
            drops = []
            for r in (s.get('stageDropInfo') or {}).get('displayDetailRewards') or []:
                it = I.get(r['id'], {})
                drops.append({'id': r['id'], 'name': it.get('name', r['id']), 'icon': it.get('iconId'), 'type': r['type'],
                              'occ': '三星获得' if r.get('dropType') in ('COMPLETE', 'FIRST') else OCC.get(r.get('occPercent'), ''), 'first': False})
            unlock = [u['stageId'] for u in (s.get('unlockCondition') or [])]
            stages.append({'id': sid, 'code': s.get('code') or '', 'name': s.get('name') or '', 'ap': s['apCost'], 'danger': s.get('dangerLevel'),
                           'desc': clean(s.get('description')), 'drops': drops, 'exp': s.get('expGain'), 'favor': s.get('passFavor'),
                           'story': s['apCost'] == 0 and not drops, 'unlock': unlock, 'practice': s.get('canPractice'),
                           'diff': s.get('difficulty'), 'idx': s.get('stageId')})
        # 突袭（id 带 #f#，难度 FOUR_STAR）并进同编号的普通关，不单独成行
        raids = {s['id'].split('#')[0]: s for s in stages if '#f#' in s['id']}
        stages = [s for s in stages if '#f#' not in s['id']]
        for s in stages:
            r = raids.get(s['id'])
            if r: s['raid'] = {'ap': r['ap'], 'drops': r['drops'], 'exp': r['exp'], 'favor': r['favor']}
        order = {s['id']: i for i, s in enumerate(stages)}
        # 按解锁链排：每关接在它的前置之后
        chain, left = [], list(stages)
        done = set()
        while left:
            for s in list(left):
                if not s['unlock'] or all(u in done or u not in order for u in s['unlock']):
                    chain.append(s); done.add(s['id']); left.remove(s); break
            else:
                chain += left; break
        for s in chain: s.pop('idx', None)
        zones.append({'id': zid, 'idx': z.get('zoneIndex', 0), 'name': z.get('zoneNameSecond') or z.get('zoneNameFirst') or '', 'stages': chain})
    zones.sort(key=lambda z: z['idx'])
    if not any(st for z in zones for st in z['stages']): continue  # 没有关卡的（尖灭测试作战、雪山降临等）不收
    toks = [{'id': k, 'name': I[k]['name']} for k in I if k.startswith(aid + '_token')]
    key = aid.replace('act', '').replace('side', '')
    mine = [m for m in MED if ('_%sside_' % key) in m['medalId'] and not m.get('isHidden')]
    base_of = {m['advancedMedal']: m for m in mine if m.get('advancedMedal')}  # 镀层版 -> 普通版
    medals = []
    for m in mine:
        if m.get('advancedMedal'): continue  # 有镀层版的，只展示镀层版
        pb = base_of.get(m['medalId'])
        desc = (m.get('description') or (pb or {}).get('description') or '').strip()
        if not desc: continue
        get = re.sub(r'[\[\]]', '', m.get('getMethod') or (pb or {}).get('getMethod') or '')
        medals.append({'id': m['medalId'], 'name': m['medalName'], 'tier': m['rarity'], 'get': get, 'desc': desc, 'plated': pb is not None})
    enemies = {}
    if HB and DB:
        for z in zones:
            for st in z['stages']:
                lid = S['stages'][st['id']].get('levelId')
                for eid in (level_enemies(lid) if lid else []):
                    if eid not in enemies:
                        ei = enemy_info(eid)
                        if ei: enemies[eid] = ei
                    # 强化版（_2）常只出现在突袭关里，一并带上
                    for alt in (eid + '_2', eid.rsplit('_2', 1)[0] if eid.endswith('_2') else None):
                        if alt and alt not in enemies:
                            ei = enemy_info(alt)
                            if ei: enemies[alt] = ei
    reruns = sorted(({'id': v['id'], 'name': v['name'], 'start': v['startTime'], 'end': v['endTime'], 'rewardEnd': v.get('rewardEndTime')}
                     for v in info.values() if v['id'] in owners and v['id'] != aid), key=lambda r: r['start'])
    out[aid] = {'reruns': reruns, 'enemies': sorted(enemies.values(), key=lambda e: e['index']), 'medals': medals, 'id': aid, 'name': b['name'], 'collab': b['name'] in COLLAB, 'type': 'SideStory' if is_ss(b) else {'SIDESTORY': 'SideStory', 'BRANCHLINE': '故事集', 'MINISTORY': '故事集'}.get(b.get('displayType'), b.get('displayType')),
                'start': b['startTime'], 'end': b['endTime'], 'rewardEnd': b.get('rewardEndTime'), 'zones': zones, 'tokens': toks}
os.makedirs(OUT, exist_ok=True)
json.dump(out, open(os.path.join(OUT, 'events.json'), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print('events', list(out), sum(len(z['stages']) for e in out.values() for z in e['zones']), 'stages')
