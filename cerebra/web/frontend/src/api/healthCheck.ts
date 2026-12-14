import { apiGet } from './request'

/** 冲突严重度 */
export type FindingSeverity = 'error' | 'warning' | 'info'

/** 一条体检结论 */
export interface HealthFinding {
  rule_id: string
  severity: FindingSeverity
  title: string
  detail: string
  /** 涉及的配置键（点分路径），用于把对应配置项标灰 */
  keys: string[]
  suggestion: string
}

/** 体检结果 */
export interface ConfigHealthResult {
  ok: boolean
  findings: HealthFinding[]
  counts: Record<FindingSeverity, number>
  /** 相关配置项的当前取值快照，键为点分路径 */
  config_snapshot?: Record<string, boolean | string | number | null>
  /** 是否能读到宿主平台设置 */
  host_settings_available?: boolean
  error?: string
}

/** 执行配置体检 */
export async function getConfigHealth(): Promise<ConfigHealthResult> {
  return apiGet<ConfigHealthResult>('health/config')
}

/** 从体检结果中提取所有需要标灰的配置键 */
export function collectDisabledKeys(result: ConfigHealthResult | null): Set<string> {
  const keys = new Set<string>()
  if (!result) return keys
  for (const finding of result.findings) {
    // 只有 error / warning 才标灰；info 只是提示，不阻断
    if (finding.severity === 'info') continue
    for (const key of finding.keys) {
      keys.add(key)
    }
  }
  return keys
}
