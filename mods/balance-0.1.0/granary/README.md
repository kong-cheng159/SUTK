# 粮仓扩容：储备上限加成翻倍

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
| UnitEffect | City7_1-ReLmtA | Value | 400 | 800 |
| UnitEffect | City7_2-ReLmtA | Value | 400 | 800 |
| UnitEffect | City7_3-ReLmtA | Value | 400 | 800 |
| UnitEffect | City7_4-ReLmtA | Value | 500 | 1000 |
| UnitEffect | City7_5-ReLmtA | Value | 600 | 1200 |
| UnitEffect | City7_6-ReLmtA | Value | 700 | 1400 |
| UnitEffect | City7_7-ReLmtA | Value | 800 | 1600 |
| UnitEffect | City7_8-ReLmtA | Value | 1000 | 2000 |
| UnitEffect | City7_9-ReLmtA | Value | 1200 | 2400 |
| UnitEffect | City3_1-ReLmtA | Value | 400 | 800 |
| UnitEffect | City3_2-ReLmtA | Value | 400 | 800 |
| UnitEffect | City3_3-ReLmtA | Value | 400 | 800 |
| UnitEffect | City3_4-ReLmtA | Value | 500 | 1000 |
| UnitEffect | City3_5-ReLmtA | Value | 600 | 1200 |
| UnitEffect | City5_1-ReLmtA | Value | 400 | 800 |
| UnitEffect | City5_2-ReLmtA | Value | 400 | 800 |
| UnitEffect | City5_3-ReLmtA | Value | 400 | 800 |
| UnitEffect | City5_4-ReLmtA | Value | 500 | 1000 |
| UnitEffect | City5_5-ReLmtA | Value | 600 | 1200 |
| UnitEffect | City5_6-ReLmtA | Value | 700 | 1400 |
| UnitEffect | City5_7-ReLmtA | Value | 800 | 1600 |
| UnitEffect | Pass_1-ReLmtA | Value | 400 | 800 |
| UnitEffect | Pass_2-ReLmtA | Value | 400 | 800 |
| UnitEffect | Pass_3-ReLmtA | Value | 400 | 800 |
| UnitEffect | Pass_4-ReLmtA | Value | 500 | 1000 |
| UnitEffect | Port_1-ReLmtA | Value | 400 | 800 |
| UnitEffect | Port_2-ReLmtA | Value | 400 | 800 |
| UnitEffect | Port_3-ReLmtA | Value | 400 | 800 |
| UnitEffect | Port_4-ReLmtA | Value | 400 | 800 |
| UnitEffect | Port_5-ReLmtA | Value | 500 | 1000 |
| UnitEffect | MuBingSuo_8-ReLmtA | Value | 100 | 200 |
| UnitEffect | MuBingSuo_9-ReLmtA | Value | 200 | 400 |
| ArchitectureBuffEffect | ResLmtAdd100 | Value | 100 | 200 |
| ArchitectureBuffEffect | ResLmtAdd200 | Value | 200 | 400 |
| ArchitectureBuffEffect | ResLmtAdd300 | Value | 300 | 600 |
| ArchitectureBuffEffect | ResLmtAdd400 | Value | 400 | 800 |
| ArchitectureBuffEffect | ResLmtAdd500 | Value | 500 | 1000 |
| ArchitectureBuffEffect | ResLmtMulti500 | Value | 500 | 1000 |
| ArchitectureBuffEffect | ResLmtMulti1000 | Value | 1000 | 2000 |
| ArchitectureBuffEffect | ResLmtMulti1500 | Value | 1500 | 3000 |
| ArchitectureBuffEffect | ResLmtMulti2000 | Value | 2000 | 4000 |
| ArchitectureBuffEffect | ResLmtMulti2500 | Value | 2500 | 5000 |
| ArchitectureBuffEffect | ResLmtMulti3000 | Value | 3000 | 6000 |
| ArchitectureBuffEffect | ResLmtMulti3500 | Value | 3500 | 7000 |
| ArchitectureBuffEffect | ResLmtMulti4000 | Value | 4000 | 8000 |
| ArchitectureBuffEffect | ResLmtMulti4500 | Value | 4500 | 9000 |
| ArchitectureBuffEffect | ResLmtMulti5000 | Value | 5000 | 10000 |
| ArchitectureBuffEffect | AFea16-2 | Value | 10000 | 20000 |
| ArchitectureBuffEffect | Fea78 | Value | 500 | 1000 |
| ArchitectureBuffEffect | Tal11 | Value | 50 | 100 |
| ArchitectureBuffEffect | Fea96-2 | Value | 1000 | 2000 |
| ArchitectureBuffEffect | Fea131-1 | Value | 100 | 200 |
| ArchitectureBuffEffect | Fea174 | Value | 1000 | 2000 |
| ArchitectureBuffEffect | Fea207 | Value | 2000 | 4000 |
| ArchitectureBuffEffect | MLiubei35-3 | Value | 10000 | 20000 |
| ArchitectureBuffEffect | Mcaocao14-2 | Value | 2000 | 4000 |
| ArchitectureBuffEffect | MSunjian12 | Value | 3000 | 6000 |
| ArchitectureBuffEffect | City5-2 | Value | 1000 | 2000 |
| ArchitectureBuffEffect | City10-1 | Value | 1500 | 3000 |
| ArchitectureBuffEffect | City13-2 | Value | 1000 | 2000 |
| ArchitectureBuffEffect | City28-1 | Value | 2000 | 4000 |
| ArchitectureBuffEffect | csceshi2009 | Value | 10 | 20 |
| ArchitectureBuffEffect | csceshi2010 | Value | 1000 | 2000 |
