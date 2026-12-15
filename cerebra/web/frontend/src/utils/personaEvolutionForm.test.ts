/** 人格自迭代 · 迭代任务对话框表单规则单测 */

import { describe, expect, it } from 'vitest'
import {
  CUSTOM_GOAL_MAX_LEN,
  MIN_INTERVAL_HOURS_MAX,
  MIN_INTERVAL_HOURS_MIN,
  NAME_MAX_LEN,
  PROTECTED_FRAGMENTS_MAX,
  PROTECTED_FRAGMENT_MAX_LEN,
  PROVIDER_ID_MAX_LEN,
  SCOPE_ID_MAX_LEN,
  SCOPE_MAX_ITEMS,
  TRIGGER_SAMPLE_COUNT_MAX,
  TRIGGER_SAMPLE_COUNT_MIN,
  isPrivateScopeKey,
  mapServerFieldError,
  migrateLegacyScope,
  resolveGenerationRouting,
  resolveLegacyScopePayload,
  resolveReviewRouting,
  resolveScopeIdsForSubmit,
  restoreScopeMode,
  splitScopeIds,
  summarizeProviderRouting,
  toUserFacingGlobalError,
  validateIntegerRange,
  validateProtectedFragments,
  validateScopeField
} from './personaEvolutionForm'
import type { ProviderRoutingInfo } from './personaEvolutionForm'

const PRIVATE_A = 'private:telegram:FriendMessage:8495766039'
const PRIVATE_B = 'private:webchat:FriendMessage:webchat!好友!friend:8cc1509-1fcf-45ac-b84a-7a3cffd08606'

describe('isPrivateScopeKey / splitScopeIds', () => {
  it('识别 private: 前缀，且对大小写与首尾空白宽容（与后端 LIKE 一致）', () => {
    expect(isPrivateScopeKey(PRIVATE_A)).toBe(true)
    expect(isPrivateScopeKey('  PRIVATE:telegram:1')).toBe(true)
    expect(isPrivateScopeKey('123456')).toBe(false)
    expect(isPrivateScopeKey('group:private:1')).toBe(false)
    expect(isPrivateScopeKey(null)).toBe(false)
  })

  it('把私聊键从群列表里分流出来而不是丢弃', () => {
    const result = splitScopeIds(['998877', PRIVATE_A, '  ', PRIVATE_A, ` ${PRIVATE_B} `, '998877'])
    expect(result.groups).toEqual(['998877'])
    expect(result.privateKeys).toEqual([PRIVATE_A, PRIVATE_B])
  })

  it('空输入安全返回空列表', () => {
    expect(splitScopeIds(undefined)).toEqual({ groups: [], privateKeys: [] })
    expect(splitScopeIds([])).toEqual({ groups: [], privateKeys: [] })
  })
})

describe('migrateLegacyScope', () => {
  it('旧任务只在群字段里有私聊键时：群字段只留真实群，但不再自动开启 include_private（不默认扩围）', () => {
    const migration = migrateLegacyScope(['1001', PRIVATE_A, '1002'], false)
    expect(migration.groups).toEqual(['1001', '1002'])
    expect(migration.privateKeys).toEqual([PRIVATE_A])
    expect(migration.includePrivate).toBe(false)
    expect(migration).not.toHaveProperty('autoEnabled')
  })

  it('已开启包含私聊语料时原样保留开关值，不做任何自动改写', () => {
    const migration = migrateLegacyScope([PRIVATE_A], true)
    expect(migration.groups).toEqual([])
    expect(migration.privateKeys).toEqual([PRIVATE_A])
    expect(migration.includePrivate).toBe(true)
  })

  it('干净的群任务不受影响', () => {
    expect(migrateLegacyScope(['1001'], false)).toEqual({
      groups: ['1001'],
      privateKeys: [],
      includePrivate: false
    })
  })
})

