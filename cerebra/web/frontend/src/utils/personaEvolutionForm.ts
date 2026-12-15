/**
 * 人格自迭代 · 迭代任务对话框的表单规则（纯函数，便于单测）。
 *
 * 校验口径与后端保持一致：
 * - cerebra/persona_evolution/storage.py  validate_scope_ids（scope id 长度/条数/空值）
 * - cerebra/web/routes/persona_evolution.py  _validate_edit_fields（数值范围、名称/目标/Provider 长度）
 *
 * 这里只做前端可读的预处理与可执行的中文文案，最终仍由后端校验兜底。
 */

/** 单个 scope id（群 ID / 用户 ID）的最大长度，对应后端 storage.MAX_SCOPE_ID_LEN */
export const SCOPE_ID_MAX_LEN = 256
/** 单个 scope 列表的最大条数，对应后端 storage.MAX_SCOPE_ITEMS */
export const SCOPE_MAX_ITEMS = 100
/** 任务名称最大长度，对应后端 routes._MAX_NAME_LEN */
export const NAME_MAX_LEN = 64
/** 自定义迭代方向最大长度，对应后端 routes._MAX_GOAL_LEN */
export const CUSTOM_GOAL_MAX_LEN = 500
/** Provider ID 最大长度，对应后端 routes._MAX_ID_LEN */
export const PROVIDER_ID_MAX_LEN = 128
/** 保护片段最大条数 / 单条最大长度，对应后端 routes._MAX_FRAGMENTS / _MAX_FRAGMENT_LEN */
export const PROTECTED_FRAGMENTS_MAX = 20
export const PROTECTED_FRAGMENT_MAX_LEN = 200
/** 自动触发新增有效消息数的范围，对应后端 _int_range(..., 1, 100000, 100) */
export const TRIGGER_SAMPLE_COUNT_MIN = 1
export const TRIGGER_SAMPLE_COUNT_MAX = 100000
/** 两次成功迭代最短间隔（小时）的范围，对应后端 _int_range(..., 1, 720, 24) */
export const MIN_INTERVAL_HOURS_MIN = 1
export const MIN_INTERVAL_HOURS_MAX = 720

/** 私聊语料在 style_samples.group_id 中的会话键前缀（不是群）。 */
export const PRIVATE_SCOPE_PREFIX = 'private:'

export type ScopeKind = 'group' | 'user'

/** 来源范围的显式模式：全部（不提交 ID 限制）或仅指定（必须至少选一个）。 */
export type ScopeMode = 'all' | 'specified'

/** 旧任务私聊来源迁移时用户显式选择的三档处理方式。 */
export type LegacyPrivateChoice = 'keep' | 'all_private' | 'drop'

/** 对话框里可能出现字段级错误的字段，顺序即「保存校验失败时滚动并聚焦」的优先级。 */
export const PERSONA_FORM_FIELDS = [
  'persona_id',
  'name',
  'custom_goal',
  'full_prompt',
  'source_group_ids',
  'source_user_ids',
  'trigger_sample_count',
  'min_interval_hours',
  'protected_fragments',
  'provider_id',
  'reviewer_provider_id'
] as const

export type PersonaFormField = (typeof PERSONA_FORM_FIELDS)[number]

/** 输入时/失焦即就地反馈的字段（其余字段在首次提交后才展示错误，避免空表单一打开就飘红）。 */
export const LIVE_VALIDATED_FIELDS: ReadonlySet<PersonaFormField> = new Set<PersonaFormField>([
  'source_group_ids',
  'source_user_ids',
  'trigger_sample_count',
  'min_interval_hours',
  'protected_fragments',
  'provider_id',
  'reviewer_provider_id'
])

/** 是否是私聊会话键（private:<umo>）。后端按 LIKE 'private:%' 匹配，SQLite 对 ASCII 不区分大小写。 */
export function isPrivateScopeKey(value: unknown): boolean {
  return typeof value === 'string' && value.trim().toLowerCase().startsWith(PRIVATE_SCOPE_PREFIX)
}

