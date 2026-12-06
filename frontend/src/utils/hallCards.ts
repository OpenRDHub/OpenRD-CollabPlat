export interface TaskStatusMeta {
  label: string
  cls: string
  progressLabel: string
}

// 存量 team_ready 与 in_progress 在界面上同为「解决中」，标签、样式、进度口径必须完全一致
// pending_acceptance 按产品口径归入「进行中」，与进行中任务共用 active 样式
export const TASK_STATUS_MAP: Record<string, TaskStatusMeta> = {
  team_ready:  { label: '解决中', cls: 'running', progressLabel: '进行中' },
  in_progress: { label: '解决中', cls: 'running', progressLabel: '进行中' },
  pending_acceptance: { label: '进行中', cls: 'running', progressLabel: '进行中' },
  recruiting:  { label: '招募中', cls: 'recruiting', progressLabel: '招募中' },
  completed:   { label: '已完成', cls: 'done', progressLabel: '已验收' },
  closed:      { label: '已关闭', cls: 'closed', progressLabel: '已归档' },
  reviewing:   { label: '审核中', cls: 'running', progressLabel: '审核中' },
}

const FALLBACK_TASK_STATUS: TaskStatusMeta = {
  label: '进行中',
  cls: 'gray',
  progressLabel: '进行中',
}

export function getTaskStatusMeta(status: string): TaskStatusMeta {
  return TASK_STATUS_MAP[status] ?? FALLBACK_TASK_STATUS
}

export interface HallCardSearchFields {
  id: string
  title: string
  desc?: string
  status: string
  team: string
  progressLabel: string
}

export function matchesHallKeyword(item: HallCardSearchFields, rawKeyword: string): boolean {
  const keyword = rawKeyword.trim().toLowerCase()
  if (!keyword) return true
  const text = `${item.id} ${item.title} ${item.desc ?? ''} ${item.status} ${item.team} ${item.progressLabel}`.toLowerCase()
  return text.includes(keyword)
}