describe('resolveLegacyScopePayload（W2 显式迁移三选一）', () => {
  it('① keep（默认/保留原范围）：原样保留 private: 键与原 include_private=false，不扩围也不缩窄', () => {
    const payload = resolveLegacyScopePayload('keep', false, ['1001'], [PRIVATE_A, PRIVATE_B])
    expect(payload).toEqual({
      source_group_ids: ['1001', PRIVATE_A, PRIVATE_B],
      include_private: false
    })
  })

  it('① keep 且原任务已开启 include_private：旧键与旧开关都保留，不擅自关闭也不新增扩围', () => {
    const payload = resolveLegacyScopePayload('keep', true, ['1001'], [PRIVATE_A])
    expect(payload).toEqual({
      source_group_ids: ['1001', PRIVATE_A],
      include_private: true
    })
  })

  it('① keep 且没有真实群（仅旧私聊键）：只提交旧键并保持 include_private=false', () => {
    expect(resolveLegacyScopePayload('keep', false, [], [PRIVATE_A, PRIVATE_B])).toEqual({
      source_group_ids: [PRIVATE_A, PRIVATE_B],
      include_private: false
    })
  })

  it('② all_private：提交 include_private=true 并移除全部旧私聊键，只留真实群', () => {
    const payload = resolveLegacyScopePayload('all_private', false, ['1001'], [PRIVATE_A, PRIVATE_B])
    expect(payload).toEqual({ source_group_ids: ['1001'], include_private: true })
    expect(payload.source_group_ids.some(isPrivateScopeKey)).toBe(false)
  })

  it('③ drop：提交 include_private=false 并移除全部旧私聊键，只留真实群', () => {
    const payload = resolveLegacyScopePayload('drop', true, ['1001', '1002'], [PRIVATE_A])
    expect(payload).toEqual({ source_group_ids: ['1001', '1002'], include_private: false })
  })

  it('全部群聊模式（真实群产出为 []）下的语义：keep 仍只留旧键；all_private/drop 不再带旧键', () => {
    expect(resolveLegacyScopePayload('keep', false, [], [PRIVATE_A])).toEqual({
      source_group_ids: [PRIVATE_A],
      include_private: false
    })
    expect(resolveLegacyScopePayload('all_private', false, [], [PRIVATE_A])).toEqual({
      source_group_ids: [],
      include_private: true
    })
    expect(resolveLegacyScopePayload('drop', false, [], [PRIVATE_A])).toEqual({
      source_group_ids: [],
      include_private: false
    })
  })

  it('去重、去空白，并且不把误传入 groups 的 private: 键留在真实群里', () => {
    const payload = resolveLegacyScopePayload(
      'drop',
      true,
      [' 1001 ', '1001', '', PRIVATE_B] as string[],
      [PRIVATE_A, ' ', PRIVATE_A]
    )
    expect(payload).toEqual({ source_group_ids: ['1001'], include_private: false })
  })
})

describe('restoreScopeMode / resolveScopeIdsForSubmit（W3 显式来源范围）', () => {
  it('按已保存数组是否为空还原模式', () => {
    expect(restoreScopeMode([])).toBe('all')
    expect(restoreScopeMode(undefined)).toBe('all')
    expect(restoreScopeMode(['  '])).toBe('all')
    expect(restoreScopeMode(['998877'])).toBe('specified')
    expect(restoreScopeMode(['u_1', 'u_2'])).toBe('specified')
  })

  it('群模式判定忽略旧 private: 键：混合时仍为仅指定；只有私聊键或为空时为全部', () => {
    expect(restoreScopeMode(['998877', PRIVATE_A], { ignorePrivateKeys: true })).toBe('specified')
    expect(restoreScopeMode([PRIVATE_A, PRIVATE_B], { ignorePrivateKeys: true })).toBe('all')
    // 不忽略时 private: 键作为普通非空项（仅用于对照，组件对群始终传 ignorePrivateKeys）
    expect(restoreScopeMode([PRIVATE_A])).toBe('specified')
  })

  it('保存产出：全部 → []（即使隐藏着旧选择）；仅指定 → 去空白去重的选中 ID', () => {
    expect(resolveScopeIdsForSubmit('all', ['998877', '665544'])).toEqual([])
    expect(resolveScopeIdsForSubmit('all', [])).toEqual([])
    expect(resolveScopeIdsForSubmit('specified', [' 998877 ', '665544', '998877', ''])).toEqual(['998877', '665544'])
    expect(resolveScopeIdsForSubmit('specified', [])).toEqual([])
  })
})

