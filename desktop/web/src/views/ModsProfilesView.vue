<script setup>
import { computed, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { api } from '../api'
import { useModWorkspace, modTitle } from './ModsWorkspaceShared'

const message = useMessage()
const { entries, enabled, gamePath, gameVersion, loading, refresh } = useModWorkspace()
const selected = ref([])
const profileName = ref('')
const profiles = ref([])
const preview = ref(null)
const busy = ref(false)
const checkedCount = computed(() => selected.value.length)

async function loadProfiles() { const data = await api('/api/mods/profiles', {}); profiles.value = data.profiles || [] }
async function saveProfile() {
  if (!profileName.value.trim()) return message.warning('请先填写配置名称')
  await api('/api/mods/profiles', { _method: 'save', name: profileName.value.trim(), ids: selected.value, game_version: gameVersion.value.trim() })
  await loadProfiles(); message.success('配置已保存'); profileName.value = ''
}
function useProfile(profile) { selected.value = [...profile.ids] }
async function runPreview() {
  if (!selected.value.length) return message.warning('请至少选择一个 Mod')
  busy.value = true
  try { preview.value = await api('/api/mods/batch/preview', { ids: selected.value, game_path: gamePath.value, game_version: gameVersion.value }) } catch (e) { message.error(e.message || '预览失败') } finally { busy.value = false }
}
async function applyPreview() {
  if (!preview.value) return
  busy.value = true
  try { const result = await api('/api/mods/batch/apply', { ids: selected.value, game_path: gamePath.value, game_version: gameVersion.value, confirmed: true }); message.success(`批量启用完成：${result.results.filter((item) => item.status === 'enabled').length} 个`); preview.value = null; await refresh(gamePath.value) } catch (e) { message.error(e.message || '批量启用失败') } finally { busy.value = false }
}
loadProfiles()
</script>

<template>
  <div class="mod-workspace-page"><header class="workspace-hero"><div><p class="eyebrow">MOD WORKSPACE / PROFILE</p><h1>启用配置</h1><p>保存常用组合，先预览逐项结果，再一次性启用。</p></div><n-tag type="success" round>{{ enabled.length }} 个当前启用</n-tag></header>
    <section class="panel-surface profile-tools"><div class="section-title"><div><p class="eyebrow">SAVED PROFILES</p><h2>配置档</h2></div><span>{{ profiles.length }} 个已保存</span></div><div class="profile-actions"><n-input v-model:value="profileName" placeholder="配置名称，例如：前线支援"/><n-button type="primary" :disabled="!selected.length" @click="saveProfile">保存当前选择</n-button><n-button :loading="busy" :disabled="!selected.length" @click="runPreview">预览批量启用</n-button></div><div v-if="profiles.length" class="saved-list"><button v-for="profile in profiles" :key="profile.name" type="button" class="saved-profile" @click="useProfile(profile)"><strong>{{ profile.name }}</strong><span>{{ profile.ids.length }} 个 Mod</span></button></div></section>
    <section class="panel-surface"><div class="section-title"><div><p class="eyebrow">SELECT MODS</p><h2>选择要启用的 Mod</h2></div><n-tag round>{{ checkedCount }} 个已选</n-tag></div><n-checkbox-group v-model:value="selected" class="mod-check-list"><label v-for="row in entries" :key="row.id" class="mod-check"><n-checkbox :value="row.id"/><span><strong>{{ modTitle(row) }}</strong><small>{{ row.name }} · {{ row.state === 'enabled' ? '当前已启用' : '未启用' }}</small></span></label></n-checkbox-group></section>
    <n-modal v-model:show="preview" preset="card" title="批量启用预览" style="width: min(720px, calc(100vw - 32px))"><div v-if="preview" class="preview-content"><p class="helper">目标目录：{{ preview.target }}</p><div v-for="item in preview.items" :key="item.id" class="preview-row"><div><strong>{{ item.name || item.id }}</strong><span>{{ item.reason }}</span></div><n-tag :type="item.action === 'enable' ? 'success' : item.action === 'confirm' ? 'warning' : 'default'" round>{{ item.action === 'enable' ? '将启用' : item.action === 'confirm' ? '需确认' : '跳过' }}</n-tag></div><div class="preview-footer"><n-button @click="preview = null">取消</n-button><n-button type="primary" :loading="busy" @click="applyPreview">确认批量启用</n-button></div></div></n-modal>
  </div>
</template>

<style scoped>
.mod-workspace-page{display:flex;flex-direction:column;gap:18px;max-width:1280px;padding-bottom:28px}.workspace-hero{display:flex;align-items:center;justify-content:space-between;gap:20px}.eyebrow{margin:0 0 6px;color:#73909e;font-size:11px;font-weight:800;letter-spacing:.12em}.workspace-hero h1{margin:0;color:#152a35;font-size:32px}.workspace-hero p:not(.eyebrow){margin:8px 0 0;color:#6a7d86}.panel-surface{padding:20px 22px;border:1px solid #dce7eb;border-radius:14px;background:#fff}.section-title{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e4ecef;padding-bottom:12px}.section-title h2{margin:0;color:#203640;font-size:18px}.section-title>span{color:#87979d;font-size:12px}.profile-actions{display:flex;gap:10px;margin-top:16px}.profile-actions .n-input{flex:1}.saved-list{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}.saved-profile{display:flex;gap:10px;align-items:center;padding:9px 12px;border:1px solid #dce7eb;border-radius:10px;background:#f7fbfb;color:#203640;cursor:pointer}.saved-profile span{color:#7b8c93;font-size:12px}.mod-check-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:15px}.mod-check{display:flex;gap:10px;align-items:flex-start;padding:13px;border:1px solid #e4ecef;border-radius:10px;cursor:pointer}.mod-check:hover{border-color:#9cc7c0}.mod-check strong,.mod-check small{display:block}.mod-check strong{color:#203640}.mod-check small{margin-top:4px;color:#87979d;font-size:11px;overflow-wrap:anywhere}.preview-content{display:flex;flex-direction:column;gap:10px}.helper{margin:0;color:#6a7d86;font-size:13px}.preview-row{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:11px 0;border-bottom:1px solid #edf2f3}.preview-row strong,.preview-row span{display:block}.preview-row strong{color:#203640}.preview-row span{margin-top:4px;color:#7b8c93;font-size:12px}.preview-footer{display:flex;justify-content:flex-end;gap:10px;margin-top:10px}@media(max-width:760px){.workspace-hero{align-items:flex-start;flex-direction:column}.profile-actions{align-items:stretch;flex-direction:column}.mod-check-list{grid-template-columns:1fr}}
</style>
