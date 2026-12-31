"""Build independent balance Pak packages from the installed game's row schemas."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

from build_officials_expansion import invoke, names_from_package
from game_table import NativeSchemas, Table


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


class Builder:
    def __init__(self, pak, executable):
        import os
        self.pak = pak
        self.schema = NativeSchemas(executable)
        self.executable_hash = hashlib.sha256(Path(executable).read_bytes()).hexdigest()
        self.env = os.environ.copy()
        self.env['EPIC_GAMES_OODLE_PATH'] = str(HERE / 'oo2core_9_win64.dll')
        self.tables = {}

    def table(self, name):
        if name not in self.tables:
            candidates = [
                'ProjectA/Content/DataTable/Generate/Common/DT_' + name,
                'ProjectA/Content/DataTable/Generate/Scene/Scene_1/DT_' + name,
            ]
            for path in candidates:
                try:
                    package = invoke(['get', str(self.pak), path + '.uasset'], self.env)
                    payload = invoke(['get', str(self.pak), path + '.uexp'], self.env)
                    break
                except ValueError:
                    package = payload = None
            if package is None or payload is None:
                raise ValueError('DataTable not found: ' + name)
            fields = self.schema.fields('PA' + name + 'Row')
            parsed = Table(payload, names_from_package(package), fields)
            self.tables[name] = (path, package, parsed, fields)
        return self.tables[name][2]

    def build(self, root, slug, title, rules, build_id):
        changes = []
        patches = {}
        for table_name, row_id, field, transform in rules:
            table = self.table(table_name)
            cell = table.rows[row_id][field]
            if cell['zero'] or cell['type'] not in (0, 3, 10):
                raise ValueError('Expected an existing non-zero scalar: ' + row_id + '.' + field)
            old = cell['value']
            new = transform(old)
            if not math.isfinite(new) or new <= 0:
                raise ValueError('Invalid target value')
            if old == new:
                continue
            fmt = {0: 'B', 3: 'i', 10: 'f'}[cell['type']]
            size = struct.calcsize(fmt)
            if cell['size'] != size:
                raise ValueError('Scalar size differs from native schema')
            encoded = struct.pack('<' + fmt, new)
            stored = struct.unpack('<' + fmt, encoded)[0]
            payload = patches.setdefault(table_name, bytearray(table.payload))
            offset = cell['offset']
            if payload[offset:offset + size] != table.payload[offset:offset + size]:
                raise ValueError('Repeated edit of the same field')
            payload[offset:offset + size] = encoded
            changes.append(dict(table=table_name, row=row_id, field=field, before=old, after=stored))
        if not changes:
            raise ValueError('Mod contains no changes')

        folder = root / slug
        folder.mkdir(parents=True, exist_ok=False)
        expected_files = {}
        for name, payload in patches.items():
            path, package, source, fields = self.tables[name]
            reparsed = Table(bytes(payload), source.names, fields)
            actual = []
            for row_id, row in reparsed.rows.items():
                for field, cell in row.items():
                    previous = source.rows[row_id][field]
                    if cell['value'] != previous['value']:
                        actual.append((row_id, field, previous['value'], cell['value']))
            planned = [(c['row'], c['field'], c['before'], c['after']) for c in changes if c['table'] == name]
            if sorted(actual) != sorted(planned):
                raise ValueError('Semantic verification found unexpected field changes')
            restored = bytearray(payload)
            for change in changes:
                if change['table'] == name:
                    cell = source.rows[change['row']][change['field']]
                    offset = cell['offset']
                    size = cell['size']
                    restored[offset:offset + size] = source.payload[offset:offset + size]
            if restored != source.payload:
                raise ValueError('Unexpected bytes outside planned scalar edits')
            for ext, content in (('uasset', package), ('uexp', bytes(payload))):
                entry = path + '.' + ext
                dest = folder / 'staging' / entry
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(content)
                expected_files[entry] = content

        outpak = folder / ('pakchunk0-Windows_SUTK_' + slug.replace('-', '_') + '_P.pak')
        invoke(['pack', str(folder / 'staging'), str(outpak), '--version', 'V11',
                '--compression', 'Oodle', '-p', str(int('66007FFB', 16))], self.env)
        for entry, expected in expected_files.items():
            if invoke(['get', str(outpak), entry], self.env) != expected:
                raise ValueError('Pak round-trip mismatch')
        source_hashes = {name: hashlib.sha256(self.table(name).payload).hexdigest() for name in patches}
        manifest = dict(name=title, version='0.1.0', steam_build_id=build_id,
                        executable_sha256=self.executable_hash, source_tables=source_hashes,
                        changes=changes, pak_sha256=hashlib.sha256(outpak.read_bytes()).hexdigest(),
                        game_tested=False)
        (folder / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        lines = ['# ' + title, '', '适配 Steam Demo build ' + build_id + '。',
                 '修改游戏公共数据，玩家和 AI 同时受影响。',
                 '已验证完整数据表解析、逐字段对照和 Pak 回读；尚未验证游戏内实际效果。', '',
                 '退出游戏后通过修改器 Mod 管理导入本目录 *_P.pak，再扫描 Paks 目录启用。',
                 '同一数据表的独立包会互相覆盖。多个功能一起使用时选整合包，官职温和与强力只选其一。',
                 '与汉系官职扩展 0.1.0 的 DT_FactionRank 不重叠。',
                 '官职编制调整只修改 DT_Official.Staffing，原爵位与界面的限制仍可能影响游戏最终编制。',
                 '粮仓包增强现有建筑与特性提供的储备上限，现有存粮需要游戏自然积累。', '',
                 '| 数据表 | 行 ID | 字段 | 原值 | 修改后 |', '|---|---|---|---:|---:|']
        lines.extend('| %s | %s | %s | %s | %s |' % (c['table'], c['row'], c['field'],
                     format(c['before'], '.6g'), format(c['after'], '.6g')) for c in changes)
        (folder / 'README.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        print(title, len(changes), 'field changes:', outpak)
        return dict(slug=slug, title=title, tables=sorted(patches), changes=len(changes), pak=str(outpak))


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('main_pak', type=Path)
    args.add_argument('executable', type=Path)
    args.add_argument('--output', required=True, type=Path)
    args.add_argument('--build-id', required=True)
    options = args.parse_args()
    builder = Builder(options.main_pak.resolve(strict=True), options.executable.resolve(strict=True))
    root = options.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    troops = builder.table('TroopKind')
    special = []
    cavalry = []
    for key, row in troops.rows.items():
        if key.split('_')[0] in ('35', '36', '37', '39', '40'):
            if row['MaxCount']['value'] == 1:
                special.append(('TroopKind', key, 'MaxCount', lambda n: 2))
        if key.split('_')[0] == '47':
            for field in ('Attack', 'Movability', 'Price'):
                transform = (lambda n: math.ceil(n * 1.10)) if field == 'Attack' else (lambda n: n * 1.10)
                cavalry.append(('TroopKind', key, field, transform))

    mild, strong = [], []
    for key, row in builder.table('Official').rows.items():
        if 6 <= row['OfficalLevel']['value'] <= 9 and row.get('Staffing', {}).get('value', 0) > 0:
            mild.append(('Official', key, 'Staffing', lambda n: int(math.ceil(n * 1.2 / 1000)) * 1000))
            strong.append(('Official', key, 'Staffing', lambda n: int(math.ceil(n * 1.5 / 1000)) * 1000))
    build = []
    for key, row in builder.table('UnitBase').rows.items():
        for field, factor in (('BldgCost', 0.75), ('CityFactorBuildTime', 0.5)):
            if row.get(field, {}).get('value', 0) > 0:
                build.append(('UnitBase', key, field, lambda n, f=factor: max(1, math.ceil(n * f))))
    granary = []
    for name, properties in (('UnitEffect', (8, 9)), ('ArchitectureBuffEffect', (18, 19))):
        for key, row in builder.table(name).rows.items():
            if row['Property']['value'] in properties and row.get('Value', {}).get('value', 0) > 0:
                granary.append((name, key, 'Value', lambda n: n * 2))
    profiles = [
        ('special-troops', '特殊兵种扩编：五种唯一兵双队', special),
        ('office-mild', '官职编制增强：温和档', mild),
        ('office-strong', '官职编制增强：强力档', strong),
        ('xiliang-cavalry', '西凉铁骑：突击平衡', cavalry),
        ('fast-building', '内政建设：半时七五折', build),
        ('granary', '粮仓扩容：储备上限加成翻倍', granary),
        ('combined-mild', '五项整合：官职温和档', special + mild + cavalry + build + granary),
        ('combined-strong', '五项整合：官职强力档', special + strong + cavalry + build + granary),
    ]
    built = [builder.build(root, slug, title, rules, options.build_id) for slug, title, rules in profiles]
    (root / 'packages.json').write_text(json.dumps(built, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
