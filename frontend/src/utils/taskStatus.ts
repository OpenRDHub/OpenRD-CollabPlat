export interface StatusOption {
  value: string
  label: string
}

// 与后端 PROGRESS_ALLOWED_STATUSES 保持一致：存量 team_ready 与 in_progress 流转能力相同
export const STAGE_EDITABLE_STATUSES = ['in_progress', 'team_ready', 'pending_acceptance'] as const

export function canEditStage(status: string): boolean {
  return (STAGE_EDITABLE_STATUSES as readonly string[]).includes(status)
}

/**
 * 计算状态下拉的可选项。
 *
 * 状态选项列表已移除「待处理(team_ready)」，但存量历史任务仍以该状态存在。
 * 若当前值不在选项列表中，下拉框会显示为空；因此必须把当前历史状态补回首位，
 * 保证编辑历史任务时能看到真实状态，同时不放开其他已下线的状态。
 */
export function buildAvailableStatusOptions(
  current: string | undefined,
  options: readonly StatusOption[],
  transitions: Record<string, string[]>,
  label: (status: string) => string,
): StatusOption[] {
  if (!current) return [...options]

  const allowed = new Set([current, ...(transitions[current] || [])])
  const filtered = options.filter((option) => allowed.has(option.value))

  if (!filtered.some((option) => option.value === current)) {
    filtered.unshift({ value: current, label: label(current) })
  }

  return filtered
}
