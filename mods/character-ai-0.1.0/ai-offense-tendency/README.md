# AI攻防倾向：降低静态防守权重

适配 Steam Demo build 26970812。
修改游戏公共数据，玩家和 AI 同时受影响。
已验证完整数据表解析、逐字段对照和 Pak 回读；尚未验证游戏内实际效果。

退出游戏后通过修改器 Mod 管理导入本目录 *_P.pak，再扫描 Paks 目录启用。
本包只修改 DT_AIConfig。与其他修改同一张表的包同时启用时，后加载的资源可能覆盖前者。
该包降低静态防守权重，实际攻防节奏仍受局势、资源和其他 AI 规则影响。

| 数据表 | 行 ID | 字段 | 原值 | 修改后 |
|---|---|---|---:|---:|
| AIConfig | 1 | DefenseUnitRatio | 0.2 | 0.17 |
| AIConfig | 1 | InvasionDefenseBoost | 1.2 | 1.08 |
| AIConfig | 1 | CityMilitaryPowerRatio | 1 | 0.9 |