export interface SplitScopeResult {
  /** 真实群 / 用户 ID（去空白、去重，保持原顺序） */
  groups: string[]
  /** 旧任务误存在 source_group_ids 里的 private: 私聊会话键 */
  privateKeys: string[]
}

/**
 * 把 scope id 列表拆成「真实 ID」与「私聊会话键」。
 * 不丢弃 private: 值——调用方需要把它们交给迁移说明，而不是静默删除。
 */
export function splitScopeIds(ids: readonly unknown[] | null | undefined): SplitScopeResult {
  const groups: string[] = []
  const privateKeys: string[] = []
  const seenGroups = new Set<string>()
  const seenPrivate = new Set<string>()
  for (const raw of ids ?? []) {
    if (typeof raw !== 'string') continue
    const id = raw.trim()
    if (!id) continue
    if (isPrivateScopeKey(id)) {
      if (!seenPrivate.has(id)) {
        seenPrivate.add(id)
        privateKeys.push(id)
      }
    } else if (!seenGroups.has(id)) {
      seenGroups.add(id)
      groups.push(id)
    }
  }
  return { groups, privateKeys }
}

export interface LegacyScopeMigration extends SplitScopeResult {
  /** 旧任务原本的 include_private 开关；迁移本身不擅自修改，由用户在迁移选项里显式决定 */
  includePrivate: boolean
}

/**
 * 旧任务的 source_group_ids 里可能残留 private:<umo> 私聊键。
 * 打开编辑时把它们分流到独立的「旧私聊来源」区域，不混回群 chips。
 *
 * 注意：这里不再因为存在私聊键就自动把 include_private 设为 true——
 * 那会把「只学这 N 个私聊会话」直接扩成「全部私聊」。是否扩围/放弃私聊
 * 由调用方通过 LegacyPrivateChoice 让用户显式选择（默认 keep 保留原范围）。
 */
export function migrateLegacyScope(
  ids: readonly unknown[] | null | undefined,
  includePrivate: boolean
): LegacyScopeMigration {
  const { groups, privateKeys } = splitScopeIds(ids)
  return {
    groups,
    privateKeys,
    includePrivate: Boolean(includePrivate)
  }
}

export interface LegacyScopePayload {
  /** 提交给后端的 source_group_ids：① keep 时原样带回旧私聊键；②③ 仅真实群 */
  source_group_ids: string[]
  /** 提交给后端的 include_private */
  include_private: boolean
}

/**
 * 按用户在迁移选项里的显式选择，计算实际提交的群来源与 include_private。
 *
 * - keep（默认）：保留原范围——真实群 + 旧私聊键原样提交，include_private 保持旧值；
 * - all_private：改为学习全部已采集私聊——include_private=true，移除旧私聊键；
 * - drop：不再学习私聊——include_private=false，移除旧私聊键。
 *
 * groups 只应包含当前群范围模式产出的真实群（「全部群聊」时为 []），
 * privateKeys 是打开编辑时分流出来的旧 private: 键。
 */
export function resolveLegacyScopePayload(
  choice: LegacyPrivateChoice,
  originalIncludePrivate: boolean,
  groups: readonly string[],
  privateKeys: readonly string[]
): LegacyScopePayload {
  const unique = (items: readonly string[]) => [...new Set(items.map(item => String(item).trim()).filter(Boolean))]
  const realGroups = unique(groups).filter(group => !isPrivateScopeKey(group))
  const legacyKeys = unique(privateKeys).filter(isPrivateScopeKey)
  if (choice === 'keep') {
    return {
      source_group_ids: [...realGroups, ...legacyKeys],
      include_private: Boolean(originalIncludePrivate)
    }
  }
  if (choice === 'all_private') {
    return { source_group_ids: realGroups, include_private: true }
  }
  return { source_group_ids: realGroups, include_private: false }
}

