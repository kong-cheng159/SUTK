<script setup>
import { onMounted, ref } from 'vue'
import { useDialog, useMessage } from 'naive-ui'
import { api } from '../api'
import { isTauri } from '../tauriPick'

const dialog = useDialog()
const message = useMessage()
const gamePath = ref(localStorage.getItem('sutk-mods-paks') || '')
const gameVersion = ref(localStorage.getItem('sutk-mods-version') || '')
const scannedPath = ref('')
const source = ref('')
const version = ref('')
const entries = ref([])
const unreadable = ref([])
const busy = ref(false)
const stateLabels = { disabled: '未启用', enabled: '已启用', changed: '安装文件有变' }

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

async function load(path = '') {
  const data = await api(`/api/mods${path ? `?game_path=${encodeURIComponent(path)}` : ''}`)
  entries.value = data.mods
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
    <section class="panel-surface mods-form">
      <h2>游戏目录</h2>
      <div class="mods-input-row">
        <n-input v-model:value="gamePath" aria-label="游戏 Paks 目录" placeholder="ProjectA / Content / Paks" />
        <n-button v-if="isTauri()" @click="choose(true)">浏览</n-button>
        <n-button :loading="busy" @click="scan">扫描目录</n-button>
      </div>
      <n-input v-model:value="gameVersion" aria-label="游戏版本" placeholder="游戏版本（选填，按游戏显示填写）" />
      <p class="hint">启停前退出游戏。填写版本后，会与 Mod 声明版本比较。</p>
    </section>
    <section class="panel-surface mods-form">
      <h2>导入本地 Mod</h2>
      <div class="mods-input-row">
        <n-input v-model:value="source" aria-label="Pak 文件路径" placeholder="选择或粘贴 *_P.pak 的完整路径" />
        <n-button v-if="isTauri()" @click="choose(false)">浏览</n-button>
        <n-button type="primary" :disabled="!source.trim() || busy" @click="importPackage">导入</n-button>
      </div>
      <n-input v-model:value="version" aria-label="Mod 适用版本" placeholder="Mod 适用版本（选填）" />
    </section>
    <n-alert v-if="unreadable.length" type="warning">
      以下已安装包无法读取清单，冲突扫描未覆盖它们：{{ unreadable.join('、') }}
    </n-alert>
    <section class="panel-surface mods-form">
      <h2>本地 Mod 库</h2>
      <n-empty v-if="!entries.length" description="还没有导入 Mod" />
      <ul v-else class="mods-list">
        <li v-for="row in entries" :key="row.id">
          <div class="mods-item-head">
            <strong>{{ row.name }}</strong>
            <n-tag size="small" :type="row.state === 'enabled' ? 'success' : row.state === 'changed' ? 'warning' : 'default'">
              {{ stateLabels[row.state] }}
            </n-tag>
            <n-button size="small" :disabled="busy || !scannedPath || scannedPath !== gamePath.trim() || row.state === 'changed'"
              @click="toggle(row)">{{ row.state === 'enabled' ? '停用并备份' : '启用' }}</n-button>
          </div>
          <p class="hint">适用版本 {{ row.version || '未声明' }} · 停用备份 {{ row.backups }} 份</p>
          <p v-if="row.tables.length" class="hint">{{ row.tables.join('、') }}</p>
          <p v-if="row.location" class="hint">安装目录 {{ row.location }}</p>
          <p v-for="conflict in row.conflicts" :key="`installed-${conflict.file}`" class="mods-conflict">
            已安装冲突 {{ conflict.file }} · {{ conflict.paths.join('、') }}
          </p>
          <p v-for="conflict in row.libraryConflicts" :key="`library-${conflict.file}`" class="hint">
            库内资源重叠 {{ conflict.file }} · {{ conflict.paths.join('、') }}
          </p>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.mods-page { display:flex; flex-direction:column; gap:16px; overflow:auto; min-height:0; max-width:1000px; }
.mods-form { display:flex; flex-direction:column; gap:8px; padding:16px; }
.mods-form h2 { margin:0; font-size:16px; }
.mods-input-row, .mods-item-head { display:flex; align-items:center; gap:8px; }
.mods-item-head { flex-wrap:wrap; overflow-wrap:anywhere; }
.mods-item-head strong { margin-inline-end:auto; }
.mods-list { list-style:none; padding:0; margin:0; }
.mods-list li { border-top:1px solid var(--app-border); padding:12px 0; overflow-wrap:anywhere; }
.mods-conflict { margin:4px 0; color:#854b14; }
</style>