describe('validateScopeField', () => {
  it('仅指定模式：真实群 / 边界长度 / 合法用户均通过', () => {
    expect(validateScopeField('group', ['998877', 'a'.repeat(SCOPE_ID_MAX_LEN)], 'specified')).toEqual([])
    expect(validateScopeField('user', ['8495766039'], 'specified')).toEqual([])
  })

  it('全部模式（W3）：空列表合法，且隐藏的旧选择/无效项不参与校验也不阻止保存', () => {
    expect(validateScopeField('group', [], 'all')).toEqual([])
    expect(validateScopeField('user', [], 'all')).toEqual([])
    expect(validateScopeField('group', [PRIVATE_A, '   '], 'all')).toEqual([])
    expect(validateScopeField('user', ['a'.repeat(SCOPE_ID_MAX_LEN + 1)], 'all')).toEqual([])
  })

  it('仅指定但列表为空（W3）：字段级报错并给出切换为「全部」的可执行指引', () => {
    const groupErrors = validateScopeField('group', [], 'specified')
    expect(groupErrors).toHaveLength(1)
    expect(groupErrors[0]).toContain('仅指定群')
    expect(groupErrors[0]).toContain('还没有添加任何群')
    expect(groupErrors[0]).toContain('全部群聊')

    const userErrors = validateScopeField('user', ['   '], 'specified')
    expect(userErrors).toHaveLength(1)
    expect(userErrors[0]).toContain('仅指定用户')
    expect(userErrors[0]).toContain('还没有添加任何用户')
    expect(userErrors[0]).toContain('全部用户')
  })

  it('空白值：给出移除空白项的可执行提示', () => {
    const errors = validateScopeField('group', ['998877', '   '], 'specified')
    expect(errors).toHaveLength(1)
    expect(errors[0]).toContain('不能包含空白标签')
    expect(errors[0]).toContain('移除')
    expect(errors[0]).toContain('全部群聊')
    expect(errors[0]).toContain('切换为「全部群聊」')
  })

  it('私聊键：说明私聊不是群，并指引到「包含私聊语料」开关', () => {
    const errors = validateScopeField('group', [PRIVATE_A], 'specified')
    expect(errors).toHaveLength(1)
    expect(errors[0]).toContain('私聊会话键')
    expect(errors[0]).toContain('不能放进「学习来源群」')
    expect(errors[0]).toContain('包含私聊语料')
  })

  it('用户字段里的私聊键同样被拦截', () => {
    const errors = validateScopeField('user', [PRIVATE_B], 'specified')
    expect(errors).toHaveLength(1)
    expect(errors[0]).toContain('只接受用户 ID')
  })

  it('超长：单个超长时带上上限与当前长度', () => {
    const tooLong = 'a'.repeat(SCOPE_ID_MAX_LEN + 1)
    const errors = validateScopeField('group', [tooLong], 'specified')
    expect(errors).toHaveLength(1)
    expect(errors[0]).toContain('超出长度上限')
    expect(errors[0]).toContain(`当前 ${SCOPE_ID_MAX_LEN + 1} 个字符`)
    expect(errors[0]).toContain(`最多 ${SCOPE_ID_MAX_LEN} 个字符`)
    expect(errors[0]).toContain('移除')
  })

  it('超长：多个超长合并成一条可执行提示', () => {
    const errors = validateScopeField('user', ['a'.repeat(SCOPE_ID_MAX_LEN + 1), 'b'.repeat(SCOPE_ID_MAX_LEN + 2)], 'specified')
    expect(errors).toHaveLength(1)
    expect(errors[0]).toContain('有 2 个用户 ID超出长度上限')
  })

  it('条数过多：按去重后的数量判断并告知需移除几个', () => {
    const ids = Array.from({ length: SCOPE_MAX_ITEMS + 2 }, (_, i) => `group-${i}`)
    const errors = validateScopeField('group', ids, 'specified')
    expect(errors).toHaveLength(1)
    expect(errors[0]).toContain(`最多 ${SCOPE_MAX_ITEMS} 个`)
    expect(errors[0]).toContain('请移除 2 个标签')
    // 重复项去重后不超上限
    const withDuplicates = [...Array.from({ length: SCOPE_MAX_ITEMS }, (_, i) => `group-${i}`), 'group-0']
    expect(validateScopeField('group', withDuplicates, 'specified')).toEqual([])
  })

  it('多种原因同时存在时全部列出（空值 + 私聊键 + 超长）', () => {
    const errors = validateScopeField('group', [' ', PRIVATE_A, 'x'.repeat(SCOPE_ID_MAX_LEN + 1)], 'specified')
    expect(errors).toHaveLength(3)
    expect(errors.join('\n')).toContain('空白标签')
    expect(errors.join('\n')).toContain('私聊会话键')
    expect(errors.join('\n')).toContain('超出长度上限')
  })
})