/**
 * 打开编辑时按已保存的真实 ID 还原来源范围模式。
 * 群的判定必须忽略旧 private: 键（它们由迁移选项单独管理，不算「仅指定群」的成员）。
 */
export function restoreScopeMode(
  ids: readonly unknown[] | null | undefined,
  options?: { ignorePrivateKeys?: boolean }
): ScopeMode {
  const list = Array.isArray(ids) ? ids : []
  const hasRealId = list.some(item => {
    if (typeof item !== 'string') return false
    const id = item.trim()
    if (!id) return false
    if (options?.ignorePrivateKeys && isPrivateScopeKey(id)) return false
    return true
  })
  return hasRealId ? 'specified' : 'all'
}

/**
 * 保存时按范围模式产出真实 ID 数组：全部 → []（不限制），仅指定 → 去空白去重后的选中 ID。
 * 旧私聊键由 resolveLegacyScopePayload 单独追加，不在这里混入。
 */
export function resolveScopeIdsForSubmit(
  mode: ScopeMode,
  ids: readonly unknown[] | null | undefined
): string[] {
  if (mode === 'all') return []
  const list = Array.isArray(ids) ? ids : []
  return [...new Set(list.map(item => (item === null || item === undefined ? '' : String(item).trim())).filter(Boolean))]
}

function shortenForMessage(value: string, max = 36): string {
  return value.length > max ? `${value.slice(0, max)}…` : value
}

/**
 * 校验学习来源群 / 学习来源用户，返回可直接展示在字段下方的可执行中文错误。
 * - mode=all：范围明确为全部，不提交、也不校验隐藏的已选 ID；
 * - mode=specified：必须至少有一个有效 ID，再按原因校验空白值、私聊键、超长、条数过多。
 */
export function validateScopeField(
  kind: ScopeKind,
  ids: readonly unknown[] | null | undefined,
  mode: ScopeMode
): string[] {
  if (mode === 'all') return []
  const label = kind === 'group' ? '学习来源群' : '学习来源用户'
  const unit = kind === 'group' ? '群 ID' : '用户 ID'
  const list = Array.isArray(ids) ? ids : []
  const normalized = list.map(item => (item === null || item === undefined ? '' : String(item).trim()))
  const errors: string[] = []
  const usable = normalized.filter(Boolean)

  if (usable.length === 0) {
    return [
      kind === 'group'
        ? '群范围已选择「仅指定群」，但还没有添加任何群。请至少选择一个群，或把范围切换为「全部群聊」。'
        : '用户范围已选择「仅指定用户」，但还没有添加任何用户。请至少选择一个用户，或把范围切换为「全部用户」。'
    ]
  }

  if (normalized.some(value => value.length === 0)) {
    errors.push(
      kind === 'group'
        ? '学习来源群不能包含空白标签：请移除空白项；如需学习全部群聊，请把群范围切换为「全部群聊」。'
        : '学习来源用户不能包含空白标签：请移除空白项；如需学习全部用户，请把用户范围切换为「全部用户」。'
    )
  }

  const privateCount = normalized.filter(isPrivateScopeKey).length
  if (privateCount > 0) {
    errors.push(
      kind === 'group'
        ? `检测到 ${privateCount} 个私聊会话键（以 private: 开头）：私聊不是群，不能放进「学习来源群」。请移除这些标签；需要学习私聊语料时，请勾选下方的「包含私聊语料」。`
        : `检测到 ${privateCount} 个私聊会话键（以 private: 开头）：「学习来源用户」只接受用户 ID，请移除这些标签。`
    )
  }

  const oversized = normalized.filter(value => value.length > SCOPE_ID_MAX_LEN)
  if (oversized.length === 1) {
    errors.push(
      `${unit}「${shortenForMessage(oversized[0])}」超出长度上限：当前 ${oversized[0].length} 个字符，最多 ${SCOPE_ID_MAX_LEN} 个字符。请缩短或移除该标签。`
    )
  } else if (oversized.length > 1) {
    errors.push(
      `有 ${oversized.length} 个${unit}超出长度上限（单个最多 ${SCOPE_ID_MAX_LEN} 个字符）。请缩短或移除这些标签。`
    )
  }

  const uniqueCount = new Set(usable).size
  if (uniqueCount > SCOPE_MAX_ITEMS) {
    errors.push(
      `${label}最多 ${SCOPE_MAX_ITEMS} 个，当前 ${uniqueCount} 个。请移除 ${uniqueCount - SCOPE_MAX_ITEMS} 个标签。`
    )
  }

  return errors
}

