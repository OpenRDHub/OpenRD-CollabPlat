import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

const hallViewSource = readFileSync(new URL('../src/views/HallView.vue', import.meta.url), 'utf8')
const taskManagementSource = readFileSync(new URL('../src/views/TaskManagementView.vue', import.meta.url), 'utf8')
const mockTasksSource = readFileSync(new URL('../src/mocks/handlers/tasks.ts', import.meta.url), 'utf8')

function loadTsModule(relativePath) {
  const source = readFileSync(new URL(relativePath, import.meta.url), 'utf8')
  const output = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }).outputText
  const module = { exports: {} }
  new Function('exports', 'module', output)(module.exports, module)
  return module.exports
}

const { getTaskStatusMeta, matchesHallKeyword } = loadTsModule('../src/utils/hallCards.ts')
const { canEditStage, buildAvailableStatusOptions } = loadTsModule('../src/utils/taskStatus.ts')

const statusOptions = [
  { value: 'recruiting', label: '招募中' },
  { value: 'in_progress', label: '解决中' },
  { value: 'pending_acceptance', label: '待验收' },
  { value: 'completed', label: '已完成' },
  { value: 'closed', label: '已关闭' },
]
const transitions = {
  recruiting: ['in_progress', 'closed'],
  team_ready: ['in_progress', 'pending_acceptance', 'recruiting', 'closed'],
  in_progress: ['pending_acceptance', 'recruiting', 'closed'],
  pending_acceptance: ['completed', 'in_progress', 'closed'],
  completed: [],
  closed: [],
}
const labelOf = (value) => {
  if (value === 'team_ready') return '解决中' // 与视图 statusLabel 的归一化口径一致
  return statusOptions.find((option) => option.value === value)?.label ?? value
}

test('hall renders historical team_ready exactly like in_progress', () => {
  const legacy = getTaskStatusMeta('team_ready')
  assert.deepEqual(legacy, getTaskStatusMeta('in_progress'))
  assert.equal(legacy.label, '解决中')
  assert.equal(legacy.cls, 'running')
})

test('hall keyword search finds historical team_ready cards by displayed status', () => {
  const card = {
    id: 'TASK-9001',
    title: '历史任务',
    desc: '存量数据',
    status: getTaskStatusMeta('team_ready').label,
    team: '协作中',
    progressLabel: getTaskStatusMeta('team_ready').progressLabel,
  }
  assert.equal(matchesHallKeyword(card, '解决中'), true)
  assert.equal(matchesHallKeyword(card, ' 解决中 '), true)
  assert.equal(matchesHallKeyword(card, '招募中'), false)
  assert.equal(matchesHallKeyword(card, ''), true)
})

test('hall groups pending_acceptance into 进行中 with active styling', () => {
  const meta = getTaskStatusMeta('pending_acceptance')
  assert.deepEqual(meta, { label: '进行中', cls: 'running', progressLabel: '进行中' })

  const card = {
    id: 'TASK-9002',
    title: '任务A',
    desc: '无需额外说明',
    status: meta.label,
    team: '协作中',
    progressLabel: meta.progressLabel,
  }
  assert.equal(matchesHallKeyword(card, '进行中'), true)
  assert.equal(matchesHallKeyword(card, '待验收'), false)
})

test('HallView reuses the shared status meta and search helper', () => {
  assert.match(hallViewSource, /getTaskStatusMeta\(t\.status\)/)
  assert.match(hallViewSource, /matchesHallKeyword\(item, searchKeyword\.value\)/)
  assert.doesNotMatch(hallViewSource, /const TASK_STATUS_MAP/)
})

test('admin can edit stage for historical team_ready tasks', () => {
  assert.equal(canEditStage('team_ready'), true)
  assert.equal(canEditStage('in_progress'), true)
  assert.equal(canEditStage('pending_acceptance'), true)
  assert.equal(canEditStage('recruiting'), false)
  assert.equal(canEditStage('completed'), false)
  assert.match(taskManagementSource, /:disabled="!canEditStage\(editForm\.status\)"/)
})

test('historical team_ready stays selected in the admin status dropdown', () => {
  const options = buildAvailableStatusOptions('team_ready', statusOptions, transitions, labelOf)
  const values = options.map((option) => option.value)
  assert.equal(values[0], 'team_ready')
  assert.deepEqual(new Set(values), new Set(['team_ready', 'in_progress', 'pending_acceptance', 'recruiting', 'closed']))
  assert.equal(values.includes('completed'), false)
  assert.equal(options[0].label, '解决中')
})

test('normal statuses do not gain a duplicate historical option', () => {
  const values = buildAvailableStatusOptions('in_progress', statusOptions, transitions, labelOf).map((option) => option.value)
  assert.deepEqual(values, ['recruiting', 'in_progress', 'pending_acceptance', 'closed'])
})

test('mock data mirrors backend team_ready classification and filter aliases', () => {
  assert.match(mockTasksSource, /team_ready: 'doing'/)
  assert.match(mockTasksSource, /in_progress: \['in_progress', 'team_ready'\]/)
  assert.equal((mockTasksSource.match(/STATUS_FILTER_ALIASES\[status\]/g) || []).length, 2)
  assert.doesNotMatch(mockTasksSource, /task\.status === status/)
  assert.doesNotMatch(mockTasksSource, /t\.status === status/)
})
