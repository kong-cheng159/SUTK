<script setup>
import { ref } from 'vue'
import { useMessage } from 'naive-ui'
import { api } from '../api'
import { useModWorkspace } from './ModsWorkspaceShared'
const message = useMessage()
const { gamePath, loading } = useModWorkspace()
const backups = ref([])
const busy = ref(false)
async function load() { const data = await api('/api/mods/backups', {}); backups.value = data.backups || [] }
async function restore(row) {
  if (!gamePath.value.trim()) return message.warning('请先在“游戏安装”中配置目标目录')
  busy.value = true
  try { await api('/api/mods/backups', { _method: 'restore', id: row.id, backup: row.backup, game_path: gamePath.value }); message.success(`${row.name} 已恢复`); await load() } catch (e) { message.error(e.message || '恢复失败') } finally { busy.value = false }
}
load()
</script>

<template>
  <div class="mod-workspace-page"><header class="workspace-hero"><div><p class="eyebrow">MOD WORKSPACE / RECOVERY</p><h1>备份恢复</h1><p>查看停用时保留的 Pak 备份，并恢复到当前游戏目录。</p></div><n-button :loading="loading || busy" @click="load">刷新备份</n-button></header><section class="panel-surface"><div class="section-title"><div><p class="eyebrow">BACKUP ARCHIVE</p><h2>可恢复文件</h2></div><n-tag round>{{ backups.length }} 个备份</n-tag></div><n-empty v-if="!backups.length" description="暂无 Mod 备份；停用已启用 Mod 后会自动生成备份"/><div v-else class="backup-list"><div v-for="row in backups" :key="`${row.id}-${row.backup}`" class="backup-row"><div><strong>{{ row.name }}</strong><small>{{ row.backup }} · {{ Math.ceil(row.size / 1024) }} KB</small></div><n-button size="small" type="primary" :loading="busy" @click="restore(row)">恢复到游戏</n-button></div></div></section><n-alert type="warning" title="恢复前请确认游戏已退出">恢复会写入当前配置的 ProjectA / Content / Paks 目录；目标存在同名文件时会停止操作。</n-alert></div>
</template>

<style scoped>
.mod-workspace-page{display:flex;flex-direction:column;gap:18px;max-width:1280px;padding-bottom:28px}.workspace-hero{display:flex;align-items:center;justify-content:space-between;gap:20px}.eyebrow{margin:0 0 6px;color:#73909e;font-size:11px;font-weight:800;letter-spacing:.12em}.workspace-hero h1{margin:0;color:#152a35;font-size:32px}.workspace-hero p:not(.eyebrow){margin:8px 0 0;color:#6a7d86}.panel-surface{padding:20px 22px;border:1px solid #dce7eb;border-radius:14px;background:#fff}.section-title{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e4ecef;padding-bottom:12px}.section-title h2{margin:0;color:#203640;font-size:18px}.backup-list{display:flex;flex-direction:column}.backup-row{display:flex;justify-content:space-between;align-items:center;gap:14px;padding:14px 0;border-bottom:1px solid #edf2f3}.backup-row:last-child{border-bottom:0}.backup-row strong,.backup-row small{display:block}.backup-row strong{color:#203640}.backup-row small{margin-top:4px;color:#87979d;font-family:ui-monospace,Consolas,monospace;font-size:11px}.mod-workspace-page>.n-alert{border-radius:12px}@media(max-width:760px){.workspace-hero{align-items:flex-start;flex-direction:column}.backup-row{align-items:flex-start;flex-direction:column}}
</style>
