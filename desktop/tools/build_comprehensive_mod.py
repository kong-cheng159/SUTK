"""Build the verified all-in-one SUTK enhancement Pak."""
import argparse
import json
import math
from pathlib import Path

from build_balance_mods import Builder


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('main_pak', type=Path)
    parser.add_argument('executable', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--build-id', required=True)
    args = parser.parse_args()

    builder = Builder(args.main_pak.resolve(strict=True), args.executable.resolve(strict=True))
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)

    troops = builder.table('TroopKind')
    special = []
    cavalry = []
    for key, row in troops.rows.items():
        if key.split('_')[0] in ('35', '36', '37', '39', '40') and row['MaxCount']['value'] == 1:
            special.append(('TroopKind', key, 'MaxCount', lambda n: 2))
        if key.split('_')[0] == '47':
            for field in ('Attack', 'Movability', 'Price'):
                transform = (lambda n: math.ceil(n * 1.10)) if field == 'Attack' else (lambda n: n * 1.10)
                cavalry.append(('TroopKind', key, field, transform))

    office = []
    for key, row in builder.table('Official').rows.items():
        if 6 <= row['OfficalLevel']['value'] <= 9 and row.get('Staffing', {}).get('value', 0) > 0:
            office.append(('Official', key, 'Staffing', lambda n: int(math.ceil(n * 1.5 / 1000)) * 1000))

    building = []
    for key, row in builder.table('UnitBase').rows.items():
        for field, factor in (('BldgCost', 0.75), ('CityFactorBuildTime', 0.5)):
            if row.get(field, {}).get('value', 0) > 0:
                building.append(('UnitBase', key, field, lambda n, f=factor: max(1, math.ceil(n * f))))

    granary = []
    for name, properties in (('UnitEffect', (8, 9)), ('ArchitectureBuffEffect', (18, 19))):
        for key, row in builder.table(name).rows.items():
            if row['Property']['value'] in properties and row.get('Value', {}).get('value', 0) > 0:
                granary.append((name, key, 'Value', lambda n: n * 2))

    lifespan = []
    for key, row in builder.table('PersonageBase').rows.items():
        death = row.get('DeathYear', {})
        if death.get('value', 0) > 0 and not death.get('zero'):
            lifespan.append(('PersonageBase', key, 'DeathYear', lambda n: n + 10))

    ai = builder.table('AIConfig')
    ai_row = next(iter(ai.rows))
    ai_tendency = [
        ('AIConfig', ai_row, 'DefenseUnitRatio', lambda n: n * 0.85),
        ('AIConfig', ai_row, 'InvasionDefenseBoost', lambda n: n * 0.90),
        ('AIConfig', ai_row, 'CityMilitaryPowerRatio', lambda n: n * 0.90),
    ]

    rules = special + office + cavalry + building + granary + lifespan + ai_tendency
    result = builder.build(output, 'comprehensive-enhancement', '综合增强：单包整合版', rules, args.build_id)
    result['included'] = ['特殊兵种扩编', '官职编制增强（强力档）', '西凉骑兵平衡', '内政建设加速', '粮仓扩容', '武将寿命延长', 'AI 进攻倾向调整']
    (output / 'packages.json').write_text(json.dumps([result], ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
