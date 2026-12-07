#!/usr/bin/env python3
"""干员图鉴数据生成：把 ArknightsGameData（官方游戏数据的公开整理）里分散的表合成每个干员一个 JSON。
用法：python3 tools/build_codex.py <原始表目录> <输出目录>
原始表：character_table skill_table uniequip_table battle_equip_table handbook_info_table charword_table
        skin_table building_data item_table range_table handbook_team_table
输出：codex_index.json（列表与筛选用）、codex_items.json、codex_ranges.json、op_<id>.json（每个干员的全部信息）
"""
import json, re, sys, os

SRC = sys.argv[1]; OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)
def load(n): return json.load(open(os.path.join(SRC, n + '.json'), encoding='utf8'))

C = load('character_table'); SK = load('skill_table'); UE = load('uniequip_table'); BE = load('battle_equip_table')
HB = load('handbook_info_table'); CW = load('charword_table'); SKIN = load('skin_table'); BD = load('building_data')
IT = load('item_table'); RG = load('range_table'); TEAM = load('handbook_team_table')
PATCH = load('char_patch_table')
LANGW = {}
for _k, _f in (('JP', 'charword_ja_JP'), ('KR', 'charword_ko_KR'), ('EN', 'charword_en_US')):
    if os.path.exists(os.path.join(SRC, _f + '.json')): LANGW[_k] = load(_f)['charWords']
# 阿米娅的近卫、医疗形态在补丁表里，是独立的干员条目（PRTS 干员一览也分开计数）
FORM_NAME = {'char_1001_amiya2': '阿米娅(近卫)', 'char_1037_amiya3': '阿米娅(医疗)'}
FORM_BASE = {'char_1001_amiya2': 'char_002_amiya', 'char_1037_amiya3': 'char_002_amiya'}
for k, v in PATCH['patchChars'].items():
    v = dict(v); v['name'] = FORM_NAME.get(k, v['name']); C[k] = v

PROF = {'PIONEER': '先锋', 'WARRIOR': '近卫', 'TANK': '重装', 'SNIPER': '狙击', 'CASTER': '术师', 'MEDIC': '医疗', 'SUPPORT': '辅助', 'SPECIAL': '特种'}
POS = {'MELEE': '近战位', 'RANGED': '远程位', 'ALL': '近战位/远程位', 'NONE': ''}
SUBNAME = {k: v['subProfessionName'] for k, v in UE['subProfDict'].items()}
PHASE = lambda p: {'PHASE_0': 0, 'PHASE_1': 1, 'PHASE_2': 2, 'PHASE_3': 3}.get(p, 0)
def tier(r): return int(r.split('_')[1]) if isinstance(r, str) else int(r) + 1
ATTR = {'max_hp': '生命上限', 'atk': '攻击', 'def': '防御', 'magic_resistance': '法术抗性', 'cost': '部署费用', 'respawn_time': '再部署时间',
        'attack_speed': '攻击速度', 'block_cnt': '阻挡数', 'move_speed': '移动速度', 'base_attack_time': '攻击间隔', 'hp_recovery_per_sec': '生命恢复', 'sp_recovery_per_sec': '技力恢复'}

# ---------- 文本处理 ----------
def fmt_num(v, f):
    if f is None: 
        return str(int(v)) if float(v).is_integer() else str(v)
    pct = f.endswith('%'); core = f[:-1] if pct else f
    dec = len(core.split('.')[1]) if '.' in core else 0
    x = v * 100 if pct else v
    s = f"{x:.{dec}f}"
    return s + ('%' if pct else '')

def fill(text, bb):
    """把 {key:0%} 之类占位符换成数值；<@xx>高亮</> 变成 ⟦高亮⟧；其他标签去掉"""
    if not text: return ''
    d = {}
    for b in (bb or []):
        k = b['key'].lower(); d[k] = b['value']
    def rep(m):
        neg, key, f = m.group(1), m.group(2).lower(), m.group(3)
        if key not in d: return m.group(0)
        v = d[key]; v = -v if neg else v
        return fmt_num(v, f)
    text = re.sub(r'\{(-?)([^{}:]+?)(?::([^{}]+))?\}', rep, text)
    out = []; stack = []; i = 0
    while i < len(text):
        if text.startswith('</>', i):
            if stack and stack.pop(): out.append('⟧')
            i += 3; continue
        m = re.match(r'<([@$])([^>]*)>', text[i:])
        if m:
            hl = m.group(1) == '@'
            stack.append(hl)
            if hl: out.append('⟦')
            i += m.end(); continue
        out.append(text[i]); i += 1
    s = ''.join(out)
    s = re.sub(r'<[^>]+>', '', s)
    return s.replace('\\n', '\n').replace('\r\n', '\n')