export interface IntegerRangeOptions {
  label: string
  min: number
  max: number
  unit: string
}

/**
 * 数字字段的范围校验（输入时 / 失焦实时调用）。
 * 同时接受 number 与 v-model.number 尚未转换完成的数字字符串；空值单独提示「不能为空」。
 */
export function validateIntegerRange(value: unknown, options: IntegerRangeOptions): string | null {
  const { label, min, max, unit } = options
  const rangeText = `${min}–${max} ${unit}`
  const expected = `请输入 ${rangeText}之间的整数`

  if (value === '' || value === null || value === undefined) {
    return `${label}不能为空：${expected}。`
  }

  let numeric: number
  if (typeof value === 'number') {
    numeric = value
  } else {
    const text = String(value).trim()
    if (!text) return `${label}不能为空：${expected}。`
    numeric = Number(text)
  }

  if (!Number.isFinite(numeric)) {
    return `${label}必须是数字：${expected}。`
  }
  if (!Number.isInteger(numeric)) {
    return `${label}必须为整数：${expected}。`
  }
  if (numeric < min) {
    return `${label}不能小于 ${min} ${unit}，当前为 ${numeric} ${unit}。${expected}。`
  }
  if (numeric > max) {
    return `${label}不能大于 ${max} ${unit}，当前为 ${numeric} ${unit}。${expected}。`
  }
  return null
}

/** 校验保护片段（自由文本标签）：空白项、条数、单条长度。 */
export function validateProtectedFragments(items: readonly unknown[] | null | undefined): string[] {
  const list = Array.isArray(items) ? items : []
  const normalized = list.map(item => (item === null || item === undefined ? '' : String(item).trim()))
  const errors: string[] = []

  if (normalized.some(value => value.length === 0)) {
    errors.push('保护片段不能包含空白项：请移除空白标签；不需要保护片段时留空即可。')
  }

  const tooLong = normalized.filter(value => value.length > PROTECTED_FRAGMENT_MAX_LEN)
  if (tooLong.length > 0) {
    errors.push(
      `有 ${tooLong.length} 条保护片段超出长度上限（单条最多 ${PROTECTED_FRAGMENT_MAX_LEN} 个字符）。请缩短或移除超长片段。`
    )
  }

  const uniqueCount = new Set(normalized.filter(Boolean)).size
  if (uniqueCount > PROTECTED_FRAGMENTS_MAX) {
    errors.push(
      `保护片段最多 ${PROTECTED_FRAGMENTS_MAX} 条，当前 ${uniqueCount} 条。请移除 ${uniqueCount - PROTECTED_FRAGMENTS_MAX} 条。`
    )
  }
  return errors
}

export interface ProviderRoutingSummary {
  customized: boolean
  /** 折叠面板标题上的状态徽标：沿用默认 / 沿用模块配置 / 已自定义 / 读取中 / 状态未知 / LLMManager 不可用 / 无默认 Provider */
  badge: string
  /** 生成 / 审查两个阶段各自实际生效的 Provider 说明 */
  generation: string
  review: string
  summary: string
  generationSource: ProviderRoutingSource
  reviewSource: ProviderRoutingSource
}

