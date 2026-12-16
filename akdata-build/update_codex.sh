#!/bin/bash
# 从 ArknightsGameData 拉最新表，重新生成图鉴数据（含清单）。
# 用法：update_codex.sh [输出目录]；不给输出目录就覆盖进 App 的 Data/codex。GitHub Actions 里也用这个脚本。
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
W=${TMPDIR:-/tmp}/cdx_raw; O=${TMPDIR:-/tmp}/cdx_gen; DEST="${1:-$HERE/../akdata}"
mkdir -p "$W" "$O" "$DEST"
B=https://raw.githubusercontent.com/Kengxxiao/ArknightsGameData/master/zh_CN/gamedata/excel
for n in character_table skill_table uniequip_table battle_equip_table handbook_info_table charword_table skin_table building_data item_table range_table handbook_team_table char_patch_table activity_table stage_table zone_table medal_table enemy_handbook_table; do curl -sfL --retry 3 -o "$W/$n.json" "$B/$n.json"; done
curl -sfL --retry 3 -o "$W/enemy_database.json" "https://raw.githubusercontent.com/Kengxxiao/ArknightsGameData/master/zh_CN/gamedata/levels/enemydata/enemy_database.json"
Y=https://raw.githubusercontent.com/Kengxxiao/ArknightsGameData_YoStar/main
for p in ja_JP:charword_ja_JP ko_KR:charword_ko_KR en_US:charword_en_US; do curl -sfL --retry 3 -o "$W/${p#*:}.json" "$Y/${p%%:*}/gamedata/excel/charword_table.json"; done
python3 -I "$HERE/build_codex.py" "$W" "$O"
python3 -I "$HERE/build_events.py" "$W" "$O" all
python3 -I "$HERE/build_mainline.py" "$W" "$O"
python3 -I "$HERE/build_pools.py" "$W" "$O"
[ -f "$HERE/../ArknightsPlanner/Data/codex/codex_factions.json" ] && cp -n "$HERE/../ArknightsPlanner/Data/codex/codex_factions.json" "$O/" || true
[ -f "$HERE/codex_factions.json" ] && cp -n "$HERE/codex_factions.json" "$O/" || true
python3 -I "$HERE/make_manifest.py" "$O"
cp "$O"/*.json "$DEST/"