def items(lst): return [{'id': x['id'], 'n': x['count']} for x in (lst or []) if x.get('type') in ('MATERIAL', 'CARD_EXP', 'GOLD', None) or True]
KF = {'maxHp': 'hp', 'atk': 'atk', 'def': 'def', 'magicResistance': 'mr', 'cost': 'cost', 'blockCnt': 'blk', 'moveSpeed': 'mov', 'attackSpeed': 'as',
      'baseAttackTime': 'bat', 'respawnTime': 'resp', 'hpRecoveryPerSec': 'hpr', 'spRecoveryPerSec': 'spr', 'maxDeployCount': 'dep', 'tauntLevel': 'taunt', 'massLevel': 'mass'}
IMM = {'stunImmune': '眩晕', 'silenceImmune': '沉默', 'sleepImmune': '沉睡', 'frozenImmune': '冻结', 'levitateImmune': '浮空', 'disarmedCombatImmune': '战斗解除',
       'fearedImmune': '恐惧', 'palsyImmune': '麻痹', 'attractImmune': '诱导', 'teleportImmune': '传送', 'groundBoundImmune': '禁锢', 'isolateImmune': '孤立'}
def token_info(tid):
    t = C[tid]
    phases = []
    for p in t['phases']:
        kfs = []
        for k in p['attributesKeyFrames']:
            dd = k['data']
            o = {'lv': k['level']}
            for src, dst in KF.items():
                if src in dd: o[dst] = dd[src]
            imm = [IMM[x] for x in IMM if dd.get(x)]
            if imm: o['imm'] = imm
            kfs.append(o)
        phases.append({'range': p.get('rangeId'), 'maxLevel': p['maxLevel'], 'kf': kfs,
                       'max': {k: p['attributesKeyFrames'][-1]['data'][k] for k in ('maxHp', 'atk', 'def', 'magicResistance')}})
    tr = t.get('trait')
    trait = [{'e': PHASE(x['unlockCondition']['phase']), 'lv': x['unlockCondition']['level'],
              'text': fill(x.get('overrideDescripton') or x.get('additionalDescription') or t.get('description') or '', x.get('blackboard'))} for x in (tr['candidates'] if tr else [])]
    tal = []
    for tt in t.get('talents') or []:
        cands = [{'e': PHASE(x['unlockCondition']['phase']), 'lv': x['unlockCondition']['level'], 'name': x.get('name'), 'text': fill(x.get('description'), x.get('blackboard'))}
                 for x in tt['candidates'] or [] if not x.get('isHideTalent') and x.get('description')]
        if cands: tal.append(cands)
    sks = []; seen = set()
    for s_ in t.get('skills') or []:
        sid = s_.get('skillId')
        if not sid or sid in seen or sid not in SK or sid == 'skcom_withdraw': continue
        seen.add(sid); st = SK[sid]
        lv = []
        for L in st['levels']:
            sp = L.get('spData') or {}
            lv.append({'desc': fill(L.get('description'), L.get('blackboard')), 'range': L.get('rangeId'), 'type': L.get('skillType'),
                       'spType': (str(sp['spType']) if sp.get('spType') is not None else None), 'cost': sp.get('spCost'), 'init': sp.get('initSp'), 'dur': L.get('duration'), 'name': L.get('name')})
        if any(x['name'] == st['levels'][0]['name'] and x['levels'][-1]['desc'] == lv[-1]['desc'] for x in sks): continue   # 同名同效果的不重复列
        sks.append({'id': sid, 'name': st['levels'][0]['name'], 'icon': st.get('iconId') or sid, 'levels': lv})
    return {'id': tid, 'name': t['name'], 'en': t.get('appellation'), 'desc': fill(t.get('description'), None), 'pos': POS.get(t.get('position'), ''),
            'kind': '装置' if tid.startswith('trap_') else '召唤物', 'trait': trait, 'talents': tal, 'skills': sks, 'phases': phases}