describe('validateIntegerRange', () => {
  const trigger = {
    label: '自动触发新增有效消息数',
    min: TRIGGER_SAMPLE_COUNT_MIN,
    max: TRIGGER_SAMPLE_COUNT_MAX,
    unit: '条'
  }
  const interval = {
    label: '两次成功迭代最短间隔',
    min: MIN_INTERVAL_HOURS_MIN,
    max: MIN_INTERVAL_HOURS_MAX,
    unit: '小时'
  }

  it('范围内整数（含边界）通过，数字字符串也接受', () => {
    expect(validateIntegerRange(1, trigger)).toBeNull()
    expect(validateIntegerRange(100000, trigger)).toBeNull()
    expect(validateIntegerRange('100', trigger)).toBeNull()
    expect(validateIntegerRange(1, interval)).toBeNull()
    expect(validateIntegerRange(720, interval)).toBeNull()
    expect(validateIntegerRange(24, interval)).toBeNull()
  })

  it('空值提示不能为空并给出范围与单位', () => {
    const message = validateIntegerRange('', trigger)
    expect(message).toContain('不能为空')
    expect(message).toContain('1–100000 条')
    expect(validateIntegerRange(null, interval)).toContain('1–720 小时')
  })

  it('低于下限 / 高于上限分别说明当前值与允许范围', () => {
    const low = validateIntegerRange(0, trigger)
    expect(low).toContain('不能小于 1 条')
    expect(low).toContain('当前为 0 条')
    expect(low).toContain('1–100000 条')
    const high = validateIntegerRange(100001, trigger)
    expect(high).toContain('不能大于 100000 条')
    expect(high).toContain('当前为 100001 条')
    expect(validateIntegerRange(721, interval)).toContain('不能大于 720 小时')
    expect(validateIntegerRange(0, interval)).toContain('不能小于 1 小时')
  })

  it('小数与非数字被拒绝', () => {
    expect(validateIntegerRange(1.5, trigger)).toContain('必须为整数')
    expect(validateIntegerRange('abc', trigger)).toContain('必须是数字')
    expect(validateIntegerRange(Number.NaN, trigger)).toContain('必须是数字')
    expect(validateIntegerRange(Number.POSITIVE_INFINITY, trigger)).toContain('必须是数字')
  })
})

describe('validateProtectedFragments', () => {
  it('空列表与合法片段通过', () => {
    expect(validateProtectedFragments([])).toEqual([])
    expect(validateProtectedFragments(['IRIS_EVOLUTION', '不要编造事实'])).toEqual([])
  })
  it('空白项、超长、条数过多均有提示', () => {
    expect(validateProtectedFragments(['  '])[0]).toContain('空白')
    expect(validateProtectedFragments(['x'.repeat(PROTECTED_FRAGMENT_MAX_LEN + 1)])[0]).toContain('超出长度上限')
    const many = Array.from({ length: PROTECTED_FRAGMENTS_MAX + 1 }, (_, i) => `片段 ${i}`)
    expect(validateProtectedFragments(many)[0]).toContain(`最多 ${PROTECTED_FRAGMENTS_MAX} 条`)
  })
})