/** provider-info 的读取状态：loading=请求中；unknown=接口失败/尚未取得；ready=已取得后端数据 */
export type ProviderLoadState = 'loading' | 'unknown' | 'ready'

/** 某一阶段实际生效 Provider 的来源（用于单测与状态徽标判断） */
export type ProviderRoutingSource =
  | 'task'
  | 'inherited_generation'
  | 'module_config'
  | 'host_default'
  | 'loading'
  | 'unknown'
  | 'unavailable'
  | 'no_default'

export interface ProviderRoutingInfo {
  loadState: ProviderLoadState
  /** 宿主 LLMManager 是否可用（仅 loadState=ready 时有意义） */
  available: boolean
  /** 宿主默认对话 Provider ID */
  defaultProviderId: string | null
  /** 模块配置 persona_evolution.provider */
  moduleProviderId: string | null
  /** 模块配置 persona_evolution.review_provider */
  moduleReviewProviderId: string | null
}

export const UNKNOWN_PROVIDER_ROUTING_INFO: ProviderRoutingInfo = {
  loadState: 'unknown',
  available: false,
  defaultProviderId: null,
  moduleProviderId: null,
  moduleReviewProviderId: null
}

export interface ProviderStageRouting {
  providerId: string | null
  source: ProviderRoutingSource
  label: string
}

function cleanProviderId(value: string | null | undefined): string | null {
  return typeof value === 'string' && value.trim() ? value.trim() : null
}

function describeHostFallback(
  stage: '生成' | '审查',
  info: ProviderRoutingInfo
): ProviderStageRouting {
  if (info.loadState === 'loading') {
    return { providerId: null, source: 'loading', label: `${stage}：读取中…` }
  }
  if (info.loadState === 'unknown') {
    return { providerId: null, source: 'unknown', label: `${stage}：状态未知` }
  }
  if (!info.available) {
    return { providerId: null, source: 'unavailable', label: `${stage}：LLMManager 不可用` }
  }
  const hostDefault = cleanProviderId(info.defaultProviderId)
  if (hostDefault) {
    return { providerId: hostDefault, source: 'host_default', label: `${stage}：沿用默认（${hostDefault}）` }
  }
  return { providerId: null, source: 'no_default', label: `${stage}：LLMManager 已可用但无默认 Provider` }
}

/**
 * 生成实际生效路由：任务生成值 ∥ persona_evolution.provider ∥ 宿主默认。
 * 前两者是显式配置，即使宿主 LLMManager 不可用也能给出配置目标；
 * 只有回退到宿主默认时才需要区分读取中 / 未知 / LLMManager 不可用 / 已可用但无默认。
 */
export function resolveGenerationRouting(
  generationProviderId: string | null | undefined,
  info: ProviderRoutingInfo
): ProviderStageRouting {
  const taskValue = cleanProviderId(generationProviderId)
  if (taskValue) return { providerId: taskValue, source: 'task', label: `生成：已自定义（${taskValue}）` }
  const moduleValue = cleanProviderId(info.moduleProviderId)
  if (moduleValue) {
    return { providerId: moduleValue, source: 'module_config', label: `生成：沿用模块配置（${moduleValue}）` }
  }
  return describeHostFallback('生成', info)
}

/**
 * 审查实际生效路由：任务审查值 ∥ 任务生成值 ∥ persona_evolution.review_provider ∥ 宿主默认。
 * 后端实际调用 reviewer 时 provider_id = reviewer_provider_id or provider_id or None，
 * 参数优先于模块 review_provider 配置，所以只指定生成时复核沿用生成 Provider。
 */
