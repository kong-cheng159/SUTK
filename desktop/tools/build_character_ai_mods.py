"""Build verified character-lifespan and AI-tendency Pak mods."""
import json
import math
from pathlib import Path

from build_balance_mods import Builder


def positive_year(value):
    return lambda old: old + value


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('main_pak', type=Path)
    parser.add_argument('executable', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--build-id', required=True)
    args = parser.parse_args()

    builder = Builder(args.main_pak.resolve(strict=True), args.executable.resolve(strict=True))
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)

    people = builder.table('PersonageBase')
    lifespan = []
    for key, row in people.rows.items():
        death = row.get('DeathYear', {})
        if death.get('value', 0) > 0 and not death.get('zero'):
            lifespan.append(('PersonageBase', key, 'DeathYear', positive_year(10)))

    ai = builder.table('AIConfig')
    ai_row = next(iter(ai.rows))
    attack = [
        ('AIConfig', ai_row, 'DefenseUnitRatio', lambda n: n * 0.85),
        ('AIConfig', ai_row, 'InvasionDefenseBoost', lambda n: n * 0.90),
        ('AIConfig', ai_row, 'CityMilitaryPowerRatio', lambda n: n * 0.90),
    ]

    built = [
        builder.build(output, 'character-lifespan', '武将寿命延长：死亡年份后移十年', lifespan, args.build_id),
        builder.build(output, 'ai-offense-tendency', 'AI攻防倾向：降低静态防守权重', attack, args.build_id),
    ]
    (output / 'packages.json').write_text(json.dumps(built, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