used_items = set(); used_ranges = set()
def costs(lst):
    out = []
    for x in lst or []:
        used_items.add(x['id']); out.append({'id': x['id'], 'n': x['count']})
    return out

# ---------- 势力 ----------
def power_name(pid):
    if not pid: return None
    t = TEAM.get(pid)
    return t['powerName'] if t else pid

# ---------- 干员 ----------
ids = [k for k, v in C.items() if k.startswith('char_') and v.get('profession') in PROF and not v.get('isNotObtainable')]
ids.sort(key=lambda k: C[k].get('sortIndex', 0))
ids += [k for k in FORM_NAME if k not in ids]
skin_by_char = {}
for sid, s in SKIN['charSkins'].items():
    skin_by_char.setdefault(s['charId'], []).append(s)

def parse_basic(story):
    d = {}
    for m in re.finditer(r'【([^】]+)】([^\n【]*)', story or ''):
        d[m.group(1)] = m.group(2).strip()
    return d

def voice_unlock(w):
    t = w.get('unlockType'); ps = w.get('unlockParam') or []
    ints = [x.get('valueInt') for x in ps if isinstance(x, dict)]
    if t == 'FAVOR' and ints: return '信赖 %d%%' % ints[-1]
    if t == 'AWAKE' and ints: return '精英%d' % ints[0]
    if t == 'FAVOR_AND_AWAKE': return ''
    return ''