export function resolveReviewRouting(
  reviewerProviderId: string | null | undefined,
  generationProviderId: string | null | undefined,
  info: ProviderRoutingInfo
): ProviderStageRouting {
  const taskReview = cleanProviderId(reviewerProviderId)
  if (taskReview) return { providerId: taskReview, source: 'task', label: `审查：已自定义（${taskReview}）` }
  const taskGeneration = cleanProviderId(generationProviderId)
  if (taskGeneration) {
    return {
      providerId: taskGeneration,
      source: 'inherited_generation',
      label: `审查：沿用生成 Provider（${taskGeneration}）`
    }
  }
  const moduleReview = cleanProviderId(info.moduleReviewProviderId)
  if (moduleReview) {
    return { providerId: moduleReview, source: 'module_config', label: `审查：沿用模块配置（${moduleReview}）` }
  }
  return describeHostFallback('审查', info)
}

/**
 * Provider 折叠面板标题上的状态摘要：不能只说「沿用模块配置」，
 * 要按生成 / 审查各自实际路由口径展示生效值或真实状态。
 */
export function summarizeProviderRouting(
  providerId: string | null | undefined,
  reviewerProviderId: string | null | undefined,
  info: ProviderRoutingInfo = UNKNOWN_PROVIDER_ROUTING_INFO
): ProviderRoutingSummary {
  const generationCustom = Boolean(cleanProviderId(providerId))
  const reviewCustom = Boolean(cleanProviderId(reviewerProviderId))
  const customized = generationCustom || reviewCustom
  const generationStage = resolveGenerationRouting(providerId, info)
  const reviewStage = resolveReviewRouting(reviewerProviderId, providerId, info)
  let badge: string
  if (generationCustom && reviewCustom) badge = '已自定义'
  else if (generationCustom) badge = '已自定义 · 生成'
  else if (reviewCustom) badge = '已自定义 · 审查'
  else if (generationStage.source === 'module_config' || reviewStage.source === 'module_config') badge = '沿用模块配置'
  else if (generationStage.source === 'host_default' || reviewStage.source === 'host_default') badge = '沿用默认'
  else if (generationStage.source === 'loading' || reviewStage.source === 'loading') badge = '读取中'
  else if (generationStage.source === 'unknown' || reviewStage.source === 'unknown') badge = '状态未知'
  else if (generationStage.source === 'unavailable' || reviewStage.source === 'unavailable') badge = 'LLMManager 不可用'
  else badge = '无默认 Provider'
  return {
    customized,
    badge,
    generation: generationStage.label,
    review: reviewStage.label,
    summary: `${generationStage.label} · ${reviewStage.label}`,
    generationSource: generationStage.source,
    reviewSource: reviewStage.source
  }
}

export interface ServerFieldError {
  field: PersonaFormField
  message: string
}

const SERVER_FIELD_PATTERNS: Array<[PersonaFormField, RegExp]> = [
  ['reviewer_provider_id', /\breviewer_provider_id\b/],
  ['provider_id', /\bprovider_id\b/],
  ['source_group_ids', /\bsource_group_ids\b/],
  ['source_user_ids', /\bsource_user_ids\b/],
  ['trigger_sample_count', /\btrigger_sample_count\b/],
  ['min_interval_hours', /\bmin_interval_hours\b/],
  ['protected_fragments', /\bprotected_fragments\b/],
  ['custom_goal', /\bcustom_goal\b/],
  ['persona_id', /\bpersona_id\b/],
  ['name', /\bname\b/]
]

/**
 * 把后端返回的字段校验错误（如 "source_group_ids 含空值或超长元素（最大 256 字符）"）
 * 映射为字段级、可执行的中文文案。无法识别字段的全局错误返回 null（仍走 snackbar）。
 */