describe('summarizeProviderRouting', () => {
  const readyInfo = (overrides: Partial<ProviderRoutingInfo> = {}): ProviderRoutingInfo => ({
    loadState: 'ready',
    available: true,
    defaultProviderId: 'host:default',
    moduleProviderId: null,
    moduleReviewProviderId: null,
    ...overrides
  })

  it('任务与模块都留空：生成、审查都沿用宿主默认 Provider', () => {
    expect(summarizeProviderRouting('', '  ', readyInfo({ defaultProviderId: 'deepseek:chat' }))).toEqual({
      customized: false,
      badge: '沿用默认',
      generation: '生成：沿用默认（deepseek:chat）',
      review: '审查：沿用默认（deepseek:chat）',
      summary: '生成：沿用默认（deepseek:chat） · 审查：沿用默认（deepseek:chat）',
      generationSource: 'host_default',
      reviewSource: 'host_default'
    })
  })

  it('任务都填写：各阶段用任务值', () => {
    expect(summarizeProviderRouting('openai:gpt', 'anthropic:claude', readyInfo())).toEqual({
      customized: true,
      badge: '已自定义',
      generation: '生成：已自定义（openai:gpt）',
      review: '审查：已自定义（anthropic:claude）',
      summary: '生成：已自定义（openai:gpt） · 审查：已自定义（anthropic:claude）',
      generationSource: 'task',
      reviewSource: 'task'
    })
  })

  it('只填任务生成侧：复核沿用生成 Provider，不误报宿主默认/模块审查配置（修正旧错误口径）', () => {
    const onlyGeneration = summarizeProviderRouting(
      'openai:gpt',
      '',
      readyInfo({ moduleReviewProviderId: 'module:review', defaultProviderId: 'host:default' })
    )
    expect(onlyGeneration.badge).toBe('已自定义 · 生成')
    expect(onlyGeneration.generation).toBe('生成：已自定义（openai:gpt）')
    expect(onlyGeneration.review).toBe('审查：沿用生成 Provider（openai:gpt）')
    expect(onlyGeneration.generationSource).toBe('task')
    expect(onlyGeneration.reviewSource).toBe('inherited_generation')
  })

  it('只填任务审查侧：生成仍按模块配置/宿主默认，审查用任务审查值', () => {
    const onlyReview = summarizeProviderRouting(
      '',
      'anthropic:claude',
      readyInfo({ moduleProviderId: 'module:gen', defaultProviderId: 'host:default' })
    )
    expect(onlyReview.badge).toBe('已自定义 · 审查')
    expect(onlyReview.generation).toBe('生成：沿用模块配置（module:gen）')
    expect(onlyReview.review).toBe('审查：已自定义（anthropic:claude）')
    expect(onlyReview.generationSource).toBe('module_config')
    expect(onlyReview.reviewSource).toBe('task')
  })

  it('任务都留空但模块配置了生成/审查 Provider：各阶段按模块配置生效', () => {
    const result = summarizeProviderRouting(
      '',
      '',
      readyInfo({ moduleProviderId: ' module:gen ', moduleReviewProviderId: 'module:review' })
    )
    expect(result).toEqual({
      customized: false,
      badge: '沿用模块配置',
      generation: '生成：沿用模块配置（module:gen）',
      review: '审查：沿用模块配置（module:review）',
      summary: '生成：沿用模块配置（module:gen） · 审查：沿用模块配置（module:review）',
      generationSource: 'module_config',
      reviewSource: 'module_config'
    })
  })

  it('只配置模块生成 Provider：生成用模块配置，审查在无任务生成值时回退模块审查配置→宿主默认', () => {
    const onlyModuleGeneration = summarizeProviderRouting(
      '',
      '',
      readyInfo({ moduleProviderId: 'module:gen', moduleReviewProviderId: null, defaultProviderId: 'host:default' })
    )
    expect(onlyModuleGeneration.generation).toBe('生成：沿用模块配置（module:gen）')
    expect(onlyModuleGeneration.review).toBe('审查：沿用默认（host:default）')
    expect(onlyModuleGeneration.badge).toBe('沿用模块配置')
    expect(onlyModuleGeneration.generationSource).toBe('module_config')
    expect(onlyModuleGeneration.reviewSource).toBe('host_default')
  })

  it('只配置模块审查 Provider：生成走宿主默认，审查用模块审查配置', () => {
    const onlyModuleReview = summarizeProviderRouting(
      '',
      '',
      readyInfo({ moduleProviderId: null, moduleReviewProviderId: 'module:review' })
    )
    expect(onlyModuleReview.generation).toBe('生成：沿用默认（host:default）')
    expect(onlyModuleReview.review).toBe('审查：沿用模块配置（module:review）')
    expect(onlyModuleReview.generationSource).toBe('host_default')
    expect(onlyModuleReview.reviewSource).toBe('module_config')
  })

  it('区分读取中：provider-info 请求中显示读取中…，不显示不可用/状态未知', () => {
    const loading = summarizeProviderRouting('', '', {
      loadState: 'loading',
      available: false,
      defaultProviderId: null,
      moduleProviderId: null,
      moduleReviewProviderId: null
    })
    expect(loading.badge).toBe('读取中')
    expect(loading.generation).toBe('生成：读取中…')
    expect(loading.review).toBe('审查：读取中…')
    expect(loading.generationSource).toBe('loading')
  })

  it('区分未知：providerInfo===null（接口失败）显示状态未知，绝不能显示「不可用」或「未配置默认」', () => {
    const unknown = summarizeProviderRouting('', '', {
      loadState: 'unknown',
      available: false,
      defaultProviderId: null,
      moduleProviderId: null,
      moduleReviewProviderId: null
    })
    expect(unknown.badge).toBe('状态未知')
    expect(unknown.generation).toBe('生成：状态未知')
    expect(unknown.review).toBe('审查：状态未知')
    expect(unknown.summary).not.toContain('不可用')
    expect(unknown.summary).not.toContain('未配置')
    expect(unknown.generationSource).toBe('unknown')
  })

  it('区分 LLMManager 不可用：可用性为 false 且没有任务/模块显式值时如实显示', () => {
    const unavailable = summarizeProviderRouting('', '', readyInfo({ available: false, defaultProviderId: null }))
    expect(unavailable.badge).toBe('LLMManager 不可用')
    expect(unavailable.generation).toBe('生成：LLMManager 不可用')
    expect(unavailable.review).toBe('审查：LLMManager 不可用')
    expect(unavailable.generationSource).toBe('unavailable')
    expect(unavailable.summary).not.toContain('状态未知')
  })

  it('区分已可用但无默认：LLMManager 可用但宿主没有默认 Provider', () => {
    const noDefault = summarizeProviderRouting('', '', readyInfo({ available: true, defaultProviderId: null }))
    expect(noDefault.badge).toBe('无默认 Provider')
    expect(noDefault.generation).toBe('生成：LLMManager 已可用但无默认 Provider')
    expect(noDefault.review).toBe('审查：LLMManager 已可用但无默认 Provider')
    expect(noDefault.generationSource).toBe('no_default')
  })

  it('LLMManager 不可用但任务/模块有显式配置时仍展示配置目标，纯回退阶段才显示不可用', () => {
    const info = readyInfo({
      available: false,
      defaultProviderId: null,
      moduleProviderId: 'module:gen',
      moduleReviewProviderId: null
    })
    expect(resolveGenerationRouting('', info)).toEqual({
      providerId: 'module:gen',
      source: 'module_config',
      label: '生成：沿用模块配置（module:gen）'
    })
    expect(resolveReviewRouting('', '', info)).toEqual({
      providerId: null,
      source: 'unavailable',
      label: '审查：LLMManager 不可用'
    })
    const taskCustom = summarizeProviderRouting('task:gen', '', info)
    expect(taskCustom.generation).toBe('生成：已自定义（task:gen）')
    expect(taskCustom.review).toBe('审查：沿用生成 Provider（task:gen）')
  })
})

