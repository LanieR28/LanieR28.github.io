#!/usr/bin/env python3
"""给图鉴数据目录生成 codex_manifest.json：每个文件的短哈希。App 用它判断哪些文件要重新下载。
用法：python3 make_manifest.py <数据目录>"""
import hashlib, json, os, sys
d = sys.argv[1]
files = {}
for n in sorted(os.listdir(d)):
    if n.endswith('.json') and n != 'codex_manifest.json':
        files[n] = hashlib.sha1(open(os.path.join(d, n), 'rb').read()).hexdigest()[:12]
ver = hashlib.sha1(json.dumps(files, sort_keys=True).encode()).hexdigest()[:12]
json.dump({'version': ver, 'files': files}, open(os.path.join(d, 'codex_manifest.json'), 'w'), separators=(',', ':'), sort_keys=True)
print('manifest', ver, len(files), 'files')
