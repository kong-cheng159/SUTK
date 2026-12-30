# 西凉铁骑：突击平衡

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
| TroopKind | 47 | Attack | 105 | 116 |
| TroopKind | 47 | Movability | 90 | 99 |
| TroopKind | 47 | Price | 0.0075 | 0.00825 |
| TroopKind | 47_1 | Attack | 126 | 139 |
| TroopKind | 47_1 | Movability | 90 | 99 |
| TroopKind | 47_1 | Price | 0.015 | 0.0165 |
| TroopKind | 47_2 | Attack | 147 | 162 |
| TroopKind | 47_2 | Movability | 90 | 99 |
| TroopKind | 47_2 | Price | 0.03 | 0.033 |
| TroopKind | 47_3 | Attack | 168 | 185 |
| TroopKind | 47_3 | Movability | 90 | 99 |
| TroopKind | 47_3 | Price | 0.06 | 0.066 |
