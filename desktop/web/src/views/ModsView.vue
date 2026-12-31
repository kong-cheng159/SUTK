<script setup>
import { computed, onMounted, ref } from 'vue'
import { useDialog, useMessage } from 'naive-ui'
import { api } from '../api'
import { isTauri } from '../tauriPick'

const dialog = useDialog()
const message = useMessage()
const gamePath = ref(localStorage.getItem('sutk-mods-paks') || '')
const gameVersion = ref(localStorage.getItem('sutk-mods-version') || '')
const scannedPath = ref('')
const source = ref('')
const modFolder = ref('')
const version = ref('')
const entries = ref([])
const unreadable = ref([])
const busy = ref(false)
const scanResult = ref(null)
const query = ref('')
const stateFilter = ref('all')
const stateLabels = { disabled: '未启用', enabled: '已启用', changed: '安装文件有变' }
const stateTypes = { disabled: 'default', enabled: 'success', changed: 'warning' }
const modTitles = {
  combined_mild: '五项整合 · 温和档',
  combined_strong: '五项整合 · 强力档',
  special_troops: '特殊兵种扩编',
  xiliang_cavalry: '西凉骑兵平衡',
  granary: '粮仓扩容',
  office_mild: '官职编制 · 温和档',
  office_strong: '官职编制 · 强力档',
  fast_building: '内政建设加速',
  HanOffices: '汉系官职扩展',
  ai_offense_tendency: 'AI 进攻倾向调整',
  character_lifespan: '武将寿命延长',
  comprehensive_enhancement: '综合增强 · 单包整合版',
}
const modDescriptions = {
  combined_mild: '综合调整官职、兵种、建筑与粮仓，偏向保持原有节奏的温和方案。',
  combined_strong: '综合提升多项系统效果，适合希望明显降低经营与扩军压力的强力方案。',
  special_troops: '扩充特殊兵种的可用编制，让特色部队可以在更多编队中使用。',
  xiliang_cavalry: '强化西凉骑兵的突击定位，重点影响骑兵相关编制与数据表。',
  granary: '提高粮仓与相关建筑的储粮能力，适合支援前线和长距离出征。',
  office_mild: '提高部分官职的带兵编制，保留原有官制强度与成长节奏。',
  office_strong: '大幅提高指定官职编制，适合高强度大规模编队。',
  fast_building: '缩短建筑建设与升级时间，减少内政等待。',
  HanOffices: '扩展汉系官职配置，补充任免面板中的可用岗位。',
  ai_offense_tendency: '降低 AI 静态防守权重，让电脑势力更积极地组织进攻。影响 DT_AIConfig。',
  character_lifespan: '将武将基础死亡年份整体后移十年，延长名将活跃周期。影响 DT_PersonageBase。',
  comprehensive_enhancement: '整合特殊兵种、官职编制、骑兵、建设、粮仓、武将寿命和 AI 倾向调整，避免内部重复覆盖。',
}

const enabledCount = computed(() => entries.value.filter((row) => row.state === 'enabled').length)
const changedCount = computed(() => entries.value.filter((row) => row.state === 'changed').length)
const pathReady = computed(() => Boolean(scannedPath.value && scannedPath.value === gamePath.value.trim()))
const visibleEntries = computed(() => entries.value.filter((row) => {
  const matchesQuery = !query.value.trim() || `${modTitle(row)} ${row.name}`.toLowerCase().includes(query.value.trim().toLowerCase())
  const matchesState = stateFilter.value === 'all' || row.state === stateFilter.value
  return matchesQuery && matchesState
}))

function modTitle(row) {
  const key = Object.keys(modTitles).find((name) => row.name.toLowerCase().includes(name.toLowerCase()))
  return key ? modTitles[key] : row.name.replace(/\.pak$/i, '')
}

function modDescription(row) {
  const key = Object.keys(modDescriptions).find((name) => row.name.toLowerCase().includes(name.toLowerCase()))
  return key ? modDescriptions[key] : '本地 Pak 补丁包，启用前请先查看影响的数据表和冲突关系。'
}

