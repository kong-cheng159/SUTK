"""Build a narrowly scoped Han office-list expansion from the installed Demo.

The package layout is validated before any byte changes. Only the nine Han
office arrays and their export size are changed. Source archives stay read-only.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
ASSET = 'ProjectA/Content/DataTable/Generate/Common/DT_FactionRank'


def invoke(args, env):
    result = subprocess.run([str(HERE / 'repak.exe'), *args], env=env,
                            capture_output=True, timeout=120)
    if result.returncode:
        raise ValueError(result.stderr.decode('utf-8', 'replace'))
    return result.stdout


def names_from_package(package):
    # UE5 cooked legacy package: version -9, one custom version GUID, package name.
    if struct.unpack_from('<Ii', package) != (0x9E2A83C1, -9):
        raise ValueError('Unsupported UE package header')
    string_len = struct.unpack_from('<i', package, 52)[0]
    if not 0 < string_len < 512:
        raise ValueError('Unsupported package name layout')
    count, offset = struct.unpack_from('<ii', package, 56 + string_len + 4)
    if not 1 <= count < 5000 or not 100 < offset < len(package):
        raise ValueError('Unsupported name map layout')
    names = []
    for _ in range(count):
        length = struct.unpack_from('<i', package, offset)[0]
        offset += 4
        if not 0 < length < 512 or package[offset + length - 1] != 0:
            raise ValueError('Unsupported name map entry')
        names.append(package[offset:offset + length - 1].decode('utf-8'))
        offset += length + 4  # serialized string and two uint16 hashes
    return names


def rank_arrays(payload, names):
    found = {}
    for level in range(1, 10):
        marker = ('Name_han%d' % level).encode() + b'\0'
        if payload.count(marker) != 1:
            raise ValueError('Expected one text identity per Han rank')
        count_offset = payload.index(marker) + len(marker) + 4
        count = struct.unpack_from('<i', payload, count_offset)[0]
        if not 1 <= count <= 1000:
            raise ValueError('Invalid office array size')
        start = count_offset + 4
        ids = []
        for i in range(count):
            index, suffix = struct.unpack_from('<ii', payload, start + 8 * i)
            if suffix != 0 or not 0 <= index < len(names) or not names[index].isdigit():
                raise ValueError('Office array is not a sequence of numeric FNames')
            ids.append(names[index])
        found[level] = (count_offset, ids)
    return found


def build(main_pak, output, build_id=''):
    env = os.environ.copy()
    env['EPIC_GAMES_OODLE_PATH'] = str(HERE / 'oo2core_9_win64.dll')
    package = invoke(['get', str(main_pak), ASSET + '.uasset'], env)
    payload = invoke(['get', str(main_pak), ASSET + '.uexp'], env)
    original_package, original_payload = package, payload
    names = names_from_package(package)
    arrays = rank_arrays(payload, names)
    original_ids = [oid for _, ids in arrays.values() for oid in ids]
    if set(original_ids) != {str(i) for i in range(1, 145)} or len(original_ids) != 144:
        raise ValueError('Expected untouched Han office IDs 1..144')

    officials = invoke(['get', str(main_pak),
                        'ProjectA/Content/DataTable/Generate/Common/DT_Official.uexp'], env)
    catalog = json.loads((HERE.parent / 'data/officials_mod.json').read_text(encoding='utf-8'))
    rows = catalog['append_rows']
    if catalog.get('override_rows'):
        raise ValueError('This package supports appended existing offices only')
    additions = {level: [] for level in range(1, 10)}
    if len({str(row['id']) for row in rows}) != len(rows):
        raise ValueError('Duplicate office IDs in configuration')
    for row in rows:
        oid = str(row['id'])
        marker = ('OfficialName_' + oid).encode() + b'\0'
        if officials.count(marker) != 1 or oid not in names or oid in original_ids:
            raise ValueError('Office is missing, duplicated or already in Han ranks: ' + oid)
        pos = officials.index(marker)
        level = struct.unpack_from('<i', officials, pos - 19)[0]
        if level != row['level'] or level not in additions:
            raise ValueError('Office configuration differs from source game: ' + oid)
        additions[level].append(row)

    # Insert from the end so earlier offsets remain valid.
    for level, (offset, ids) in sorted(arrays.items(), key=lambda pair: pair[1][0], reverse=True):
        extra = sorted(additions[level], key=lambda row: int(row['id']), reverse=True)
        index = {name: i for i, name in enumerate(names)}
        append = b''.join(struct.pack('<ii', index[str(row['id'])], 0) for row in extra)
        end = offset + 4 + len(ids) * 8
        payload = (payload[:offset] + struct.pack('<i', len(ids) + len(extra))
                   + payload[offset + 4:end] + append + payload[end:])

    # This cooked package has one export. Its serialized size excludes the magic footer.
    expected = struct.pack('<qq', len(original_payload) - 4, len(package))
    if package.count(expected) != 1 or payload[-4:] != b'\xc1\x83\x2a\x9e':
        raise ValueError('Unsupported export table or payload footer')
    size_offset = package.index(expected)
    package = package[:size_offset] + struct.pack('<q', len(payload) - 4) + package[size_offset + 8:]

    # Reverse all edits and require an exact match with the source package.
    final_arrays = rank_arrays(payload, names)
    restored = payload
    for level, (offset, ids) in sorted(final_arrays.items(), key=lambda pair: pair[1][0], reverse=True):
        before = arrays[level][1]
        expected_ids = before + [str(row['id']) for row in sorted(
            additions[level], key=lambda row: int(row['id']), reverse=True)]
        if ids != expected_ids:
            raise ValueError('Office array verification failed')
        end = offset + 4 + len(ids) * 8
        restored = (restored[:offset] + struct.pack('<i', len(before))
                    + restored[offset + 4:offset + 4 + len(before) * 8] + restored[end:])
    if restored != original_payload:
        raise ValueError('Unexpected changes outside office arrays')
    if package[:size_offset] + original_package[size_offset:size_offset + 8] + package[size_offset + 8:] != original_package:
        raise ValueError('Unexpected changes outside export size')

    output.mkdir(parents=True, exist_ok=False)
    staging = output / 'staging'
    for ext, content in (('uasset', package), ('uexp', payload)):
        dest = staging / (ASSET + '.' + ext)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
    outpak = output / 'pakchunk0-Windows_SUTKHanOffices_P.pak'
    invoke(['pack', str(staging), str(outpak), '--version', 'V11', '--compression', 'Oodle',
            '-p', str(int('66007FFB', 16))], env)
    for ext, content in (('uasset', package), ('uexp', payload)):
        if invoke(['get', str(outpak), ASSET + '.' + ext], env) != content:
            raise ValueError('Packed output differs from staging')
    manifest = dict(
        name='汉系官职扩展', version='0.1.0', game='Seres Universalis Three Kingdoms Demo',
        source_package_sha256=hashlib.sha256(original_package).hexdigest(),
        source_steam_build_id=build_id,
        source_payload_sha256=hashlib.sha256(original_payload).hexdigest(),
        pak_sha256=hashlib.sha256(outpak.read_bytes()).hexdigest(),
        added=len(rows), original=144, total=144 + len(rows), offices=rows,
        validation='Binary arrays reversed to original bytes; Pak round trip verified. Game UI not yet verified.',
    )
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    counts = Counter(row['level'] for row in rows)
    lines = ['# 汉系官职扩展 0.1.0', '',
             '将原版已有的 6–9 星官职按星级追加到对应汉系爵位的任免列表。',
             '原有 144 个官职保留，追加 %d 个，总计 %d 个。' % (len(rows), 144 + len(rows)),
             '官职效果和游戏编制沿用原版。下表编制来自修改器显示配置，游戏最终效果以原版官职定义为准。', '',
             '## 使用', '', '退出游戏，在修改器的「工具 → Mod 管理」导入本目录的 *_P.pak，扫描游戏 Paks 目录后启用。',
             '与修改 DT_FactionRank 的其他 Pak 存在覆盖冲突。停用后列表恢复原版；已有任命仍引用游戏原有官职 ID。',
             '兼容性按 manifest.json 中源资源哈希识别。游戏更新后先重新构建核对。', '',
             '本次来源 Steam Demo build：' + (build_id or '未填写'), '',
             '## 验证情况', '', '已校验数组回滚与 Pak 回读。游戏任免界面的可见性和任命流程尚待实机确认。', '',
             '## 新增官职', '', '| 星级 | 数量 |', '|---|---:|']
    lines.extend('| %d | %d |' % (level, counts[level]) for level in sorted(counts))
    lines.extend(['', '| ID | 官职 | 星级 | 修改器显示编制 |', '|---|---|---:|---:|'])
    lines.extend('| %s | %s | %d | %d |' % (row['id'], row['name'], row['level'], row['staffing']) for row in rows)
    (output / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps(dict(pak=str(outpak), added=len(rows), total=144 + len(rows)), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('main_pak', type=Path)
    parser.add_argument('--output', type=Path, required=True, help='New output directory')
    parser.add_argument('--build-id', default='', help='Steam build ID of source game')
    args = parser.parse_args()
    build(args.main_pak.resolve(strict=True), args.output.resolve(), args.build_id)