export function mapServerFieldError(rawMessage: string): ServerFieldError | null {
  const raw = String(rawMessage ?? '').trim()
  if (!raw) return null
  const matched = SERVER_FIELD_PATTERNS.find(([, pattern]) => pattern.test(raw))
  if (!matched) return null
  const field = matched[0]

  switch (field) {
    case 'source_group_ids':
      if (raw.includes('条目过多')) {
        return { field, message: `学习来源群最多 ${SCOPE_MAX_ITEMS} 个，请移除多余标签后再保存。` }
      }
      return {
        field,
        message: `服务端未接受学习来源群：请检查是否有空白项或超过 ${SCOPE_ID_MAX_LEN} 个字符的群 ID，修正后再保存。`
      }
    case 'source_user_ids':
      if (raw.includes('条目过多')) {
        return { field, message: `学习来源用户最多 ${SCOPE_MAX_ITEMS} 个，请移除多余标签后再保存。` }
      }
      return {
        field,
        message: `服务端未接受学习来源用户：请检查是否有空白项或超过 ${SCOPE_ID_MAX_LEN} 个字符的用户 ID，修正后再保存。`
      }
    case 'trigger_sample_count':
      return {
        field,
        message: `自动触发新增有效消息数需为 ${TRIGGER_SAMPLE_COUNT_MIN}–${TRIGGER_SAMPLE_COUNT_MAX} 条之间的整数，请调整后再保存。`
      }
    case 'min_interval_hours':
      return {
        field,
        message: `两次成功迭代最短间隔需为 ${MIN_INTERVAL_HOURS_MIN}–${MIN_INTERVAL_HOURS_MAX} 小时之间的整数，请调整后再保存。`
      }
    case 'name':
      return { field, message: `任务名称不符合要求：最多 ${NAME_MAX_LEN} 个字符，请缩短后再保存。` }
    case 'custom_goal':
      return {
        field,
        message: `自定义迭代方向不符合要求：请检查内容（必填，最多 ${CUSTOM_GOAL_MAX_LEN} 个字符）后再保存。`
      }
    case 'provider_id':
      return {
        field,
        message: `生成 Provider ID 不符合要求：最多 ${PROVIDER_ID_MAX_LEN} 个字符，请检查后再保存。`
      }
    case 'reviewer_provider_id':
      return {
        field,
        message: `审查 Provider ID 不符合要求：最多 ${PROVIDER_ID_MAX_LEN} 个字符，请检查后再保存。`
      }
    case 'protected_fragments':
      return {
        field,
        message: `保护片段不符合要求：最多 ${PROTECTED_FRAGMENTS_MAX} 条、单条最多 ${PROTECTED_FRAGMENT_MAX_LEN} 个字符，请检查后再保存。`
      }
    case 'persona_id':
      return { field, message: '目标 Persona 不符合要求，请重新选择后再保存。' }
    default:
      return null
  }
}

/**
 * 全局/非字段错误面向用户的文案：不直接把后端原始字段名或技术异常抛给用户。
 * - 枚举/开关类校验错误给出对应中文选项提示；
 * - 其它含 snake_case 字段名或技术堆栈的错误归一为通用可重试提示；
 * - 已是用户可读的中文网络/服务错误（如“网络错误：请求超时”）原样保留。
 */
export function toUserFacingGlobalError(
  rawMessage: unknown,
  fallback = '操作失败，请稍后重试。'
): string {
  const raw = String(rawMessage ?? '').trim()
  if (!raw || raw === '[object Object]') return fallback
  if (/\bgoal_preset_id\b/.test(raw)) return '迭代方向选项不符合要求，请重新选择后再试。'
  if (/\bedit_mode\b/.test(raw)) return '人格编辑范围选项不符合要求，请重新选择后再试。'
  if (/\bapproval_mode\b/.test(raw)) return '审批模式选项不符合要求，请重新选择后再试。'
  if (/\binclude_private\b/.test(raw)) return '「包含私聊语料」的取值无效，请切换开关后重试。'
  const hasRawFieldName = /\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b/.test(raw)
  const hasTechnicalDetail = /\b(?:Traceback|sqlite3?|Exception|TypeError|ValueError|RuntimeError|Stack)\b/.test(raw)
  if (hasRawFieldName || hasTechnicalDetail) {
    return '提交的内容未通过校验，请检查填写内容后重试。'
  }
  return raw
}
