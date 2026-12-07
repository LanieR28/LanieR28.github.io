#!/usr/bin/env python3
"""关卡活动数据：从 activity_table / stage_table / zone_table / item_table 生成 events.json。
用法：python3 build_events.py <原始表目录> <输出目录> [活动 id ...]（不给 id 就取最近开始的一个带关卡的 SideStory）"""
import json, os, re, sys

SRC, OUT = sys.argv[1], sys.argv[2]
def load(n): return json.load(open(os.path.join(SRC, n + '.json'), encoding='utf8'))
A, S, Z, I = load('activity_table'), load('stage_table'), load('zone_table'), load('item_table')['items']
MED = load('medal_table')['medalList'] if os.path.exists(os.path.join(SRC, 'medal_table.json')) else []
info = A['basicInfo']
ids = sys.argv[3:]
if not ids:
    side = [v for v in info.values() if v.get('displayType') == 'SIDESTORY' and v.get('hasStage')]
    ids = [max(side, key=lambda v: v['startTime'])['id']]

OCC = {'ALWAYS': '固定', 'ALMOST': '必定', 'USUAL': '大概率', 'OFTEN': '概率', 'SOMETIMES': '小概率'}
def clean(t):
    t = (t or '').replace('\\n', '\n')
    return re.sub(r'<[^>]*>', '', t).strip()

out = {}
for aid in ids:
    b = info[aid]
    tokens = {k: v for k, v in (A['activityItems'].get(aid) or {}).items()} if isinstance(A['activityItems'].get(aid), dict) else {}
    zones = []
    for zid, act in A['zoneToActivity'].items():
        if act != aid: continue
        z = Z['zones'].get(zid, {})
        stages = []
        for sid, s in S['stages'].items():
            if s.get('zoneId') != zid: continue
            drops = []
            for r in (s.get('stageDropInfo') or {}).get('displayDetailRewards') or []:
                if r['type'] == 'DIAMOND': continue
                it = I.get(r['id'], {})
                drops.append({'id': r['id'], 'name': it.get('name', r['id']), 'icon': it.get('iconId'), 'type': r['type'],
                              'occ': '三星获得' if r.get('dropType') in ('COMPLETE', 'FIRST') else OCC.get(r.get('occPercent'), ''), 'first': False})
            unlock = [u['stageId'] for u in (s.get('unlockCondition') or [])]
            stages.append({'id': sid, 'code': s['code'], 'name': s['name'], 'ap': s['apCost'], 'danger': s.get('dangerLevel'),
                           'desc': clean(s.get('description')), 'drops': drops, 'exp': s.get('expGain'), 'favor': s.get('passFavor'),
                           'story': s['apCost'] == 0 and not drops, 'unlock': unlock, 'practice': s.get('canPractice'),
                           'diff': s.get('difficulty'), 'idx': s.get('stageId')})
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
    toks = [{'id': k, 'name': I[k]['name']} for k in I if k.startswith(aid + '_token')]
    key = aid.replace('act', '').replace('side', '')
    medals = [{'id': m['medalId'], 'name': m['medalName'], 'tier': m['rarity'], 'get': re.sub(r'[\[\]]', '', m.get('getMethod') or ''), 'desc': (m.get('description') or '').strip()}
              for m in MED if ('_%sside_' % key) in m['medalId'] and 'D' not in str(m['rarity']) and not m.get('isHidden') and m.get('description')]
    out[aid] = {'medals': medals, 'id': aid, 'name': b['name'], 'type': {'SIDESTORY': 'SideStory', 'BRANCHLINE': '故事集', 'MINISTORY': '故事集'}.get(b.get('displayType'), b.get('displayType')),
                'start': b['startTime'], 'end': b['endTime'], 'rewardEnd': b.get('rewardEndTime'), 'zones': zones, 'tokens': toks}
os.makedirs(OUT, exist_ok=True)
json.dump(out, open(os.path.join(OUT, 'events.json'), 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print('events', list(out), sum(len(z['stages']) for e in out.values() for z in e['zones']), 'stages')
