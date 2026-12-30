# 特殊兵种扩编：五种唯一兵双队

适配 Steam Demo build 26970812。
修改游戏公共数据，玩家和 AI 同时受影响。
已验证完整数据表解析、逐字段对照和 Pak 回读；尚未验证游戏内实际效果。

退出游戏后通过修改器 Mod 管理导入本目录 *_P.pak，再扫描 Paks 目录启用。
同一数据表的独立包会互相覆盖。多个功能一起使用时选整合包，官职温和与强力只选其一。
与汉系官职扩展 0.1.0 的 DT_FactionRank 不重叠。
官职编制调整只修改 DT_Official.Staffing，原爵位与界面的限制仍可能影响游戏最终编制。
粮仓包增强现有建筑与特性提供的储备上限，现有存粮需要游戏自然积累。

| 数据表 | 行 ID | 字段 | 原值 | 修改后 |
|---|---|---|---:|---:|
| TroopKind | 35 | MaxCount | 1 | 2 |
| TroopKind | 36 | MaxCount | 1 | 2 |
| TroopKind | 37 | MaxCount | 1 | 2 |
| TroopKind | 39 | MaxCount | 1 | 2 |
| TroopKind | 40 | MaxCount | 1 | 2 |
| TroopKind | 35_1 | MaxCount | 1 | 2 |
| TroopKind | 36_1 | MaxCount | 1 | 2 |
| TroopKind | 37_1 | MaxCount | 1 | 2 |
| TroopKind | 39_1 | MaxCount | 1 | 2 |
| TroopKind | 40_1 | MaxCount | 1 | 2 |
| TroopKind | 35_2 | MaxCount | 1 | 2 |
| TroopKind | 36_2 | MaxCount | 1 | 2 |
| TroopKind | 37_2 | MaxCount | 1 | 2 |
| TroopKind | 39_2 | MaxCount | 1 | 2 |
| TroopKind | 40_2 | MaxCount | 1 | 2 |
| TroopKind | 35_3 | MaxCount | 1 | 2 |
| TroopKind | 36_3 | MaxCount | 1 | 2 |
| TroopKind | 37_3 | MaxCount | 1 | 2 |
| TroopKind | 39_3 | MaxCount | 1 | 2 |
| TroopKind | 40_3 | MaxCount | 1 | 2 |
