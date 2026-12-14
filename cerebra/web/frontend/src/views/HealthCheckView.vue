<template>
  <div class="health-check-view">
    <v-card color="surface" variant="flat" class="iris-hero-card mb-3">
      <v-card-title class="d-flex align-center iris-section-title">
        <v-icon icon="mdi-stethoscope" color="primary" class="mr-2" />
        配置体检
        <v-spacer />
        <v-btn
          color="primary"
          variant="tonal"
          size="small"
          prepend-icon="mdi-refresh"
          :loading="loading"
          @click="loadData"
        >
          重新检查
        </v-btn>
      </v-card-title>
      <v-card-text class="pt-0">
        <div class="text-body-2 text-medium-emphasis">
          检查功能之间、功能与宿主设置之间是否存在<b>冲突或无效配置</b>。
          这类问题不会报错，只会让功能「看起来开着，实际没生效」，最难排查。
        </div>
      </v-card-text>
    </v-card>

    <!-- 错误 -->
    <v-alert
      v-if="errorText"
      type="error"
      variant="tonal"
      density="compact"
      class="mb-3"
    >
      {{ errorText }}
    </v-alert>

    <!-- 总览 -->
    <v-card v-if="!loading && !errorText" color="surface" variant="flat" class="iris-card mb-3">
      <v-card-text class="d-flex align-center flex-wrap ga-4">
        <v-icon
          :icon="result?.ok ? 'mdi-check-circle' : 'mdi-alert-circle'"
          :color="result?.ok ? 'success' : 'error'"
          size="36"
        />
        <div>
          <div class="text-subtitle-1 font-weight-medium">
            {{ result?.ok ? '未发现阻断性问题' : '发现需要处理的冲突' }}
          </div>
          <div class="text-caption text-medium-emphasis">
            {{ summaryText }}
          </div>
        </div>
        <v-spacer />
        <div class="d-flex ga-2">
          <v-chip v-if="counts.error" color="error" variant="tonal" size="small">
            错误 {{ counts.error }}
          </v-chip>
          <v-chip v-if="counts.warning" color="warning" variant="tonal" size="small">
            警告 {{ counts.warning }}
          </v-chip>
          <v-chip v-if="counts.info" color="info" variant="tonal" size="small">
            提示 {{ counts.info }}
          </v-chip>
        </div>
      </v-card-text>
    </v-card>

    <!-- 宿主设置不可读时说明 -->
    <v-alert
      v-if="result && result.host_settings_available === false"
      type="info"
      variant="tonal"
      density="compact"
      class="mb-3"
    >
      未能读取 AstrBot 平台设置，与宿主相关的检查已降级为「无法确认」。
      请手动确认平台设置中的「只 @ 机器人是否触发等待」等开关。
    </v-alert>

    <!-- 无问题 -->
    <v-card
      v-if="!loading && result && result.findings.length === 0"
      color="surface"
      variant="flat"
      class="iris-card"
    >
      <v-card-text class="text-center py-8">
        <v-icon icon="mdi-emoticon-happy-outline" color="success" size="48" />
        <div class="text-body-1 mt-3">配置一切正常</div>
        <div class="text-caption text-medium-emphasis mt-1">
          当前配置组合没有发现冲突
        </div>
      </v-card-text>
    </v-card>

    <!-- 问题列表 -->
    <v-card
      v-for="finding in result?.findings || []"
      :key="finding.rule_id"
      color="surface"
      variant="flat"
      class="iris-card mb-3 finding-card"
      :class="`finding-${finding.severity}`"
    >
      <v-card-item>
        <template #prepend>
          <v-avatar :color="severityColor(finding.severity)" variant="tonal" size="36">
            <v-icon :icon="severityIcon(finding.severity)" size="20" />
          </v-avatar>
        </template>
        <v-card-title class="text-body-1">
          {{ finding.title }}
        </v-card-title>
        <v-card-subtitle class="text-caption">
          {{ severityLabel(finding.severity) }} · {{ finding.rule_id }}
        </v-card-subtitle>
      </v-card-item>

      <v-card-text>
        <div class="text-body-2 mb-3">{{ finding.detail }}</div>

        <div v-if="finding.suggestion" class="d-flex align-start ga-2 mb-3">
          <v-icon icon="mdi-lightbulb-on-outline" color="warning" size="18" class="mt-1" />
          <div class="text-body-2">{{ finding.suggestion }}</div>
        </div>

        <div v-if="finding.keys.length" class="mt-2">
          <div class="text-caption text-medium-emphasis mb-1">涉及的配置项：</div>
          <div class="d-flex flex-wrap ga-2">
            <v-chip
              v-for="key in finding.keys"
              :key="key"
              size="small"
              variant="outlined"
              color="on-surface-variant"
              class="config-key-chip"
            >
              <v-icon icon="mdi-cog-outline" size="14" start />
              {{ key }}
            </v-chip>
          </div>
          <div class="text-caption text-medium-emphasis mt-2">
            这些配置项在当前组合下不会生效或会互相抵消，已在下方「配置状态」中置灰。
            请到 AstrBot 插件配置页调整。
          </div>
        </div>
      </v-card-text>
    </v-card>

    <!-- 配置状态：被冲突影响的项置灰 -->
    <v-card
      v-if="result && configRows.length"
      color="surface"
      variant="flat"
      class="iris-card mt-4"
    >
      <v-card-item>
        <template #prepend>
          <v-icon icon="mdi-tune-variant" color="primary" />
        </template>
        <v-card-title class="text-body-1">配置状态</v-card-title>
        <v-card-subtitle class="text-caption">
          灰色项表示当前组合下无效或不生效
        </v-card-subtitle>
      </v-card-item>
      <v-card-text>
        <div
          v-for="row in configRows"
          :key="row.key"
          class="config-row d-flex align-center ga-3 py-2"
          :class="{ 'config-row-disabled': row.disabled }"
        >
          <v-switch
            :model-value="row.value"
            :disabled="row.disabled"
            :color="row.disabled ? 'on-surface-variant' : 'primary'"
            density="compact"
            hide-details
            readonly
            class="flex-grow-0"
          />
          <div class="flex-grow-1">
            <div class="text-body-2">{{ row.label }}</div>
            <div class="text-caption config-key-chip text-medium-emphasis">{{ row.key }}</div>
          </div>
          <v-chip
            v-if="row.disabled"
            size="x-small"
            variant="tonal"
            color="on-surface-variant"
          >
            不生效
          </v-chip>
        </div>
      </v-card-text>
    </v-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  getConfigHealth,
  type ConfigHealthResult,
  type FindingSeverity
} from '@/api/healthCheck'

