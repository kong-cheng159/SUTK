<script setup>
import { useMessage } from 'naive-ui'
import { isTauri } from '../tauriPick'
import { useModWorkspace } from './ModsWorkspaceShared'
const message = useMessage()
const { gamePath, gameVersion, entries, loading, refresh, rememberPath } = useModWorkspace()
async function choose() {
  try { const { open } = await import('@tauri-apps/plugin-dialog'); const path = await open({ directory: true, title: '选择游戏 ProjectA / Content / Paks' }); if (typeof path === 'string') gamePath.value = path } catch (e) { message.error(e.message || '无法打开文件选择器') }
}
async function scan() { rememberPath(); await refresh(gamePath.value.trim()); message.success('已完成游戏目录扫描') }
</script>

<template>
  <div class="mod-workspace-page"><header class="workspace-hero"><div><p class="eyebrow">MOD WORKSPACE / GAME TARGET</p><h1>游戏安装</h1><p>设置 Pak 目标目录，所有启用操作都会写入这里。</p></div><n-tag :type="gamePath ? 'success' : 'default'" round>{{ gamePath ? '已配置目录' : '尚未配置' }}</n-tag></header>
    <section class="panel-surface install-panel"><div class="section-title"><div><p class="eyebrow">TARGET DIRECTORY</p><h2>连接游戏目录</h2></div><span>当前库内 {{ entries.length }} 个 Mod</span></div><div class="input-row"><n-input v-model:value="gamePath" aria-label="游戏 Paks 目录" placeholder="ProjectA / Content / Paks"/><n-button v-if="isTauri()" @click="choose">浏览</n-button><n-button type="primary" :loading="loading" @click="scan">扫描并保存</n-button></div><div class="version-row"><n-input v-model:value="gameVersion" aria-label="游戏版本" placeholder="游戏版本（选填）"/><span>填写后，启用时会自动校验 Mod 适用版本。</span></div><n-alert type="warning" title="操作前请退出游戏">避免 Pak 被占用；扫描不会修改游戏文件。</n-alert></section>
  </div>
</template>

<style scoped>
.mod-workspace-page{display:flex;flex-direction:column;gap:18px;max-width:1280px;padding-bottom:28px}.workspace-hero{display:flex;align-items:center;justify-content:space-between;gap:20px}.eyebrow{margin:0 0 6px;color:#73909e;font-size:11px;font-weight:800;letter-spacing:.12em}.workspace-hero h1{margin:0;color:#152a35;font-size:32px}.workspace-hero p:not(.eyebrow){margin:8px 0 0;color:#6a7d86}.panel-surface{padding:20px 22px;border:1px solid #dce7eb;border-radius:14px;background:#fff}.section-title{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e4ecef;padding-bottom:12px}.section-title h2{margin:0;color:#203640;font-size:18px}.section-title>span{color:#87979d;font-size:12px}.input-row{display:flex;gap:10px;margin-top:16px}.input-row .n-input{min-width:0;flex:1}.version-row{display:flex;align-items:center;gap:12px;margin-top:12px}.version-row .n-input{max-width:360px}.version-row span{color:#6a7d86;font-size:12px}.install-panel .n-alert{margin-top:16px;border-radius:12px}@media(max-width:760px){.workspace-hero{align-items:flex-start;flex-direction:column}.input-row,.version-row{align-items:stretch;flex-direction:column}.version-row .n-input{max-width:none}}
</style>