describe('mapServerFieldError', () => {
  it('把后端字段错误映射到对应字段（reviewer_provider_id 不误判为 provider_id）', () => {
    expect(mapServerFieldError('source_group_ids 含空值或超长元素（最大 256 字符）')).toEqual({
      field: 'source_group_ids',
      message: `服务端未接受学习来源群：请检查是否有空白项或超过 ${SCOPE_ID_MAX_LEN} 个字符的群 ID，修正后再保存。`
    })
    expect(mapServerFieldError('source_user_ids 含空值或超长元素（最大 256 字符）')?.field).toBe('source_user_ids')
    expect(mapServerFieldError('reviewer_provider_id 超长（最大 128 字符）')).toEqual({
      field: 'reviewer_provider_id',
      message: `审查 Provider ID 不符合要求：最多 ${PROVIDER_ID_MAX_LEN} 个字符，请检查后再保存。`
    })
    expect(mapServerFieldError('provider_id 超长（最大 128 字符）')?.field).toBe('provider_id')
  })

  it('范围/条数/名称/目标错误都有可执行文案', () => {
    expect(mapServerFieldError('trigger_sample_count 超出范围（1~100000）')).toEqual({
      field: 'trigger_sample_count',
      message: `自动触发新增有效消息数需为 ${TRIGGER_SAMPLE_COUNT_MIN}–${TRIGGER_SAMPLE_COUNT_MAX} 条之间的整数，请调整后再保存。`
    })
    expect(mapServerFieldError('min_interval_hours 超出范围（1~720）')?.message).toContain('1–720 小时')
    expect(mapServerFieldError('name 超长（最大 64 字符）')?.message).toContain(`最多 ${NAME_MAX_LEN} 个字符`)
    expect(mapServerFieldError('source_group_ids 条目过多（最大 100 条）')?.message).toContain('最多 100 个')
    expect(mapServerFieldError('protected_fragments 超长')?.message).toContain('保护片段')
    expect(mapServerFieldError('custom_goal 超长')?.message).toContain(`最多 ${CUSTOM_GOAL_MAX_LEN} 个字符`)
    expect(mapServerFieldError('persona_id 不存在')?.field).toBe('persona_id')
  })

  it('全局错误（网络、未知字段）返回 null，交由全局错误区/脱敏提示处理', () => {
    expect(mapServerFieldError('网络错误：请求超时')).toBeNull()
    expect(mapServerFieldError('edit_mode 不合法')).toBeNull()
    expect(mapServerFieldError('')).toBeNull()
  })
})

