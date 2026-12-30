# desktop/tools

开发用工具，**默认不会**打进 `dist\SUTK修改器` 便携包。  
批量自建武将映射输出到 **`../data/custom_roster_parallel.json`**。

| 文件 | 说明 |
|------|------|
| `repak.exe` | 从 UE pak 读取单个文件（需 Oodle） |
| `oo2core_9_win64.dll` | Oodle 解压库，放在本目录并设 `OO2PATH` 指向此处 |
| `build_officials_expansion.py` | 读取现有官职配置，将原版已有官职追加到汉系爵位任免数组，构建小 Pak 并校验回读 |
| `game_table.py` | 从本地可执行文件读取原生表结构，解析 cooked unversioned 游戏数据表 |
| `build_balance_mods.py` | 生成兵种扩编、官职编制、西凉骑兵、建设加速、粮仓扩容及整合 Pak |
| `build_troop_kinds.py` | 从 `Game.locres` 或 pak 生成 `../troop_kinds_zh.json` |
| `build_troop_kind_team_limits.py` | 从 `DT_TroopKind` 生成 `../data/troop_kind_team_limits.json` |
| `Game.zh-CN.locres` | 可选缓存（体积大，建议本地保留、勿提交 git） |
| `u4pak.py` | 经典 pak 脚本，**不适用于**本游戏 V11+Oodle |

## 更新兵种中文表

```powershell
$env:OO2PATH = "本目录绝对路径"
..\..\python\python.exe build_troop_kinds.py "D:\Program Files (x86)\Steam\steamapps\common\Seres Universalis Three Kingdoms Demo\ProjectA\Content\Paks\pakchunk0-Windows.pak"
```

成功后覆盖 `desktop\troop_kinds_zh.json`，再打包或复制到 dist 的 `desktop\`。

详见 **desktop-app/打包说明.md** 第 7 节。

## 汉系官职扩展

第一版产物位于 `mods/han-offices-0.1.0/`，带 Pak、来源哈希和完整新增名单。
脚本读取 `desktop/data/officials_mod.json` 的追加列表，校验源游戏中每个 ID 的存在性和星级。
输出目录须是新目录，构建命令如下。

```powershell
python/python.exe -B -X utf8 desktop/tools/build_officials_expansion.py "游戏主包的完整路径" --output mods/han-offices-next --build-id "Steam build ID"
```

当前只支持已确认的 UE5 cooked 包结构。包结构或原汉系列表不符时会终止构建。

## 平衡包构建

```powershell
python/python.exe -B -X utf8 desktop/tools/build_balance_mods.py "游戏主包路径" "同版本 SUTK-Win64-Shipping.exe 路径" --output mods/balance-next --build-id "Steam build ID"
```

`mods/balance-0.1.0/README.md` 列出当前包的范围与组合限制。新工具使用原生 `MaxCount`，不使用旧脚本的字节区间猜测规则。