function conflictItems(row) {
  return [...(row.conflicts || []), ...(row.libraryConflicts || [])]
}

function isMildFile(name) {
  const value = String(name || '').toLowerCase()
  return value.includes('combined_mild') || value.includes('office_mild')
}

function tableLabel(table) {
  return table.replace(/^数据表\s*/u, '').replace(/^dt_/i, '').replace(/_/g, ' ')
}

async function choose(folder) {
  try {
    const { open } = await import('@tauri-apps/plugin-dialog')
    const path = await open(folder
      ? { directory: true, title: '选择游戏 ProjectA / Content / Paks' }
      : { title: '选择本地 Mod 补丁包', filters: [{ name: 'Unreal Pak', extensions: ['pak'] }] })
    if (typeof path === 'string') {
      if (folder) gamePath.value = path
      else source.value = path
    }
  } catch (e) {
    message.error(e.message || '无法打开文件选择器')
  }
}

async function chooseModFolder() {
  try {
    const { open } = await import('@tauri-apps/plugin-dialog')
    const path = await open({ directory: true, title: '选择包含 Mod Pak 的文件夹' })
    if (typeof path === 'string') modFolder.value = path
  } catch (e) {
    message.error(e.message || '无法打开文件选择器')
  }
}

async function load(path = '') {
  const data = await api(`/api/mods${path ? `?game_path=${encodeURIComponent(path)}` : ''}`)
  entries.value = (data.mods || []).filter((row) => !isMildFile(row.name)).map((row) => ({
    ...row,
    conflicts: (row.conflicts || []).filter((item) => !isMildFile(item.file)),
    libraryConflicts: (row.libraryConflicts || []).filter((item) => !isMildFile(item.file)),
  }))
  unreadable.value = data.unreadable
}

async function run(fn) {
  if (busy.value) return
  busy.value = true
  try {
    return await fn()
  } catch (e) {
    message.error(e.message || '操作失败')
  } finally {
    busy.value = false
  }
}

async function scan() {
  return run(async () => {
    const path = gamePath.value.trim()
    await load(path)
    scannedPath.value = path
    localStorage.setItem('sutk-mods-paks', path)
    localStorage.setItem('sutk-mods-version', gameVersion.value.trim())
  })
}

function importPackage() {
  return run(async () => {
    await api('/api/mods/import', { source: source.value.trim(), version: version.value.trim() })
    source.value = ''
    version.value = ''
    await load(scannedPath.value)
    message.success('已导入本地 Mod 库')
  })
}

function scanImport() {
  return run(async () => {
    const result = await api('/api/mods/scan-import', { folder: modFolder.value.trim(), version: version.value.trim() })
    scanResult.value = result
    await load(scannedPath.value)
    message.success(`扫描完成：导入 ${result.imported} 个，跳过 ${result.skipped} 个`)
  })
}

function toggle(row, confirmed) {
  return run(async () => {
    const enable = row.state !== 'enabled'
    const data = await api('/api/mods/toggle', {
      id: row.id, enable, game_path: scannedPath.value, game_version: gameVersion.value.trim(),
      confirmed_conflicts: confirmed,
    })
    if (data.conflicts) {
      dialog.warning({
        title: '检测到资源重叠',
        content: data.conflicts.map((c) => `${c.file}：${c.paths.join('、')}`).join('；'),
        positiveText: '仍然启用', negativeText: '取消',
        onPositiveClick: () => toggle(row, data.conflicts),
      })
      return
    }
    await load(scannedPath.value)
    message.success(enable ? '已启用 Mod' : '已停用并备份 Mod')
  })
}

onMounted(() => run(() => load()))
</script>