describe('toUserFacingGlobalError（R5：全局错误不裸露原始字段名）', () => {
  it('后端枚举/开关字段名转为可执行中文选项提示，不残留 snake_case 字段名', () => {
    const goal = toUserFacingGlobalError('goal_preset_id 非法：weird（允许：natural, custom）')
    expect(goal).toContain('迭代方向')
    expect(goal).not.toContain('goal_preset_id')

    const editMode = toUserFacingGlobalError('edit_mode 非法：x')
    expect(editMode).toContain('人格编辑范围')
    expect(editMode).not.toContain('edit_mode')

    const approval = toUserFacingGlobalError('approval_mode 非法：x')
    expect(approval).toContain('审批模式')
    expect(approval).not.toContain('approval_mode')

    const includePrivate = toUserFacingGlobalError('include_private 必须是布尔值')
    expect(includePrivate).toContain('包含私聊语料')
    expect(includePrivate).not.toContain('include_private')
  })

  it('未知后端字段名与技术异常归一为通用可重试提示', () => {
    const unknownField = toUserFacingGlobalError('some_new_field 超出范围（1~5）')
    expect(unknownField).toBe('提交的内容未通过校验，请检查填写内容后重试。')
    expect(unknownField).not.toContain('some_new_field')

    expect(toUserFacingGlobalError('sqlite3.OperationalError: database is locked')).toBe(
      '提交的内容未通过校验，请检查填写内容后重试。'
    )
    expect(toUserFacingGlobalError('Traceback (most recent call last): ...')).not.toContain('Traceback')
  })

  it('用户可读的中文网络/服务错误原样保留，空值与对象降级为兜底文案', () => {
    expect(toUserFacingGlobalError('网络错误：请求超时')).toBe('网络错误：请求超时')
    expect(toUserFacingGlobalError('人格自迭代不可用或未启用')).toBe('人格自迭代不可用或未启用')
    expect(toUserFacingGlobalError('', '保存失败，请稍后重试。')).toBe('保存失败，请稍后重试。')
    expect(toUserFacingGlobalError('[object Object]')).toBe('操作失败，请稍后重试。')
    expect(toUserFacingGlobalError(null, '保存失败，请稍后重试。')).toBe('保存失败，请稍后重试。')
  })
})
