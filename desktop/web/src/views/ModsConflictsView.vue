<script setup>
import { computed, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { api } from '../api'
import { useModWorkspace, modTitle, tableLabel } from './ModsWorkspaceShared'
const message = useMessage()
const { entries, conflicts, unreadable, loading, gamePath, gameVersion, refresh } = useModWorkspace()
const resolving = ref('')
const activeConflicts = computed(() => conflicts.value.filter((row) => row.conflicts?.length))
const libraryOnlyConflicts = computed(() => conflicts.value.filter((row) => !row.conflicts?.length && row.libraryConflicts?.length))
function sourceLabel(row, item) {
  return row.conflicts?.includes(item) ? '已安装目录' : 'Mod 库内'
}
async function resolve(row) {
  resolving.value = row.id
  try {
    const data = await api('/api/mods/conflicts/resolve', { id: row.id, game_path: gamePath.value, game_version: gameVersion.value })
    message.success(`已保留 ${modTitle(row)}，停用 ${data.disabled?.length || 0} 个冲突 Mod`)
    await refresh(gamePath.value)
  } catch (e) { message.error(e.message || '处理冲突失败') } finally { resolving.value = '' }
}
</script>

<template>
  <div class="mod-workspace-page"><header class="workspace-hero"><div><p class="eyebrow">MOD WORKSPACE / SAFETY CHECK</p><h1>冲突检查</h1><p>集中查看安装目录和 Mod 库之间的资源覆盖关系。</p></div><n-button :loading="loading" @click="refresh">重新检查</n-button></header>
    <n-alert v-if="unreadable.length" type="warning" title="有 Pak 无法读取" class="alert">{{ unreadable.join('、') }}</n-alert>
    <section class="panel-surface"><div class="section-title"><div><p class="eyebrow">CONFLICT MATRIX</p><h2>冲突清单</h2></div><div class="conflict-counts"><n-tag v-if="activeConflicts.length" type="warning" round>{{ activeConflicts.length }} 个已安装冲突</n-tag><n-tag v-if="libraryOnlyConflicts.length" type="default" round>{{ libraryOnlyConflicts.length }} 个库内潜在冲突</n-tag><n-tag v-if="!conflicts.length" type="success" round>未发现冲突</n-tag></div></div><n-empty v-if="!conflicts.length" description="当前扫描范围内没有发现资源冲突"/><div v-else class="conflict-list"><article v-for="row in conflicts" :key="row.id"><div class="conflict-head"><strong>{{ modTitle(row) }}</strong><div class="conflict-actions"><n-tag :type="row.conflicts?.length ? 'warning' : 'default'" size="small" round>{{ row.conflicts?.length ? '已安装冲突' : '库内潜在冲突' }}</n-tag><n-button v-if="row.conflicts?.length" size="small" type="primary" :loading="resolving === row.id" :disabled="Boolean(resolving)" @click="resolve(row)">保留此 Mod</n-button></div></div><p v-if="row.conflicts?.length" class="resolve-hint">将优先保留此 Mod，并停用与它冲突的已启用 Mod；停用文件会自动备份。</p><p v-else class="resolve-hint">这些 Mod 尚未同时安装到游戏目录，选择其中一个启用即可；无需处理当前游戏文件。</p><p v-for="item in [...(row.conflicts || []), ...(row.libraryConflicts || [])]" :key="item.file + item.paths.join()"><b>{{ sourceLabel(row, item) }}</b><span class="conflict-file">{{ item.file }}</span><span>{{ item.paths.map(tableLabel).join(' · ') }}</span><em>{{ item.total || item.paths.length }} 项资源</em></p></article></div></section>
    <section class="panel-surface"><div class="section-title"><div><p class="eyebrow">SCAN SCOPE</p><h2>已纳入检查的 Mod</h2></div><span>{{ entries.length }} 个</span></div><div class="scope-tags"><n-tag v-for="row in entries" :key="row.id" :type="row.conflicts?.length || row.libraryConflicts?.length ? 'warning' : 'default'" round>{{ modTitle(row) }}</n-tag></div></section>
  </div>
</template>

<style scoped>
.mod-workspace-page{display:flex;flex-direction:column;gap:18px;max-width:1280px;padding-bottom:28px}.workspace-hero{display:flex;align-items:center;justify-content:space-between;gap:20px}.eyebrow{margin:0 0 6px;color:#73909e;font-size:11px;font-weight:800;letter-spacing:.12em}.workspace-hero h1{margin:0;color:#152a35;font-size:32px}.workspace-hero p:not(.eyebrow){margin:8px 0 0;color:#6a7d86}.panel-surface{padding:20px 22px;border:1px solid #dce7eb;border-radius:14px;background:#fff}.section-title{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e4ecef;padding-bottom:12px}.section-title h2{margin:0;color:#203640;font-size:18px}.section-title>span{color:#87979d;font-size:12px}.conflict-list{display:flex;flex-direction:column}.conflict-list article{padding:15px 0;border-bottom:1px solid #edf2f3}.conflict-list article:last-child{border-bottom:0}.conflict-head{display:flex;align-items:center;justify-content:space-between;gap:12px}.conflict-head strong{color:#203640}.conflict-list p{display:flex;gap:10px;align-items:center;margin:9px 0 0;color:#8a5a21;font-size:12px;overflow-wrap:anywhere}.conflict-list p b{padding:3px 7px;border-radius:6px;background:#fff1d8;font-weight:600}.conflict-file{font-family:ui-monospace,Consolas,monospace}.conflict-list em{margin-left:auto;color:#a37b4b;font-style:normal;white-space:nowrap}.scope-tags{display:flex;flex-wrap:wrap;gap:8px;padding-top:15px}.alert{border-radius:12px}@media(max-width:760px){.workspace-hero{align-items:flex-start;flex-direction:column}.conflict-list p{align-items:flex-start;flex-direction:column;gap:3px}.conflict-list em{margin-left:0}}
.conflict-counts,.conflict-actions{display:flex;align-items:center;gap:8px}.resolve-hint{color:#6a7d86!important;font-size:12px!important}
</style>