<template>
  <div class="mods-page">
    <header class="mods-hero">
      <div>
        <p class="eyebrow">TOOLS / MOD WORKSPACE</p>
        <h1>Mod 管理</h1>
        <p class="mods-subtitle">管理本地 Pak 补丁，扫描冲突后再安全启用。</p>
      </div>
      <div class="mods-summary" aria-label="Mod 状态摘要">
        <div class="summary-item"><strong>{{ entries.length }}</strong><span>已导入</span></div>
        <div class="summary-item summary-success"><strong>{{ enabledCount }}</strong><span>已启用</span></div>
        <div v-if="changedCount" class="summary-item summary-warning"><strong>{{ changedCount }}</strong><span>需核对</span></div>
      </div>
    </header>

    <section class="panel-surface mods-form setup-panel">
      <div class="section-heading">
        <div>
          <p class="section-kicker">STEP 01</p>
          <h2>连接游戏目录</h2>
        </div>
        <n-tag :type="pathReady ? 'success' : 'default'" round>{{ pathReady ? '已完成扫描' : '尚未扫描' }}</n-tag>
      </div>
      <div class="mods-input-row directory-row">
        <n-input v-model:value="gamePath" aria-label="游戏 Paks 目录" placeholder="ProjectA / Content / Paks" />
        <n-button v-if="isTauri()" @click="choose(true)">浏览</n-button>
        <n-button :loading="busy" @click="scan">扫描目录</n-button>
      </div>
      <div class="version-row">
        <n-input v-model:value="gameVersion" aria-label="游戏版本" placeholder="游戏版本（选填）" />
        <p class="hint">填写版本后，启用时会自动校验 Mod 的适用版本。</p>
      </div>
      <div class="notice-line"><span class="notice-dot" aria-hidden="true"></span>启用或停用前请先退出游戏，避免 Pak 被占用。</div>
    </section>

    <section class="panel-surface mods-form import-panel">
      <div class="section-heading">
        <div>
          <p class="section-kicker">STEP 02</p>
          <h2>导入本地 Mod</h2>
        </div>
        <span class="hint">仅支持 *_P.pak 补丁包</span>
      </div>
      <div class="mods-input-row">
        <n-input v-model:value="source" aria-label="Pak 文件路径" placeholder="选择或粘贴 *_P.pak 的完整路径" />
        <n-button v-if="isTauri()" @click="choose(false)">浏览</n-button>
        <n-button type="primary" :disabled="!source.trim() || busy" @click="importPackage">导入</n-button>
      </div>
      <n-input v-model:value="version" aria-label="Mod 适用版本" placeholder="Mod 适用版本（选填）" />
      <div class="scan-import-row">
        <n-input v-model:value="modFolder" aria-label="Mod 文件夹路径" placeholder="选择包含多个 *_P.pak 的文件夹，自动扫描导入" />
        <n-button v-if="isTauri()" @click="chooseModFolder">选择文件夹</n-button>
        <n-button type="primary" :disabled="!modFolder.trim() || busy" @click="scanImport">扫描并导入</n-button>
      </div>
      <p class="hint import-hint">会递归扫描文件夹内的 *_P.pak；重复包或无效包会跳过并显示原因。</p>
      <n-alert v-if="scanResult" :type="scanResult.skipped ? 'warning' : 'success'" class="scan-result" title="扫描导入结果">
        已导入 {{ scanResult.imported }} 个，跳过 {{ scanResult.skipped }} 个。
        <div v-for="item in scanResult.results" :key="item.file" class="scan-result-item">
          <b>{{ item.status === 'imported' ? '已导入' : '已跳过' }}</b> {{ item.file }}<span v-if="item.status === 'skipped'">：{{ item.reason }}</span>
        </div>
      </n-alert>
    </section>
    <n-alert v-if="unreadable.length" type="warning" class="mods-alert" title="有 Pak 无法读取">
      冲突扫描未覆盖：{{ unreadable.join('、') }}。请确认这些文件来自可信的 Pak 包。
    </n-alert>
    <section class="panel-surface mods-form library-panel">
      <div class="library-heading section-heading">
        <div>
          <p class="section-kicker">STEP 03</p>
          <h2>本地 Mod 库</h2>
        </div>
        <span class="hint">{{ visibleEntries.length }} / {{ entries.length }} 个包</span>
      </div>
      <div class="library-toolbar">
        <n-input v-model:value="query" clearable aria-label="搜索 Mod" placeholder="搜索 Mod 名称或文件名" />
        <n-select v-model:value="stateFilter" :options="[{ label: '全部状态', value: 'all' }, { label: '未启用', value: 'disabled' }, { label: '已启用', value: 'enabled' }, { label: '需核对', value: 'changed' }]" aria-label="筛选 Mod 状态" />
      </div>
      <n-empty v-if="!entries.length" description="还没有导入 Mod" />
      <n-empty v-else-if="!visibleEntries.length" description="没有符合条件的 Mod" />
      <ul v-else class="mods-list" aria-label="本地 Mod 列表">
        <li v-for="row in visibleEntries" :key="row.id" class="mod-card" :class="`is-${row.state}`">
          <div class="mods-item-head">
            <div class="mod-title-wrap">
              <strong>{{ modTitle(row) }}</strong>
              <span class="mod-filename">{{ row.name }}</span>
              <p class="mod-description">{{ modDescription(row) }}</p>
            </div>
            <n-tag size="small" :type="stateTypes[row.state]" round>
              {{ stateLabels[row.state] }}
            </n-tag>
            <n-button class="mod-action" size="small" :type="row.state === 'enabled' ? 'default' : 'primary'"
              :disabled="busy || !pathReady || row.state === 'changed'"
              @click="toggle(row)">{{ row.state === 'enabled' ? '停用并备份' : '启用' }}</n-button>
          </div>
          <div class="mod-meta"><span>适用版本 <b>{{ row.version || '未声明' }}</b></span><span>停用备份 <b>{{ row.backups }}</b></span></div>
          <div v-if="row.tables.length" class="impact-section">
            <span class="impact-label">影响范围</span>
            <div class="tag-list" aria-label="修改的数据表">
              <n-tag v-for="table in row.tables" :key="table" size="small" :bordered="false">{{ tableLabel(table) }}</n-tag>
            </div>
          </div>
          <div v-if="row.location" class="install-path"><span class="status-check" aria-hidden="true">✓</span>已安装到游戏 Paks 目录</div>
          <details v-if="conflictItems(row).length" class="conflict-box">
            <summary class="conflict-title"><span class="conflict-icon" aria-hidden="true">!</span><strong>检测到资源重叠</strong><span>{{ conflictItems(row).length }} 组冲突 · 点击查看详情</span></summary>
            <div class="conflict-details"><p v-for="conflict in row.conflicts" :key="`installed-${conflict.file}`">已安装：{{ conflict.file }} · {{ conflict.paths.join('、') }}</p><p v-for="conflict in row.libraryConflicts" :key="`library-${conflict.file}`">库内：{{ conflict.file }} · {{ conflict.paths.join('、') }}</p></div>
          </details>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.mods-page { display:flex; flex-direction:column; gap:18px; overflow:auto; min-height:0; width:100%; max-width:1360px; margin-inline:auto; padding-bottom:28px; }