index = []
for cid in ids:
    c = C[cid]
    rar = tier(c['rarity'])
    hb = HB['handbookDict'].get(cid) or HB['handbookDict'].get(FORM_BASE.get(cid, ''), {})
    stories = hb.get('storyTextAudio') or []
    basic = parse_basic(stories[0]['stories'][0]['storyText']) if stories else {}
    vl = (CW['voiceLangDict'].get(cid) or CW['voiceLangDict'].get(FORM_BASE.get(cid, '')) or {}).get('dict', {})
    cv = {k: v.get('cvName') for k, v in vl.items()}
    wk = {k: (v.get('wordkey') or '').lower() for k, v in vl.items() if k not in ('CN_MANDARIN', 'JP', 'KR', 'EN', 'LINKAGE')}
    skins = skin_by_char.get(cid, []) or [x for x in skin_by_char.get(FORM_BASE.get(cid, ''), []) if x['skinId'].startswith(cid)]
    artists = sorted({a for s in skins for a in (s['displaySkin'].get('drawerList') or []) if a})
    nation = power_name(c.get('nationId')); group = power_name(c.get('groupId')); team = power_name(c.get('teamId'))
    index.append({
        'id': cid, 'name': c['name'], 'en': c.get('appellation'), 'rarity': rar, 'prof': c['profession'], 'sub': c['subProfessionId'], 'subName': SUBNAME.get(c['subProfessionId']),
        'pos': POS.get(c.get('position'), ''), 'tags': c.get('tagList') or [], 'nation': nation, 'group': group, 'team': team,
        'no': c.get('displayNumber'), 'obtain': c.get('itemObtainApproach'), 'gender': basic.get('性别'), 'race': basic.get('种族'), 'birthplace': basic.get('出身地'),
        'birthday': basic.get('生日'), 'cv': cv.get('CN_MANDARIN') or cv.get('JP') or [], 'artists': artists, 'sort': c.get('sortIndex'),
        'trait': '',
    })

    # ---- 详情 ----
    d = {'id': cid, 'name': c['name'], 'en': c.get('appellation'), 'rarity': rar, 'prof': c['profession'], 'profName': PROF[c['profession']], 'sub': c['subProfessionId'], 'subName': SUBNAME.get(c['subProfessionId']),
         'pos': POS.get(c.get('position'), ''), 'tags': c.get('tagList') or [], 'nation': nation, 'group': group, 'team': team, 'no': c.get('displayNumber'),
         'usage': c.get('itemUsage'), 'quote': c.get('itemDesc'), 'obtain': c.get('itemObtainApproach'), 'maxPot': c.get('maxPotentialLevel'), 'basic': basic}
    # 特性
    tr = c.get('trait')
    if tr:
        d['trait'] = [{'e': PHASE(x['unlockCondition']['phase']), 'lv': x['unlockCondition']['level'], 'pot': x['requiredPotentialRank'],
                       'text': fill(x.get('overrideDescripton') or x.get('additionalDescription') or c.get('description') or '', x.get('blackboard'))} for x in tr['candidates']]
    else:
        d['trait'] = [{'e': 0, 'lv': 1, 'pot': 0, 'text': fill(c.get('description'), None)}]
    # 阶段属性
    ph = []
    for p in c['phases']:
        kf = p['attributesKeyFrames']
        used_ranges.add(p.get('rangeId'))
        ph.append({'maxLevel': p['maxLevel'], 'range': p.get('rangeId'), 'min': kf[0]['data'], 'max': kf[-1]['data'], 'cost': costs(p.get('evolveCost'))})
    d['phases'] = ph
    # 属性只保留需要的字段
    keep = ['maxHp', 'atk', 'def', 'magicResistance', 'cost', 'blockCnt', 'moveSpeed', 'attackSpeed', 'baseAttackTime', 'respawnTime', 'hpRecoveryPerSec', 'spRecoveryPerSec']
    for p in ph:
        p['min'] = {k: p['min'][k] for k in keep}; p['max'] = {k: p['max'][k] for k in keep}
    fk = c.get('favorKeyFrames') or []
    d['favor'] = {k: v for k, v in (fk[-1]['data'].items() if fk else []) if k in ('maxHp', 'atk', 'def', 'magicResistance') and v}
    # 天赋
    tal = []
    for t in c.get('talents') or []:
        cands = []
        for x in t['candidates'] or []:
            if x.get('isHideTalent'): continue
            cands.append({'e': PHASE(x['unlockCondition']['phase']), 'lv': x['unlockCondition']['level'], 'pot': x['requiredPotentialRank'], 'name': x.get('name'),
                          'text': fill(x.get('description'), x.get('blackboard'))})
        if cands: tal.append(cands)
    d['talents'] = tal
    d['potentials'] = [fill(p.get('description'), None) for p in c.get('potentialRanks') or []]
    # 每一级潜能带来的数值变化（部署费用、再部署、攻击、防御、生命、法抗、攻速）；第 i 项对应潜能 i+2
    d['potMods'] = [[{'t': m['attributeType'], 'v': m['value']} for m in (((p.get('buff') or {}).get('attributes') or {}).get('attributeModifiers') or []) if m.get('formulaItem') == 'ADDITION']
                    for p in c.get('potentialRanks') or []]
    # 信物
    pot = {}
    for key in ('potentialItemId', 'classicPotentialItemId', 'activityPotentialItemId'):
        iid = c.get(key)
        if iid and iid in IT['items']:
            used_items.add(iid); pot[key] = iid
    d['tokenItems'] = pot
    # 技能
    sk = []
    allcost = c.get('allSkillLvlup') or []
    d['skillLvCost'] = [{'e': PHASE(x['unlockCond']['phase']), 'lv': x['unlockCond']['level'], 'cost': costs(x['lvlUpCost'])} for x in allcost]
    for s in c.get('skills') or []:
        sid = s['skillId']
        if not sid or sid not in SK: continue
        t = SK[sid]; lv = []
        for L in t['levels']:
            sp = L.get('spData') or {}
            used_ranges.add(L.get('rangeId'))
            lv.append({'desc': fill(L.get('description'), L.get('blackboard')), 'range': L.get('rangeId'), 'type': L.get('skillType'), 'spType': (str(sp['spType']) if sp.get('spType') is not None else None),
                       'cost': sp.get('spCost'), 'init': sp.get('initSp'), 'dur': L.get('duration'), 'name': L.get('name')})
        sk.append({'id': sid, 'name': t['levels'][0]['name'], 'icon': t.get('iconId') or sid, 'e': PHASE((s.get('unlockCond') or {}).get('phase')),
                   'mastery': [{'time': m['lvlUpTime'], 'cost': costs(m['levelUpCost'])} for m in s.get('levelUpCostCond') or []], 'levels': lv})
    d['skills'] = sk
    # 模组
    mods = []
    for eid in UE['charEquip'].get(cid, []):
        e = UE['equipDict'].get(eid)
        if not e: continue
        be = BE.get(eid) or {}
        phs = []
        for p in be.get('phases', []):
            parts = []
            for part in p.get('parts', []):
                tg = part['target']
                if tg == 'TRAIT':
                    cs = (part.get('overrideTraitDataBundle') or {}).get('candidates') or []
                    if cs:
                        x = cs[-1]; parts.append({'t': '特性', 'text': fill(x.get('overrideDescripton') or x.get('additionalDescription'), x.get('blackboard')), 'additional': bool(x.get('additionalDescription') and not x.get('overrideDescripton'))})
                elif tg in ('TALENT', 'TALENT_DATA_ONLY'):
                    cs = (part.get('addOrOverrideTalentDataBundle') or {}).get('candidates') or []
                    shown = [x for x in cs if not x.get('isHideTalent') and (x.get('upgradeDescription') or x.get('description')) and x.get('talentIndex', -1) >= 0]
                    if shown:
                        x = shown[-1]
                        txt = x.get('upgradeDescription') or x.get('description')
                        parts.append({'t': '天赋', 'name': x.get('name'), 'text': fill(txt, x.get('blackboard')),
                                      'cands': [{'idx': y['talentIndex'], 'pot': y['requiredPotentialRank'], 'name': y.get('name'),
                                                 'text': fill(y.get('upgradeDescription') or y.get('description'), y.get('blackboard'))} for y in shown]})
                elif tg == 'DISPLAY' and False: pass
            attrs = []
            for b in p.get('attributeBlackboard') or []:
                lab = ATTR.get(b['key'], b['key']); v = b['value']
                attrs.append({'k': lab, 'v': (f"+{fmt_num(v, None)}" if v >= 0 else fmt_num(v, None)), 'key': b['key'], 'num': v})
            phs.append({'lv': p['equipLevel'], 'attrs': attrs, 'parts': parts})
        ic = e.get('itemCost')
        cost = {}
        if isinstance(ic, dict):
            for k, v in ic.items(): cost[k] = costs(v)
        mods.append({'id': eid, 'name': e['uniEquipName'], 'icon': e.get('uniEquipIcon'), 'type': e.get('typeIcon'), 'type1': e.get('typeName1'), 'type2': e.get('typeName2'),
                     'story': e.get('uniEquipDesc'), 'unlock': {'e': PHASE(e.get('unlockEvolvePhase')), 'lv': e.get('unlockLevel'), 'favor': e.get('unlockFavors')},
                     'missions': [fill((UE['missionList'].get(m) or {}).get('desc'), None) for m in e.get('missionList') or []],
                     'phases': phs, 'cost': cost})
    d['modules'] = mods
    # 后勤
    bld = []
    bc = BD['chars'].get(cid)
    if bc:
        for slot in bc['buffChar']:
            for bdn in slot['buffData']:
                b = BD['buffs'].get(bdn['buffId'])
                if not b: continue
                bld.append({'name': b['buffName'], 'desc': fill(b['description'], None), 'room': b.get('roomType'), 'color': b.get('buffColor'), 'text': b.get('textColor'),
                            'icon': b.get('skillIcon'), 'e': PHASE(bdn['cond']['phase']), 'lv': bdn['cond']['level']})
    d['building'] = bld
    # 时装
    sl = []
    nondef = sorted([x for x in skins if '@' in x['skinId']], key=lambda x: (x['displaySkin'].get('getTime') or 0, x['displaySkin'].get('sortId') or 0))
    num = {x['skinId']: i + 1 for i, x in enumerate(nondef)}      # PRTS 立绘_<名>_skinN 的 N 按上架时间排
    for s in sorted(skins, key=lambda x: (('@' in x['skinId']), x['displaySkin'].get('getTime') or 0)):
        ds = s['displaySkin']
        sl.append({'n': num.get(s['skinId']), 'dyn': bool(s.get('dynIllustId') or s.get('dynPortraitId')),'id': s['skinId'], 'name': ds.get('skinName'), 'drawer': ds.get('drawerList'), 'group': ds.get('skinGroupName'), 'desc': ds.get('dialog'), 'usage': ds.get('usage'),
                   'desc2': ds.get('description'), 'get': ds.get('obtainApproach'), 'model': ds.get('modelName')})
    d['skins'] = sl
    # 档案
    h = []
    for s in stories:
        for st in s['stories']:
            h.append({'title': s['storyTitle'], 'text': st['storyText'], 'unlock': (st['unLockType'] + ' ' + str(st['unLockParam'])) if st['unLockType'] != 'DIRECT' else ''})
    d['handbook'] = h
    d['avg'] = [{'name': a['storySetName'], 'intro': [x['storyIntro'] for x in a['avgList']]} for a in hb.get('handbookAvgList') or []]
    # 语音
    lines = []
    for k, w in CW['charWords'].items():
        if k.startswith(cid + '_') and k[len(cid) + 1:len(cid) + 4] in ('CN_', 'JP_') or (k.startswith(cid + '_') and w.get('voiceId')):
            tr = {}
            for lk, tab in LANGW.items():
                o = tab.get(k)
                if o and o.get('voiceText'): tr[lk] = {'t': o.get('voiceTitle'), 'x': o['voiceText']}
            lines.append({'title': w['voiceTitle'], 'text': w['voiceText'], 'place': w.get('placeType'), 'idx': w['voiceIndex'], 'unlock': voice_unlock(w), 'asset': w.get('voiceAsset'), 'tr': tr})
    lines.sort(key=lambda x: x['idx'])
    d['voice'] = {'cv': {k: v for k, v in cv.items() if k != 'LINKAGE'}, 'wk': wk, 'lines': lines}
    # 召唤物 / 衍生单位：展示表 + 技能覆盖的召唤物 + 技能数值里引用的召唤物 / 装置
    tids = [x for x in (c.get('displayTokenDict') or {}) if x in C]
    def add_tid(x):
        if x and isinstance(x, str) and x in C and x not in tids and (x.startswith('token_') or x.startswith('trap_')): tids.append(x)
    for s_ in c.get('skills') or []:
        add_tid(s_.get('overrideTokenKey'))
        sid_ = s_.get('skillId')
        if sid_ in SK:
            for L_ in SK[sid_]['levels'][-1:]:
                for b_ in L_.get('blackboard') or []: add_tid(b_.get('valueStr'))
    for t_ in c.get('talents') or []:
        for x_ in t_['candidates'] or []: add_tid(x_.get('tokenKey'))
    toks = [token_info(tid) for tid in tids]
    for t_ in toks:
        for p_ in t_['phases']: used_ranges.add(p_.get('range'))
        for s_ in t_['skills']:
            for L_ in s_['levels']: used_ranges.add(L_.get('range'))
    d['tokens'] = toks
    index[-1]['trait'] = d['trait'][-1]['text']
    json.dump(d, open(os.path.join(OUT, f'op_{cid}.json'), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))

# 通用
used_items.add('4001'); used_items.add('4002'); used_items.add('5001')
items_out = {}
for iid in used_items:
    it = IT['items'].get(iid) or IT['expItems'].get(iid)
    if it: items_out[iid] = {'n': it['name'], 'i': it.get('iconId'), 'r': tier(it['rarity']), 's': it.get('sortId'), 'd': it.get('description'), 'u': it.get('usage'), 'o': it.get('obtainApproach')}
json.dump(items_out, open(os.path.join(OUT, 'codex_items.json'), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
rg = {k: [[g['row'], g['col']] for g in RG[k]['grids']] for k in used_ranges if k in RG}
json.dump(rg, open(os.path.join(OUT, 'codex_ranges.json'), 'w', encoding='utf8'), separators=(',', ':'))
json.dump(index, open(os.path.join(OUT, 'codex_index.json'), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print(len(index), 'operators;', len(items_out), 'items;', len(rg), 'ranges')
