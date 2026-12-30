<script setup>
import { dateZhCN, NConfigProvider, NDialogProvider, NMessageProvider, zhCN } from 'naive-ui'
import { themeOverrides } from './theme'
import AppInner from './AppInner.vue'
</script>

<template>
  <n-config-provider :theme-overrides="themeOverrides" :locale="zhCN" :date-locale="dateZhCN">
    <n-dialog-provider>
      <n-message-provider>
        <AppInner />
      </n-message-provider>
    </n-dialog-provider>
  </n-config-provider>
</template>