.mods-hero { display:flex; align-items:flex-end; justify-content:space-between; gap:24px; padding:4px 2px 2px; }
.eyebrow, .section-kicker { margin:0 0 5px; color:#73909e; font-size:11px; font-weight:800; letter-spacing:.12em; }
.mods-hero h1 { margin:0; color:#152a35; font-size:32px; line-height:1.15; letter-spacing:-.02em; }
.mods-subtitle { margin:8px 0 0; color:#6a7d86; font-size:14px; }
.mods-summary { display:flex; gap:10px; }
.summary-item { min-width:76px; padding:10px 14px; border:1px solid #dce7eb; border-radius:12px; background:#fff; text-align:center; }
.summary-item strong { display:block; color:#263c46; font-size:20px; line-height:1.1; }
.summary-item span { color:#7b8c93; font-size:11px; }
.summary-success strong { color:#228c72; }.summary-warning strong { color:#ba741f; }
.mods-form { display:flex; flex-direction:column; gap:12px; padding:20px 22px; }
.mods-form h2 { margin:0; color:#203640; font-size:18px; }
.section-heading { display:flex; align-items:center; justify-content:space-between; gap:16px; }
.mods-input-row, .mods-item-head { display:flex; align-items:center; gap:10px; }
.mods-input-row .n-input { min-width:0; flex:1; }
.scan-import-row { display:flex; align-items:center; gap:10px; }
.scan-import-row .n-input { min-width:0; flex:1; }
.import-hint { margin:0; }
.scan-result { margin-top:2px; border-radius:10px; }
.scan-result-item { margin-top:5px; overflow-wrap:anywhere; font-size:12px; }
.scan-result-item b { margin-right:5px; }
.directory-row .n-button:last-child { min-width:98px; }
.version-row { display:flex; align-items:center; gap:12px; }.version-row .n-input { max-width:360px; }.version-row .hint { margin:0; }
.notice-line { color:#6d7f87; font-size:12px; }.notice-dot { display:inline-block; width:7px; height:7px; margin-right:7px; border-radius:50%; background:#d4933a; }
.mods-alert { border-radius:12px; }
.library-panel { gap:14px; }.library-heading { padding-bottom:4px; border-bottom:1px solid #e4ecef; }
.mods-list { display:grid; grid-template-columns:repeat(auto-fit, minmax(390px, 1fr)); gap:14px; list-style:none; padding:0; margin:0; }
.mod-card { min-width:0; padding:17px; border:1px solid #dce7eb; border-radius:14px; background:#fff; box-shadow:0 2px 8px rgba(19,48,61,.035); transition:border-color .18s ease, box-shadow .18s ease, transform .18s ease; }
.mod-card:hover { border-color:#a8c5cd; box-shadow:0 8px 20px rgba(19,48,61,.08); transform:translateY(-1px); }
.mod-card.is-enabled { border-color:#a8d9c9; background:linear-gradient(180deg,#fff 0%,#fbfffd 100%); }
.mod-card.is-changed { border-color:#e8c488; }
.mods-item-head { align-items:flex-start; }.mod-title-wrap { min-width:0; flex:1; }.mod-title-wrap strong { display:block; color:#203640; font-size:15px; line-height:1.35; overflow-wrap:anywhere; }.mod-filename { display:block; margin-top:3px; color:#87979d; font-family:ui-monospace,SFMono-Regular,Consolas,monospace; font-size:11px; overflow-wrap:anywhere; }.mod-action { flex:none; min-width:86px; }
.mod-meta { display:flex; gap:18px; margin-top:14px; color:#7a8b91; font-size:12px; }.mod-meta b { color:#465b64; font-weight:600; }
.tag-list { display:flex; flex-wrap:wrap; gap:6px; margin-top:12px; }.tag-list :deep(.n-tag) { color:#55717b; background:#f0f6f7; }
.install-path { margin-top:12px; color:#2c8d71; font-size:12px; }.status-check { display:inline-flex; width:17px; height:17px; align-items:center; justify-content:center; margin-right:6px; border-radius:50%; background:#dff3eb; font-weight:800; }
.conflict-box { margin-top:13px; padding:11px 12px; border:1px solid #f0d5a9; border-radius:10px; background:#fff9ef; color:#8a5a21; font-size:12px; line-height:1.55; }.conflict-box p { margin:5px 0 0; overflow-wrap:anywhere; }.conflict-title { display:flex; align-items:center; gap:7px; }.conflict-title span:last-child { color:#a37b4b; }.conflict-icon { display:inline-flex; width:17px; height:17px; align-items:center; justify-content:center; border-radius:50%; background:#e7a34d; color:#fff; font-size:11px; font-weight:800; }
@media (max-width: 760px) { .mods-hero { align-items:flex-start; flex-direction:column; }.mods-summary { width:100%; }.summary-item { flex:1; }.mods-input-row, .version-row { align-items:stretch; flex-direction:column; }.version-row .n-input { max-width:none; }.mods-list { grid-template-columns:1fr; }.mods-form { padding:16px; } }
@media (prefers-reduced-motion: reduce) { .mod-card { transition:none; } .mod-card:hover { transform:none; } }

/* Command-console refinement: restrained navy, brass warnings, compact working rhythm. */
.mods-page { gap:14px; max-width:1360px; }
.mods-hero { position:relative; overflow:hidden; align-items:center; min-height:122px; padding:22px 26px; border:1px solid #233d4a; border-radius:18px; background:linear-gradient(120deg,#142a35 0%,#203d49 62%,#315968 100%); box-shadow:0 14px 30px rgba(18,45,58,.16); }
.mods-hero > div:first-child { position:relative; z-index:1; display:flex; min-width:0; min-height:78px; flex-direction:column; justify-content:center; }
.mods-hero::after { content:''; position:absolute; right:-70px; bottom:-100px; width:280px; height:280px; border:1px solid rgba(213,171,93,.28); border-radius:50%; box-shadow:0 0 0 28px rgba(213,171,93,.06),0 0 0 56px rgba(213,171,93,.04); }
.mods-hero .eyebrow { color:#c9a964; }
.mods-hero h1 { display:block; margin:2px 0 0; color:#f7fbfb; font-size:34px; line-height:1.12; letter-spacing:-.03em; }
.mods-subtitle { color:#c2d0d4; }
.mods-summary { position:relative; z-index:1; }
.summary-item { min-width:86px; padding:11px 15px; border-color:rgba(255,255,255,.16); background:rgba(255,255,255,.08); backdrop-filter:blur(8px); }
.summary-item strong { color:#f7fbfb; }.summary-item span { color:#c2d0d4; }.summary-success strong { color:#8fe0c2; }.summary-warning strong { color:#efc17a; }
.mods-form { padding:17px 20px; border-radius:14px; box-shadow:0 3px 14px rgba(19,48,61,.035); }
.setup-panel { border-left:3px solid #4d9d8a; }.import-panel { border-left:3px solid #c9a964; }
.section-kicker { color:#698b99; letter-spacing:.1em; }.section-heading h2 { letter-spacing:-.015em; }
.library-panel { padding-top:18px; }.library-toolbar { display:grid; grid-template-columns:minmax(220px,1fr) 170px; gap:10px; padding:2px 0 4px; }
.mods-list { grid-template-columns:repeat(auto-fit,minmax(360px,1fr)); gap:12px; align-items:start; }
.mod-card { position:relative; overflow:hidden; padding:16px 17px 15px; border-radius:12px; box-shadow:0 4px 14px rgba(19,48,61,.045); }
.mod-card::before { content:''; position:absolute; left:0; top:0; bottom:0; width:3px; background:#d7e4e6; }.mod-card.is-enabled::before { background:#4d9d8a; }.mod-card.is-changed::before { background:#d4933a; }
.mod-card:hover { transform:translateY(-2px); box-shadow:0 10px 24px rgba(19,48,61,.1); }
.mod-description { margin:7px 0 0; color:#607780; font-size:12px; line-height:1.55; }
.impact-section { margin-top:11px; }.impact-label { display:block; margin-bottom:6px; color:#8a9aa0; font-size:11px; font-weight:700; letter-spacing:.04em; }.impact-section .tag-list { margin-top:0; }
.conflict-box summary { cursor:pointer; list-style:none; }.conflict-box summary::-webkit-details-marker { display:none; }.conflict-box summary::after { content:'⌄'; margin-left:auto; color:#b67c2c; font-size:16px; }.conflict-box[open] summary::after { content:'⌃'; }.conflict-details { margin-top:8px; }
.mod-meta { margin-top:11px; }.tag-list { margin-top:10px; }.conflict-box { margin-top:11px; }
@media (max-width: 760px) { .mods-hero { padding:20px; }.mods-hero::after { display:none; }.library-toolbar { grid-template-columns:1fr; }.scan-import-row { align-items:stretch; flex-direction:column; } }
</style>