const loading = ref(false)
const result = ref<ConfigHealthResult | null>(null)
const errorText = ref('')

const counts = computed(() => result.value?.counts || { error: 0, warning: 0, info: 0 })

const summaryText = computed(() => {
  const c = counts.value
  if (!c.error && !c.warning && !c.info) return '所有检查项均通过'
  const parts: string[] = []
  if (c.error) parts.push(`${c.error} 个错误`)
  if (c.warning) parts.push(`${c.warning} 个警告`)
  if (c.info) parts.push(`${c.info} 个提示`)
  return parts.join('，')
})

const severityColor = (s: FindingSeverity) =>
  ({ error: 'error', warning: 'warning', info: 'info' })[s] || 'grey'

const severityIcon = (s: FindingSeverity) =>
  ({
    error: 'mdi-close-circle-outline',
    warning: 'mdi-alert-outline',
    info: 'mdi-information-outline'
  })[s] || 'mdi-help'

const severityLabel = (s: FindingSeverity) =>
  ({ error: '错误', warning: '警告', info: '提示' })[s] || s

/** 需要展示状态的配置项（键 -> 中文名） */
const CONFIG_LABELS: Record<string, string> = {
  'context_control.enable_conversation_cleanup': '启用上下文接管',
  'l1_buffer.enable': '启用 L1 上下文缓冲',
  'extras.pure_at_reply.enable': '启用纯 @ 回复接管',
  'proactive.enabled': '启用主动回复',
  'proactive.proactive_enabled': '启用主动发起话题',
  'proactive.private_enabled': '启用私聊主动消息',
  'proactive.stats_enabled': '启用决策统计',
  'emotion.enable': '启用情绪中枢',
  'emotion.inject': '注入情绪状态',
  'emotion.idle_check': '启用空闲发酵',
  'emotion.debug': '情绪调试日志',
  'kb.enable': '启用知识层',
  'kb.note_degraded': '降级时注明覆盖缺口',
  'l1_buffer.image_parsing.enable': '启用图片解析',
  'l1_buffer.image_parsing.provider': '图片解析模型 Provider'
}

/** 被冲突影响、应置灰的键 */
const disabledKeys = computed(() => {
  const keys = new Set<string>()
  for (const finding of result.value?.findings || []) {
    // info 只是提示，不置灰
    if (finding.severity === 'info') continue
    for (const key of finding.keys) keys.add(key)
  }
  return keys
})

/** 配置状态行 */
const configRows = computed(() => {
  const snapshot = result.value?.config_snapshot || {}
  return Object.entries(CONFIG_LABELS)
    .filter(([key]) => key in snapshot)
    .map(([key, label]) => ({
      key,
      label,
      value: Boolean(snapshot[key]),
      disabled: disabledKeys.value.has(key)
    }))
})

const loadData = async () => {
  loading.value = true
  errorText.value = ''
  try {
    result.value = await getConfigHealth()
  } catch (e: any) {
    errorText.value = e?.message || '配置体检失败'
    result.value = null
  } finally {
    loading.value = false
  }
}

onMounted(loadData)
</script>

<style scoped>
.finding-card {
  border-left: 3px solid transparent;
}

.finding-error {
  border-left-color: rgb(var(--v-theme-error));
}

.finding-warning {
  border-left-color: rgb(var(--v-theme-warning));
}

.finding-info {
  border-left-color: rgb(var(--v-theme-info));
}

.config-key-chip {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 0.75rem;
}

.config-row {
  border-bottom: 1px solid rgba(var(--v-theme-on-surface), 0.06);
}

.config-row:last-child {
  border-bottom: none;
}

/* 被冲突影响的项：整体降透明度 + 名称划掉，表达「当前不生效」 */
.config-row-disabled {
  opacity: 0.45;
}

.config-row-disabled .text-body-2 {
  text-decoration: line-through;
  text-decoration-color: rgba(var(--v-theme-on-surface), 0.4);
}
</style>
