import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import { handleUnhandledMockRequest, isMockEnabled } from '../src/config/mock-mode.js'

test('MSW is disabled when the environment variable is missing', () => {
  assert.equal(isMockEnabled(undefined), false)
})

test('MSW is disabled for false and malformed values', () => {
  for (const value of ['false', 'TRUE', '1', '']) {
    assert.equal(isMockEnabled(value), false)
  }
})

test('MSW is enabled only by an explicit true value', () => {
  assert.equal(isMockEnabled('true'), true)
})

test('unhandled API requests fail instead of silently reaching the backend', () => {
  let errorCount = 0
  const print = { error: () => { errorCount += 1 } }

  handleUnhandledMockRequest(new Request('http://127.0.0.1:5173/api/v1/tasks'), print)
  handleUnhandledMockRequest(new Request('http://127.0.0.1:5173/assets/index.js'), print)

  assert.equal(errorCount, 1)
})

test('the application bootstrap uses the tested mock-mode contract', () => {
  const source = readFileSync(new URL('../src/main.ts', import.meta.url), 'utf8')

  assert.match(
    source,
    /import\.meta\.env\.DEV\s*&&\s*isMockEnabled\(import\.meta\.env\.VITE_ENABLE_MOCK\)/,
  )
  assert.doesNotMatch(
    source,
    /VITE_ENABLE_MOCK\s*!==\s*['"]false['"]/,
  )
})

test('my tasks use the authenticated server endpoint', () => {
  const apiSource = readFileSync(new URL('../src/api/tasks.ts', import.meta.url), 'utf8')
  const viewSource = readFileSync(new URL('../src/views/MyTasksView.vue', import.meta.url), 'utf8')

  assert.match(apiSource, /getMyTasks[\s\S]*['"]\/me\/tasks['"]/)
  assert.match(viewSource, /tasksApi\.getMyTasks\(/)
  assert.doesNotMatch(viewSource, /getList\(\{\s*my:\s*true/)
})

test('joining a task submits an application and never grants local membership', () => {
  const viewSource = readFileSync(new URL('../src/views/TaskDetailView.vue', import.meta.url), 'utf8')

  assert.match(viewSource, /await tasksApi\.applyJoin\(/)
  assert.match(viewSource, /isCurrentUserMember/)
  assert.doesNotMatch(viewSource, /hasJoinedTeam\.value\s*=\s*true/)
})

test('mock approvals persist the member relationship for reloads', () => {
  const dataSource = readFileSync(new URL('../src/mocks/data/tasks.ts', import.meta.url), 'utf8')
  const handlerSource = readFileSync(new URL('../src/mocks/handlers/tasks.ts', import.meta.url), 'utf8')

  assert.match(dataSource, /openrd_task_members/)
  assert.match(dataSource, /export function saveTaskMembers/)
  assert.match(handlerSource, /taskMembers\.push\([\s\S]*saveTaskMembers\(\)/)
  assert.ok(/http\.get\(['"]\/api\/v1\/me\/tasks['"]/.test(handlerSource))
})

test('B12 task management uses backend limits and dedicated mutation endpoints', () => {
  const apiSource = readFileSync(new URL('../src/api/tasks.ts', import.meta.url), 'utf8')
  const viewSource = readFileSync(new URL('../src/views/TaskManagementView.vue', import.meta.url), 'utf8')

  assert.match(viewSource, /tasksApi\.getList\(\{\s*page:\s*1,\s*page_size:\s*100\b[^}]*\}\)/)
  assert.match(viewSource, /const deleted = canDeleteTasks\.value && showDeleted\.value/)
  assert.match(viewSource, /tasksApi\.getList\(\{\s*deleted,\s*page:\s*currentPage\.value,\s*page_size:\s*PAGE_SIZE/)
  assert.match(viewSource, /deletedTotal\.value = res\.data\.total/)
  assert.doesNotMatch(viewSource, /page_size:\s*200/)
  assert.match(viewSource, /tasksApi\.updateStatus\(/)
  assert.match(viewSource, /tasksApi\.updateProgress\([\s\S]*content:/)
  assert.match(viewSource, /tasksApi\.update\([\s\S]*\{\s*title\s*\}/)
  assert.doesNotMatch(viewSource, /status:\s*'reviewing'/)
  assert.doesNotMatch(viewSource, /value:\s*'formed'/)
  assert.match(apiSource, /updateProgress[\s\S]*expected_updated_at:\s*string \| null/)
  assert.match(viewSource, /expected_updated_at:\s*expectedUpdatedAt/)
})

test('B11 stage progress uses server history and optimistic concurrency tokens', () => {
  const apiSource = readFileSync(new URL('../src/api/tasks.ts', import.meta.url), 'utf8')
  const taskDetailSource = readFileSync(new URL('../src/views/TaskDetailView.vue', import.meta.url), 'utf8')
  const teamDetailSource = readFileSync(new URL('../src/views/TeamDetailView.vue', import.meta.url), 'utf8')

  assert.match(apiSource, /getProgressHistory[\s\S]*\/progress/)
  assert.match(apiSource, /stage:\s*string[\s\S]*next_plan\?: string/)
  assert.match(taskDetailSource, /tasksApi\.getProgressHistory\(/)
  assert.match(taskDetailSource, /tasksApi\.updateProgress\([\s\S]*expected_updated_at:/)
  assert.match(teamDetailSource, /tasksApi\.getProgressHistory\(/)
})

test('B12 my tasks expose explicit loading errors and null-safe fields', () => {
  const viewSource = readFileSync(new URL('../src/views/MyTasksView.vue', import.meta.url), 'utf8')

  assert.match(viewSource, /v-else-if="loadError"/)
  assert.match(viewSource, /description \|\| ''/)
  assert.match(viewSource, /created_at\?\.slice/)
  //「待处理」环节已移除：存量 team_ready 与 in_progress 统一展示为「解决中」
  assert.match(viewSource, /team_ready:\s*'解决中'/)
  assert.match(viewSource, /pending_acceptance:\s*'解决中'/)
})

test('B13 demand management uses the canonical backend contract', () => {
  const apiSource = readFileSync(new URL('../src/api/demands.ts', import.meta.url), 'utf8')
  const viewSource = readFileSync(new URL('../src/views/DemandManagementView.vue', import.meta.url), 'utf8')
  const handlerIndexSource = readFileSync(new URL('../src/mocks/handlers/index.ts', import.meta.url), 'utf8')

  assert.match(viewSource, /demandsApi\.getList\(/)
  assert.doesNotMatch(viewSource, /adminDemandsApi|review_status|submitted_at|publisher_id|\.task_id|task_id\s*:/)
  assert.doesNotMatch(apiSource, /\/admin\/demands/)
  assert.match(apiSource, /getList[\s\S]*['"]\/demands['"]/)
  assert.match(viewSource, /value:\s*'pending_review'/)
  assert.match(viewSource, /value:\s*'communicating'/)
  assert.doesNotMatch(viewSource, /page_size:\s*200/)
  assert.doesNotMatch(handlerIndexSource, /adminDemandsHandlers/)
})

test('B13 demand mocks do not maintain a separate local management model', () => {
  const demandHandlerSource = readFileSync(new URL('../src/mocks/handlers/demands.ts', import.meta.url), 'utf8')
  const detailViewSource = readFileSync(new URL('../src/views/DemandDetailView.vue', import.meta.url), 'utf8')
  const detailMockSource = readFileSync(new URL('../src/mocks/data/demand-details.ts', import.meta.url), 'utf8')

  assert.doesNotMatch(demandHandlerSource, /openrd_mock_admin_demand_patches/)
  assert.doesNotMatch(demandHandlerSource, /\/api\/v1\/admin\/demands/)
  assert.match(demandHandlerSource, /\/api\/v1\/demands/)
  assert.doesNotMatch(detailViewSource, /canMarkStatus|handleMarkStatus|demandMarkStatus|lastMarkedBy|status-marking/)
  assert.doesNotMatch(detailMockSource, /demandMarkStatus|lastMarkedBy/)
})

test('B13 personal demands and replies use the backend contract', () => {
  const myDemandsSource = readFileSync(new URL('../src/views/MyDemandsView.vue', import.meta.url), 'utf8')
  const demandApiSource = readFileSync(new URL('../src/api/demands.ts', import.meta.url), 'utf8')
  const demandHandlerSource = readFileSync(new URL('../src/mocks/handlers/demands.ts', import.meta.url), 'utf8')
  const dictSource = readFileSync(new URL('../src/utils/dict.ts', import.meta.url), 'utf8')
  const demandStatusDictSource = dictSource.match(/export const demandStatusDict[\s\S]*?\n}/)?.[0] || ''

  assert.match(myDemandsSource, /demandsApi\.getMyDemands\(/)
  assert.match(myDemandsSource, /demand\.linked_task_id/)
  assert.doesNotMatch(myDemandsSource, /demand\.stage|demand\.task_id|demand\.submitted_at/)
  assert.doesNotMatch(demandApiSource, /similar-candidates/)
  assert.doesNotMatch(demandHandlerSource, /similar-candidates|similarCandidates/)
  assert.match(demandApiSource, /response\.data\.id|id: string/)
  assert.match(demandHandlerSource, /return successResponse\(reply\)/)
  assert.doesNotMatch(demandStatusDictSource, /\n\s*(pending|reviewing|approved|talking):/)
})

test('task mock approval keeps recruiting and transitions match the merged backend', () => {
  const taskHandlerSource = readFileSync(new URL('../src/mocks/handlers/tasks.ts', import.meta.url), 'utf8')

  // #73：审批只处理成员关系，mock 不得按成员数自动推进任务状态
  assert.doesNotMatch(taskHandlerSource, /recruitingProgress/)
  assert.doesNotMatch(taskHandlerSource, /task\.status = ['"]team_ready['"]/)
  // 连续审批/新增成员后任务保持 recruiting：审批处理只更新 updated_at
  assert.match(taskHandlerSource, /#73：审批只处理成员关系/)

  //「待处理」环节已移除，存量 team_ready 流转能力与 in_progress 一致（含重新招募回退）
  assert.match(taskHandlerSource, /recruiting: \['in_progress', 'closed'\]/)
  assert.match(taskHandlerSource, /team_ready: \['in_progress', 'pending_acceptance', 'recruiting', 'closed'\]/)
  assert.match(taskHandlerSource, /in_progress: \['pending_acceptance', 'recruiting', 'closed'\]/)

  // 加入申请状态白名单与后端一致：仅 recruiting 与存量 team_ready
  assert.match(taskHandlerSource, /!\['recruiting', 'team_ready'\]\.includes\(targetTask\.status\)/)
  // 重新招募回退同样覆盖存量 team_ready
  assert.match(taskHandlerSource, /\['in_progress', 'team_ready'\]\.includes\(task\.status\) && nextStatus === 'recruiting'/)
})

test('TaskManagementView normalizes legacy team_ready without breaking normal statuses', () => {
  const source = readFileSync(new URL('../src/views/TaskManagementView.vue', import.meta.url), 'utf8')

  // [P1] 归一化与标签映射必须分离：STATUS_NORMALIZE 仅把 team_ready 映射为 in_progress，其余状态码保持原样
  assert.match(source, /const STATUS_NORMALIZE:\s*Record<string,\s*string>\s*=\s*{\s*team_ready:\s*'in_progress'\s*}/)
  assert.doesNotMatch(source, /DISPLAY_STATUS/, 'DISPLAY_STATUS 已废弃，避免状态码与中文标签混用')

  // 过滤使用 normalizeStatus（保证正常 in_progress 任务不被错误剔除）
  assert.match(source, /normalizeStatus\(task\.status\) === statusFilter\.value/)
  // 标签展示走归一化后的状态码查中文标签
  assert.match(source, /STATUS_LABEL\[normalizeStatus\(status\)\] \?\? status/)

  // 不应存在把整个 STATUS_LABEL 复制成映射表的写法（这是 P1 缺陷的根源）
  assert.doesNotMatch(source, /\.\.\.STATUS_LABEL,/)
})
