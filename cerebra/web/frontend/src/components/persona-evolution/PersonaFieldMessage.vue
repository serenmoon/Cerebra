<template>
  <span class="persona-field-message" :class="{ 'persona-field-message--error': error }">
    <v-icon
      v-if="error"
      icon="mdi-alert-circle-outline"
      size="14"
      class="persona-field-message__icon"
      aria-hidden="true"
    />
    <span class="persona-field-message__text">{{ message }}</span>
  </span>
</template>

<script setup lang="ts">
/**
 * 字段下方 supporting text / error-messages 的统一呈现：
 * 错误态沿用 Vuetify 的 error 色（由 .v-input--error .v-messages 提供），并带一个告警图标；
 * 普通提示只显示文字，视觉弱化为 medium-emphasis。
 */
defineProps<{
  message: string
  error?: boolean
}>()
</script>

<style scoped>
.persona-field-message {
  display: inline-flex;
  align-items: flex-start;
  gap: 4px;
  max-width: 100%;
  font-size: 12px;
  line-height: 1.5;
  letter-spacing: 0.01em;
  text-align: left;
}
.persona-field-message__icon {
  flex: 0 0 auto;
  margin-top: 1px;
  color: inherit !important;
  opacity: 1 !important;
}
.persona-field-message__text {
  min-width: 0;
  overflow-wrap: anywhere;
  text-wrap: pretty;
}
.persona-field-message--error {
  font-weight: 500;
}
</style>
