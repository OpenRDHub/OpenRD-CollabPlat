<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import {
  OrdAvatar,
  OrdButton,
  OrdDialog,
  OrdInput,
  OrdNavbar,
  OrdPagination,
  OrdSearchBox,
  OrdSelect,
  OrdTable,
  OrdTableCell,
  OrdTableHeader,
  OrdTableRow,
  OrdTextarea,
  useToast,
} from '@/components/ui'
import { tasksApi } from '@/api/tasks'
import type { Task } from '@/api/tasks'
import { useAuthStore } from '@/stores/auth'

type ManagedTask = Task & { leader_name?: string }

interface EditForm {
  id: string
  demand_id: string
  title: string
  status: string
  team_status: string
  leader_name: string
  stage: string
  note: string
}

//「待处理(team_ready)」环节已移除：招募中组队完成后直接进入解决中；
// team_ready 仅为存量历史数据保留，界面上即「解决中」，流转能力与 in_progress 一致（含重新招募回退）
const STATUS_TRANSITIONS: Record<string, string[]> = {
  recruiting: ['in_progress', 'closed'],
  team_ready: ['in_progress', 'pending_acceptance', 'recruiting', 'closed'],
  in_progress: ['pending_acceptance', 'recruiting', 'closed'],
  pending_acceptance: ['completed', 'in_progress', 'closed'],
  completed: [],
  closed: [],
}

const router = useRouter()
const auth = useAuthStore()
const { show: showToast } = useToast()

const PAGE_SIZE = 8

const tasks = ref<ManagedTask[]>([])
const loading = ref(false)
const loadError = ref('')
const keyword = ref('')
const statusFilter = ref('all')
const teamFilter = ref('all')
const currentPage = ref(1)
const editOpen = ref(false)
const saving = ref(false)
const canDeleteTasks = computed(() => auth.userRole === 'super_admin')
const showDeleted = ref(false)
const deletedTotal = ref(0)
let listRequest = 0
const deletionTarget = ref<ManagedTask | null>(null)
const deletionOpen = ref(false)
const deletionReason = ref('')
const deletionSaving = ref(false)

function openDeletion(task: ManagedTask) {
  if (!canDeleteTasks.value) return
  deletionTarget.value = task
  deletionReason.value = ''
  deletionOpen.value = true
}

async function confirmDeletion() {
  const task = deletionTarget.value
  if (!task || !canDeleteTasks.value || deletionSaving.value) return
  const restoring = !!task.is_deleted
  if (!restoring && (!deletionReason.value.trim() || deletionReason.value.trim().length > 500)) {
    showToast({ title: '请填写 1 至 500 字的删除原因', variant: 'error' })
    return
  }
  deletionSaving.value = true
  try {
    if (restoring) await tasksApi.restoreTask(task.id)
    else await tasksApi.deleteTask(task.id, deletionReason.value.trim())
    deletionOpen.value = false
    showToast({ title: restoring ? '任务已恢复' : '任务已删除', variant: 'success' })
    await loadTasks()
  } catch (error: unknown) {
    showToast({ title: '操作失败', description: (error as { detail?: string }).detail || '请稍后重试', variant: 'error' })
  } finally {
    deletionSaving.value = false
  }
}

const editForm = ref<EditForm>({
  id: '',
  demand_id: '',
  title: '',
  status: 'recruiting',
  team_status: 'forming',
  leader_name: '',
  stage: 'team',
  note: '',
})

//「待处理(team_ready)」环节已移除：状态选项不再提供「组队完成」
const statusOptions = [
  { value: 'recruiting', label: '招募中' },
  { value: 'in_progress', label: '解决中' },
  { value: 'pending_acceptance', label: '待验收' },
  { value: 'completed', label: '已完成' },
  { value: 'closed', label: '已关闭' },
]

const teamStatusOptions = [
  { value: 'forming', label: '招募中' },
  { value: 'collaborating', label: '协作中' },
  { value: 'accepted', label: '已验收' },
  { value: 'ended', label: '已结束' },
  { value: 'closed', label: '已关闭' },
]

const stageOptions = [
  { value: 'team', label: '组队' },
  { value: 'develop', label: '开发' },
  { value: 'beta', label: '内测' },
  { value: 'opensource', label: '开源' },
]

function taskStageLabel(stage?: string) {
  const labels: Record<string, string> = {
    team: '组队',
    develop: '开发',
    beta: '内测',
    opensource: '开源',
  }
  return labels[stage || ''] || stage || '组队'
}

const statusFilterOptions = [{ value: 'all', label: '全部状态' }, ...statusOptions]
const teamStatusFilterOptions = [{ value: 'all', label: '全部团队' }, ...teamStatusOptions]

const STATUS_LABEL = Object.fromEntries(statusOptions.map((item) => [item.value, item.label]))
// 仅做状态码归一化：存量 team_ready 即「解决中」，与筛选和统计保持一致；其余状态码保持原样
const STATUS_NORMALIZE: Record<string, string> = { team_ready: 'in_progress' }

function normalizeStatus(status: string) {
  return STATUS_NORMALIZE[status] ?? status
}
const TEAM_STATUS_LABEL = Object.fromEntries(teamStatusOptions.map((item) => [item.value, item.label]))

const ROLE_LABEL: Record<string, string> = {
  requester: '需求方',
  builder: '开发者',
  operator: '运营管理员',
  super_admin: '超级管理员',
}

const canManageTasks = computed(() => auth.hasPermission('task:manage'))
const roleLabel = computed(() => ROLE_LABEL[auth.userRole] ?? '平台用户')
const availableStatusOptions = computed(() => {
  const current = tasks.value.find((task) => task.id === editForm.value.id)?.status
  if (!current) return statusOptions
  const allowed = new Set([current, ...(STATUS_TRANSITIONS[current] || [])])
  return statusOptions.filter((option) => allowed.has(option.value))
})

const stats = computed(() => ({
  total: tasks.value.length,
  active: tasks.value.filter((task) => ['in_progress', 'team_ready', 'pending_acceptance'].includes(task.status)).length,
  pending: tasks.value.filter((task) => task.status === 'recruiting').length,
  done: tasks.value.filter((task) => ['completed', 'closed'].includes(task.status)).length,
}))

const filteredTasks = computed(() => {
  let list = tasks.value

  if (statusFilter.value !== 'all') {
    // 归一化：存量 team_ready 即「解决中」，按解决中筛选时一并命中
    list = list.filter((task) => normalizeStatus(task.status) === statusFilter.value)
  }

  if (teamFilter.value !== 'all') {
    list = list.filter((task) => task.team_status === teamFilter.value)
  }

  const query = keyword.value.trim().toLowerCase()
  if (query) {
    list = list.filter((task) => {
      const haystack = [
        task.id,
        task.title,
        task.description,
        task.leader_name,
        task.demand_id,
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()

      return haystack.includes(query)
    })
  }

  return list
})

const taskTotal = computed(() => showDeleted.value ? deletedTotal.value : filteredTasks.value.length)
const totalPages = computed(() => Math.max(1, Math.ceil(taskTotal.value / PAGE_SIZE)))

const pagedTasks = computed(() => {
  if (showDeleted.value) return tasks.value
  const start = (currentPage.value - 1) * PAGE_SIZE
  return filteredTasks.value.slice(start, start + PAGE_SIZE)
})

function dateOnly(value: string) {
  return value ? value.slice(0, 10) : '-'
}

function statusLabel(status: string) {
  // 展示口径：存量 team_ready 归一为「解决中」后取中文标签
  return STATUS_LABEL[normalizeStatus(status)] ?? status
}

function teamStatusLabel(status: string) {
  return TEAM_STATUS_LABEL[status] ?? status
}

function statusVariant(status: string) {
  if (status === 'recruiting') return 'orange'
  // 存量 team_ready 展示为「解决中」，样式与 in_progress 一致
  if (status === 'team_ready' || status === 'in_progress' || status === 'pending_acceptance') return 'blue'
  if (status === 'completed') return 'green'
  return 'gray'
}

function teamVariant(status: string) {
  if (status === 'forming') return 'purple'
  if (status === 'collaborating') return 'orange'
  if (status === 'accepted') return 'green'
  return 'gray'
}

function resetPage() {
  currentPage.value = 1
}

function goBack() {
  router.push('/workbench')
}

function handleLogout() {
  auth.logout()
  router.push('/login')
}

async function loadTasks(): Promise<boolean> {
  const request = ++listRequest
  const deleted = canDeleteTasks.value && showDeleted.value
  loading.value = true
  loadError.value = ''

  try {
    const res = deleted
      ? await tasksApi.getList({
          deleted,
          page: currentPage.value,
          page_size: PAGE_SIZE,
          status: statusFilter.value === 'all' ? undefined : statusFilter.value,
          team_status: teamFilter.value === 'all' ? undefined : teamFilter.value,
          keyword: keyword.value.trim() || undefined,
        })
      : await tasksApi.getList({ page: 1, page_size: 100 })
    if (request !== listRequest) return false
    if (deleted) deletedTotal.value = res.data.total
    tasks.value = (res.data.items as ManagedTask[]) ?? []
    return true
  } catch {
    if (request !== listRequest) return false
    tasks.value = []
    loadError.value = '无法获取任务列表，请检查网络后重试。'
    showToast({
      title: '加载失败',
      description: '无法获取任务列表，请稍后重试。',
      variant: 'error',
    })
    return false
  } finally {
    if (request === listRequest) loading.value = false
  }
}

function openEdit(task: ManagedTask) {
  if (!canManageTasks.value) return

  editForm.value = {
    id: task.id,
    demand_id: task.demand_id,
    title: task.title,
    status: task.status,
    team_status: task.team_status,
    leader_name: task.leader_name ?? '',
    stage: task.stage ?? 'team',
    note: '',
  }
  editOpen.value = true
}

async function handleSave() {
  if (!canManageTasks.value || !editForm.value.id) return

  saving.value = true
  try {
    const current = tasks.value.find((task) => task.id === editForm.value.id)
    if (!current) throw new Error('任务不存在')
    const stage = editForm.value.stage
    const title = editForm.value.title.trim()
    const allowedStatuses = STATUS_TRANSITIONS[current.status] || []
    if (editForm.value.status !== current.status && !allowedStatuses.includes(editForm.value.status)) {
      throw new Error('不允许的任务状态流转')
    }
    // 进度可编辑判定放行存量 team_ready（与后端 PROGRESS_ALLOWED_STATUSES 一致）
    if (stage !== current.stage && !['in_progress', 'team_ready', 'pending_acceptance'].includes(editForm.value.status)) {
      throw new Error('当前状态不允许更新进度')
    }

    // 重新招募回退：in_progress 与存量 team_ready（界面同为「解决中」）都可退回招募中
    const reopening = ['in_progress', 'team_ready'].includes(current.status) && editForm.value.status === 'recruiting'
    const reason = editForm.value.note.trim()
    if (reopening && (!reason || reason.length > 500)) {
      throw new Error('请填写 1 至 500 字的重新招募原因')
    }
    let expectedUpdatedAt = current.updated_at
    if (title && title !== current.title) {
      const updated = await tasksApi.update(editForm.value.id, { title })
      expectedUpdatedAt = updated.data.updated_at
    }
    if (editForm.value.status !== current.status) {
      const updated = await tasksApi.updateStatus(editForm.value.id, { status: editForm.value.status, reason: reason || undefined })
      expectedUpdatedAt = updated.data.updated_at
    }
    if (stage !== current.stage) {
      await tasksApi.updateProgress(editForm.value.id, {
        stage,
        content: editForm.value.note.trim() || undefined,
        base_stage: current.stage,
        expected_updated_at: expectedUpdatedAt,
      })
    }

    const reloaded = await loadTasks()
    editOpen.value = false
    if (reloaded) {
      showToast({ title: '任务管理信息已更新', variant: 'success' })
    } else {
      showToast({
        title: '修改已保存，但列表刷新失败',
        description: '请点击重新加载以获取服务端最新数据。',
        variant: 'default',
      })
    }
  } catch (error) {
    const detail = (error as { detail?: string; message?: string })?.detail
      || (error as { message?: string })?.message
    if (detail === '进度已被其他人更新') {
      await loadTasks()
      editOpen.value = false
      showToast({
        title: '进度已被其他人更新',
        description: '已重新加载服务端最新阶段和计划，请确认后再次提交。',
        variant: 'error',
      })
      return
    }
    showToast({
      title: '保存失败',
      description: '请确认当前账号仍具备任务管理权限。',
      variant: 'error',
    })
  } finally {
    saving.value = false
  }
}

function handleExport() {
  if (!canManageTasks.value) return
  showToast({ title: '已生成任务导出预览', variant: 'default' })
}

watch([showDeleted, keyword, statusFilter, teamFilter], ([deleted], [wasDeleted]) => {
  const wasFirstPage = currentPage.value === 1
  resetPage()
  if ((deleted && wasFirstPage) || (!deleted && wasDeleted)) void loadTasks()
})
watch(currentPage, () => {
  if (showDeleted.value) void loadTasks()
})
watch(totalPages, (pages) => {
  if (currentPage.value > pages) currentPage.value = pages
})

onMounted(loadTasks)
</script>

<template>
  <div class="page-root">
    <OrdNavbar>
      <template #brand>
        <RouterLink to="/hall" class="brand-row" aria-label="返回社区主页">
          <div class="brand-mark">RD</div>
          <div>
            <div class="brand-name">OpenRD 开源社区协作平台</div>
            <span class="brand-caption">Rare Disease Open Collaboration</span>
          </div>
        </RouterLink>
      </template>

      <template #actions>
        <OrdButton class="nav-height-btn" variant="ghost" size="sm" @click="goBack">返回</OrdButton>
        <OrdButton class="nav-height-btn" variant="ghost" size="sm" @click="router.push('/hall')">前往大厅</OrdButton>
        <OrdButton class="nav-height-btn" variant="primary" size="sm" @click="router.push('/hall')">提需求</OrdButton>
        <OrdButton class="nav-height-btn" variant="ghost" size="sm" @click="router.push('/workbench')">工作台</OrdButton>
        <div class="profile-trigger">
          <button class="profile-button" type="button" aria-label="个人信息">
            <OrdAvatar :name="auth.user?.nickname || '用户'" size="sm" />
            <span class="profile-name">{{ auth.user?.nickname || '用户' }}</span>
          </button>
          <section class="profile-card" aria-label="个人信息卡片">
            <div class="profile-card-header">
              <OrdAvatar :name="auth.user?.nickname || '用户'" size="sm" />
              <div>
                <h3>{{ auth.user?.nickname || '用户' }}</h3>
                <p>{{ roleLabel }} · {{ canManageTasks ? '可管理全量任务' : '仅可查看任务' }}</p>
              </div>
            </div>
            <div class="profile-meta">
              <div><span>当前角色</span><strong>{{ roleLabel }}</strong></div>
              <div><span>管理权限</span><strong>{{ canManageTasks ? '已授权' : '未授权' }}</strong></div>
            </div>
            <button class="logout-link" type="button" @click="handleLogout">退出登录</button>
          </section>
        </div>
      </template>
    </OrdNavbar>

    <main class="page-shell">
      <div class="management-frame">
        <div class="ambient-ring" aria-hidden="true"></div>
        <div class="ambient-node" aria-hidden="true"></div>

        <section class="hero-card" aria-label="任务管理概览">
          <div>
            <p class="section-label">Task Management</p>
            <h1>管理平台全量任务</h1>
            <p class="hero-copy">
              面向运营管理员与超级管理员，查看团队状态与队长，并通过真实接口调整任务标题、状态和进度。
            </p>
          </div>
          <div class="row-actions">
            <label v-if="canDeleteTasks"><input v-model="showDeleted" type="checkbox" /> 查看已删除任务</label>
            <OrdButton variant="primary" :disabled="!canManageTasks" @click="handleExport">导出任务</OrdButton>
          </div>
        </section>

        <section v-if="!showDeleted" class="summary-grid" aria-label="任务统计">
          <article class="summary-card" style="--accent: var(--ord-color-blue)">
            <strong>{{ stats.total }}</strong>
            <span>总任务</span>
          </article>
          <article class="summary-card" style="--accent: var(--ord-color-orange)">
            <strong>{{ stats.active }}</strong>
            <span>解决中</span>
          </article>
          <article class="summary-card" style="--accent: var(--ord-color-yellow)">
            <strong>{{ stats.pending }}</strong>
            <span>待处理</span>
          </article>
          <article class="summary-card" style="--accent: var(--ord-color-green)">
            <strong>{{ stats.done }}</strong>
            <span>已完成 / 已关闭</span>
          </article>
        </section>

        <section class="table-card" aria-label="任务列表">
          <div class="table-toolbar">
            <div>
              <p class="section-label">Task List</p>
              <h2>任务列表</h2>
              <p class="toolbar-note">可按任务状态、团队状态或关键字快速定位。点击编辑可调整标题、状态和进度。</p>
            </div>
            <div class="toolbar-actions">
              <OrdSearchBox
                v-model="keyword"
                placeholder="搜索任务、队长、需求编号"
                width="260px"
              />
              <OrdSelect v-model="statusFilter" :options="statusFilterOptions" placeholder="全部状态" />
              <OrdSelect v-model="teamFilter" :options="teamStatusFilterOptions" placeholder="全部团队" />
            </div>
          </div>

          <div class="table-scroll">
            <OrdTable>
              <OrdTableHeader>
                <OrdTableCell header>任务编号</OrdTableCell>
                <OrdTableCell header>任务详情</OrdTableCell>
                <OrdTableCell header>创建时间</OrdTableCell>
                <OrdTableCell header>任务状态</OrdTableCell>
                <OrdTableCell header>团队状态</OrdTableCell>
                <OrdTableCell header>队长</OrdTableCell>
                <OrdTableCell header>关联需求</OrdTableCell>
                <OrdTableCell header>进度</OrdTableCell>
                <OrdTableCell header>操作</OrdTableCell>
              </OrdTableHeader>

              <template v-if="loading">
                <OrdTableRow>
                  <OrdTableCell :colspan="9" class="empty-state">加载中...</OrdTableCell>
                </OrdTableRow>
              </template>
              <template v-else-if="loadError">
                <OrdTableRow>
                  <OrdTableCell :colspan="9" class="empty-state">
                    {{ loadError }}
                    <OrdButton variant="ghost" size="sm" @click="loadTasks">重新加载</OrdButton>
                  </OrdTableCell>
                </OrdTableRow>
              </template>
              <template v-else-if="pagedTasks.length === 0">
                <OrdTableRow>
                  <OrdTableCell :colspan="9" class="empty-state">暂无匹配任务，请调整筛选条件。</OrdTableCell>
                </OrdTableRow>
              </template>
              <template v-else>
                <OrdTableRow v-for="task in pagedTasks" :key="task.id" class="task-row">
                  <OrdTableCell data-label="任务编号"><span class="id-text">{{ task.id }}</span></OrdTableCell>
                  <OrdTableCell data-label="任务详情" class="detail-cell">
                    <div class="detail-title">{{ task.title }}</div>
                    <div class="detail-sub">{{ task.description }}</div>
                  </OrdTableCell>
                  <OrdTableCell data-label="创建时间">{{ dateOnly(task.created_at) }}</OrdTableCell>
                  <OrdTableCell data-label="任务状态">
                    <span class="status-pill" :class="`status-pill--${statusVariant(task.status)}`">
                      {{ statusLabel(task.status) }}
                    </span>
                  </OrdTableCell>
                  <OrdTableCell data-label="团队状态">
                    <span class="status-pill" :class="`status-pill--${teamVariant(task.team_status)}`">
                      {{ teamStatusLabel(task.team_status) }}
                    </span>
                  </OrdTableCell>
                  <OrdTableCell data-label="队长">{{ task.leader_name || '-' }}</OrdTableCell>
                  <OrdTableCell data-label="关联需求"><span class="id-text">{{ task.demand_id || '-' }}</span></OrdTableCell>
                  <OrdTableCell data-label="进度">
                    <div class="progress-wrap">
                      <div class="progress-meta">
                        <span>当前阶段</span>
                        <strong>{{ taskStageLabel(task.stage) }}</strong>
                      </div>
                    </div>
                  </OrdTableCell>
                  <OrdTableCell data-label="操作" class="action-cell">
                    <div class="row-actions">
                      <RouterLink
                        v-if="!task.is_deleted"
                        class="detail-btn"
                        :to="{ path: `/tasks/${task.id}`, query: { from: 'taskManagement' } }"
                      >详情</RouterLink>
                      <OrdButton
                        v-if="!task.is_deleted"
                        variant="primary"
                        size="sm"
                        :disabled="!canManageTasks"
                        @click="openEdit(task)"
                      >
                        编辑
                      </OrdButton>
                      <OrdButton v-if="canDeleteTasks" :style="task.is_deleted ? undefined : { color: 'var(--ord-color-red)' }" variant="ghost" size="sm" @click="openDeletion(task)">
                        {{ task.is_deleted ? '恢复任务' : '删除任务' }}
                      </OrdButton>
                    </div>
                  </OrdTableCell>
                </OrdTableRow>
              </template>
            </OrdTable>
          </div>

          <div v-if="taskTotal > 0 && !loadError" class="pagination" aria-label="分页导航">
            <span class="pagination-summary">共 {{ taskTotal }} 条，第 {{ currentPage }} / {{ totalPages }} 页</span>
            <OrdPagination v-model:current-page="currentPage" :total="taskTotal" :page-size="PAGE_SIZE" />
          </div>
        </section>
      </div>
    </main>

    <OrdDialog v-model="deletionOpen">
      <div class="modal-header">
        <h2>{{ deletionTarget?.is_deleted ? '恢复任务？' : '删除任务？' }}</h2>
      </div>
      <div class="edit-form">
        <p>{{ deletionTarget?.title }} · {{ deletionTarget?.id }}</p>
        <template v-if="deletionTarget?.is_deleted">
          <p>删除原因：{{ deletionTarget.delete_reason || '未记录' }}</p>
          <p>删除人：{{ deletionTarget.deleted_by }} · 删除时间：{{ deletionTarget.deleted_at }}</p>
          <p>恢复后将保留原任务状态、阶段和历史记录。</p>
        </template>
        <template v-else>
          <p v-if="['in_progress', 'pending_acceptance'].includes(deletionTarget?.status || '')">该任务正在进行中。</p>
          <p>删除后任务将从大厅和个人列表移除，成员无法继续访问或提交进度。原始需求和历史记录保留，可在已删除列表中恢复。</p>
          <label class="field-label">删除原因（必填，最多 500 字）</label>
          <OrdTextarea v-model="deletionReason" :rows="3" />
        </template>
        <div class="row-actions">
          <OrdButton variant="ghost" :disabled="deletionSaving" @click="deletionOpen = false">取消</OrdButton>
          <OrdButton variant="primary" :style="deletionTarget?.is_deleted ? undefined : { background: 'var(--ord-color-red)' }" :loading="deletionSaving" @click="confirmDeletion">{{ deletionTarget?.is_deleted ? '确认恢复' : '确认删除' }}</OrdButton>
        </div>
      </div>
    </OrdDialog>

    <OrdDialog
      v-model="editOpen"
    >
      <template #trigger></template>

      <div class="modal-header">
        <div>
          <h2>编辑任务状态</h2>
          <p>任务编号、关联需求、团队状态和队长仅展示；可调整标题、任务状态和进度。</p>
        </div>
        <button class="close-button" type="button" aria-label="关闭" @click="editOpen = false">×</button>
      </div>

      <div class="edit-form">
        <div class="form-grid">
          <div class="field">
            <label class="field-label">任务编号</label>
            <OrdInput :model-value="editForm.id" disabled />
          </div>
          <div class="field">
            <label class="field-label">关联需求</label>
            <OrdInput :model-value="editForm.demand_id || '-'" disabled />
          </div>
          <div class="field full">
            <label class="field-label">任务详情</label>
            <OrdInput v-model="editForm.title" />
          </div>
          <div class="field">
            <label class="field-label">任务状态</label>
            <OrdSelect v-model="editForm.status" :options="availableStatusOptions" />
          </div>
          <div class="field">
            <label class="field-label">团队状态</label>
            <OrdInput :model-value="teamStatusLabel(editForm.team_status)" disabled />
          </div>
          <div class="field">
            <label class="field-label">队长</label>
            <OrdInput :model-value="editForm.leader_name || '未配置'" disabled />
          </div>
          <div class="field">
            <label class="field-label">当前阶段</label>
            <OrdSelect
              v-model="editForm.stage"
              :options="stageOptions"
              :disabled="!['in_progress', 'pending_acceptance'].includes(editForm.status)"
            />
          </div>
          <div class="field full">
            <label class="field-label">{{ editForm.status === 'recruiting' ? '管理备注（重新招募时必填，最多 500 字）' : '管理备注' }}</label>
            <OrdTextarea
              v-model="editForm.note"
              placeholder="记录运营侧判断、阻塞点或下一步动作"
              :rows="3"
            />
          </div>
        </div>
      </div>

      <template #footer>
        <OrdButton variant="ghost" @click="editOpen = false">取消</OrdButton>
        <OrdButton variant="primary" :loading="saving" @click="handleSave">保存修改</OrdButton>
      </template>
    </OrdDialog>
  </div>
</template>

<style scoped>
.page-root {
  min-height: 100vh;
}

.brand-row {
  display: flex;
  align-items: center;
  gap: 12px;
  color: inherit;
  text-decoration: none;
}

.brand-mark {
  width: 40px;
  height: 40px;
  display: grid;
  place-items: center;
  color: var(--ord-color-white);
  background: var(--ord-color-blue);
  border-radius: var(--ord-radius-sm);
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0;
  flex-shrink: 0;
}

.brand-name {
  color: var(--ord-color-black);
  font-size: 20px;
  font-weight: 600;
  line-height: 1.15;
  letter-spacing: 0;
}

.brand-caption {
  display: block;
  margin-top: 2px;
  color: var(--ord-color-gray-500);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 1.2px;
  text-transform: uppercase;
}

.profile-trigger {
  position: relative;
}

.profile-button {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  height: 42px;
  padding: 0 10px;
  color: var(--ord-color-black);
  background: var(--ord-color-white);
  border: 1px solid var(--ord-color-border);
  border-radius: var(--ord-radius-sm);
  cursor: pointer;
  font: inherit;
  transition: border-color var(--ord-transition-base), color var(--ord-transition-base);
}

.profile-button:hover {
  color: var(--ord-color-blue);
  border-color: var(--ord-color-blue);
}

.profile-name {
  font-size: 14px;
  font-weight: 600;
}

:deep(.ord-navbar__inner) {
  width: min(1460px, 100%);
  min-height: 76px;
  height: auto;
  margin: 0 auto;
  padding: 16px 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  font-size: 16px;
}

:deep(.ord-navbar__actions) {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: nowrap;
  justify-content: flex-end;
}

:deep(.ord-navbar__brand) {
  flex-shrink: 0;
}

:deep(.ord-navbar__center) {
  flex: 1;
  display: flex;
  justify-content: center;
}

:deep(.ord-navbar) {
  position: fixed;
  inset: 0 0 auto;
  z-index: 20;
  height: auto;
  min-height: 76px;
  padding: 0 32px;
  background: rgba(255, 255, 255, 0.94);
  border-bottom: 1px solid rgba(216, 216, 216, 0.86);
  box-shadow: 0 18px 40px rgba(8, 8, 8, 0.08);
  backdrop-filter: blur(16px);
}

.nav-height-btn {
  height: 42px;
  padding: 0 16px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  cursor: pointer;
  font-size: 15px;
  font-weight: 600;
  text-decoration: none;
}

.profile-card {
  position: absolute;
  top: calc(100% + 12px);
  right: 0;
  width: 260px;
  padding: 16px;
  background: var(--ord-color-white);
  border: 1px solid var(--ord-color-border);
  border-radius: var(--ord-radius-md);
  box-shadow: var(--ord-shadow-cascade);
  opacity: 0;
  visibility: hidden;
  transform: translateY(-4px);
  transition: opacity 160ms ease, transform 160ms ease, visibility 160ms ease;
  z-index: 200;
}

.profile-trigger:hover .profile-card,
.profile-trigger:focus-within .profile-card {
  opacity: 1;
  visibility: visible;
  transform: translateY(0);
}

.profile-card-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--ord-color-border);
}

.profile-card h3 {
  margin: 0 0 4px;
  font-size: 16px;
}

.profile-card p {
  margin: 0;
  color: var(--ord-color-gray-500);
  font-size: 12px;
  line-height: 1.5;
}

.profile-meta {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
  padding-top: 12px;
}

.profile-meta div {
  padding: 10px;
  background: #f7f9ff;
  border: 1px solid rgba(216, 216, 216, 0.7);
  border-radius: var(--ord-radius-sm);
}

.profile-meta span {
  display: block;
  color: var(--ord-color-gray-500);
  font-size: 11px;
}

.profile-meta strong {
  display: block;
  margin-top: 3px;
  font-size: 14px;
}

.logout-link {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 36px;
  margin-top: 12px;
  color: var(--ord-color-red);
  background: rgba(238, 29, 54, 0.08);
  border: 1px solid rgba(238, 29, 54, 0.18);
  border-radius: var(--ord-radius-sm);
  font-size: 13px;
  font-weight: 650;
}

.logout-link:hover {
  background: rgba(238, 29, 54, 0.12);
}

.page-shell {
  min-height: 100vh;
  padding: 112px 32px 48px;
  background:
    radial-gradient(circle at 7% 14%, rgba(20, 110, 245, 0.08), transparent 28%),
    radial-gradient(circle at 91% 18%, rgba(122, 61, 255, 0.08), transparent 26%),
    linear-gradient(180deg, #ffffff 0%, #f7f9ff 100%);
}

.management-frame {
  position: relative;
  width: min(1460px, 100%);
  margin: 0 auto;
  display: grid;
  gap: 16px;
}

.ambient-ring {
  position: fixed;
  width: 280px;
  height: 280px;
  right: 5%;
  top: 18%;
  border: 1px solid rgba(20, 110, 245, 0.14);
  border-radius: 50%;
  pointer-events: none;
  opacity: 0.45;
}

.ambient-node {
  position: fixed;
  width: 12px;
  height: 12px;
  left: 8%;
  bottom: 16%;
  background: var(--ord-color-green);
  border-radius: 50%;
  box-shadow: 38px -22px 0 rgba(122, 61, 255, 0.32), 70px 20px 0 rgba(255, 174, 19, 0.34);
  pointer-events: none;
  opacity: 0.45;
}

.hero-card,
.summary-card,
.table-card {
  background: rgba(255, 255, 255, 0.96);
  border: 1px solid rgba(216, 216, 216, 0.9);
  border-radius: var(--ord-radius-md);
  box-shadow: var(--ord-shadow-cascade);
  backdrop-filter: blur(16px);
}

.hero-card {
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  padding: 32px;
}

.hero-card::after {
  content: "";
  position: absolute;
  width: 190px;
  height: 190px;
  right: -72px;
  top: -94px;
  background: radial-gradient(circle, rgba(20, 110, 245, 0.14), transparent 68%);
  pointer-events: none;
}

.section-label {
  margin: 0 0 10px;
  color: var(--ord-color-blue);
  font-size: 12px;
  font-weight: 650;
  letter-spacing: 1.3px;
  text-transform: uppercase;
}

h1 {
  max-width: 760px;
  margin: 0 0 12px;
  font-size: clamp(34px, 4vw, 56px);
  line-height: 1.04;
  font-weight: 600;
  letter-spacing: 0;
}

.hero-copy {
  max-width: 760px;
  margin: 0;
  color: var(--ord-color-gray-500);
  font-size: 16px;
  line-height: 1.65;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}

.summary-card {
  position: relative;
  overflow: hidden;
  min-height: 112px;
  padding: 22px;
}

.summary-card::before {
  content: "";
  position: absolute;
  inset: 0 auto 0 0;
  width: 4px;
  background: var(--accent, var(--ord-color-blue));
}

.summary-card strong {
  display: block;
  margin-bottom: 8px;
  font-size: 32px;
  line-height: 1;
  font-weight: 600;
}

.summary-card span {
  color: var(--ord-color-gray-500);
  font-size: 14px;
  font-weight: 600;
}

.table-card {
  overflow: hidden;
}

.table-toolbar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
  padding: 24px;
  border-bottom: 1px solid var(--ord-color-border);
}

h2 {
  margin: 0 0 6px;
  font-size: 24px;
  line-height: 1.2;
  font-weight: 600;
}

.toolbar-note {
  margin: 0;
  color: var(--ord-color-gray-500);
  font-size: 14px;
  line-height: 1.65;
}

.toolbar-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
}

.toolbar-actions :deep(.ord-search-box__input),
.toolbar-actions :deep(.ord-select__trigger) {
  height: 42px;
}

.toolbar-actions :deep(.ord-select__trigger) {
  min-width: 150px;
}

.table-scroll {
  width: 100%;
  overflow-x: auto;
}

.table-scroll :deep(.ord-table) {
  border: 0;
  border-radius: 0;
}

.table-scroll :deep(.ord-table__inner) {
  min-width: 1120px;
}

.table-scroll :deep(th),
.table-scroll :deep(td) {
  border-bottom: 1px solid rgba(216, 216, 216, 0.72);
  vertical-align: middle;
}

.table-scroll :deep(th) {
  background: #fbfcff;
}

.id-text {
  color: var(--ord-color-blue);
  font-weight: 650;
  white-space: nowrap;
}

.detail-title {
  margin-bottom: 4px;
  font-weight: 650;
  font-size: 14px;
}

.detail-sub {
  display: -webkit-box;
  overflow: hidden;
  color: var(--ord-color-gray-500);
  font-size: 12px;
  line-height: 1.4;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  padding: 0 8px;
  border-radius: var(--ord-radius-sm);
  font-size: 12px;
  font-weight: 650;
  white-space: nowrap;
}

.status-pill--blue {
  color: var(--ord-color-blue);
  background: rgba(20, 110, 245, 0.1);
}

.status-pill--orange {
  color: #b05a00;
  background: rgba(255, 174, 19, 0.16);
}

.status-pill--green {
  color: #008a15;
  background: rgba(0, 215, 34, 0.12);
}

.status-pill--gray {
  color: var(--ord-color-gray-500);
  background: rgba(90, 90, 90, 0.1);
}

.status-pill--purple {
  color: var(--ord-color-purple);
  background: rgba(122, 61, 255, 0.1);
}

.progress-wrap {
  width: 150px;
}

.progress-meta {
  display: flex;
  justify-content: space-between;
  margin-bottom: 7px;
  color: var(--ord-color-gray-500);
  font-size: 12px;
  font-weight: 600;
}

.row-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.detail-btn {
  min-width: 64px;
  height: 34px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0 14px;
  color: var(--ord-color-blue);
  background: var(--ord-color-white);
  border: 1px solid var(--ord-color-blue);
  border-radius: var(--ord-radius-sm);
  font-size: 13px;
  font-weight: 650;
  text-decoration: none;
  white-space: nowrap;
  transition: background var(--ord-transition-base), color var(--ord-transition-base), transform var(--ord-transition-base);
}

.detail-btn:hover {
  color: var(--ord-color-white);
  background: var(--ord-color-blue);
  transform: translateX(6px);
}

.empty-state {
  padding: 34px;
  color: var(--ord-color-gray-500);
  text-align: center;
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px;
  border-top: 1px solid var(--ord-color-border);
  background: rgba(255, 255, 255, 0.92);
}

.pagination-summary {
  color: var(--ord-color-gray-500);
  font-size: 13px;
  font-weight: 600;
}

.edit-form {
  padding: 24px;
  max-height: 58vh;
  overflow-y: auto;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 14px;
}

.field {
  display: grid;
  gap: 7px;
}

.field.full {
  grid-column: 1 / -1;
}

.field-label {
  color: var(--ord-color-gray-700);
  font-size: 12px;
  font-weight: 650;
  letter-spacing: 0.8px;
  text-transform: uppercase;
}

@media (max-width: 992px) {
  .page-shell {
    padding: 112px 20px 32px;
  }

  .summary-grid {
    grid-template-columns: repeat(2, 1fr);
  }

  .hero-card,
  .table-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .toolbar-actions {
    justify-content: flex-start;
  }
}

@media (max-width: 768px) {
  :deep(.ord-navbar) {
    padding: 0 16px;
  }

  .brand-caption,
  .profile-name {
    display: none;
  }

  .brand-name {
    font-size: 16px;
  }

  .nav-height-btn {
    display: none;
  }

  :deep(.ord-navbar__inner) {
    gap: 8px;
  }

  :deep(.ord-navbar__actions) {
    flex: 0 0 auto;
  }

  .page-shell {
    padding: 96px 16px 32px;
  }

  .summary-grid,
  .form-grid {
    grid-template-columns: 1fr;
  }

  .pagination {
    align-items: stretch;
    flex-direction: column;
  }
}

:global(.ord-dialog__overlay) {
  background: rgba(8, 8, 8, 0.42);
  backdrop-filter: blur(8px);
}

:global(.ord-dialog__content) {
  padding: 0;
}

:global(.ord-dialog__footer) {
  margin-top: 0;
  padding: 18px 24px 24px;
  border-top: 1px solid #ececec;
}

.modal-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 24px;
  border-bottom: 1px solid #ececec;
}

.modal-header h2 {
  margin: 0;
  font-size: 22px;
  font-weight: 600;
  color: var(--ord-color-black);
  line-height: 1.2;
}

.modal-header p {
  margin: 6px 0 0;
  font-size: 15px;
  color: var(--ord-color-gray-500);
}

.close-button {
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  color: var(--ord-color-black);
  background: var(--ord-color-white);
  border: 1px solid var(--ord-color-border);
  border-radius: var(--ord-radius-sm);
  font-size: 20px;
  line-height: 1;
  cursor: pointer;
  transition: var(--ord-transition-base);
}

.close-button:hover {
  color: var(--ord-color-blue);
  border-color: var(--ord-color-blue);
}

@media (max-width: 768px) {
  .table-toolbar {
    gap: 14px;
    padding: 18px 16px;
  }

  .toolbar-actions {
    display: grid;
    grid-template-columns: 1fr;
    width: 100%;
    gap: 8px;
  }

  .toolbar-actions :deep(.ord-search-box),
  .toolbar-actions :deep(.ord-select__trigger) {
    width: 100% !important;
    min-width: 0;
  }

  .table-scroll {
    overflow-x: hidden;
    padding: 12px;
    background: var(--ord-color-bg-subtle);
  }

  .table-scroll :deep(.ord-table),
  .table-scroll :deep(.ord-table__inner),
  .table-scroll :deep(tbody) {
    display: block;
    min-width: 0;
    width: 100%;
  }

  .table-scroll :deep(thead) {
    display: none;
  }

  .table-scroll :deep(.task-row) {
    display: block;
    margin-bottom: 12px;
    padding: 8px 14px;
    background: var(--ord-color-white);
    border: 1px solid var(--ord-color-border);
    border-radius: var(--ord-radius-md);
    box-shadow: var(--ord-shadow-subtle);
  }

  .table-scroll :deep(.task-row:last-child) {
    margin-bottom: 0;
  }

  .table-scroll :deep(.task-row > td) {
    display: grid;
    grid-template-columns: minmax(72px, 26%) minmax(0, 1fr);
    align-items: start;
    gap: 10px;
    width: 100%;
    min-height: 44px;
    padding: 10px 0;
    border-bottom: 1px solid var(--ord-color-border);
    overflow-wrap: anywhere;
  }

  .table-scroll :deep(.task-row > td:last-child) {
    border-bottom: 0;
  }

  .table-scroll :deep(.task-row > td::before) {
    content: attr(data-label);
    color: var(--ord-color-gray-500);
    font-size: 12px;
    line-height: 1.5;
    font-weight: 650;
  }

  .table-scroll :deep(.task-row .detail-cell),
  .table-scroll :deep(.task-row .action-cell) {
    display: block;
  }

  .table-scroll :deep(.task-row .detail-cell::before),
  .table-scroll :deep(.task-row .action-cell::before) {
    display: block;
    margin-bottom: 6px;
  }

  .table-scroll :deep(.task-row .progress-wrap) {
    width: 100%;
  }

  .table-scroll :deep(.task-row .row-actions) {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }

  .table-scroll :deep(.task-row .row-actions > *) {
    min-height: 44px;
  }

  .close-button {
    width: 44px;
    height: 44px;
  }

  .modal-header {
    padding: 18px 16px;
  }

  .modal-header h2 {
    font-size: 20px;
  }

  .modal-header p {
    font-size: 14px;
    line-height: 1.5;
  }

  .edit-form {
    max-height: 52dvh;
    padding: 18px 16px;
  }

  :global(.ord-dialog__footer) {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    width: 100%;
    margin-inline: 0;
    padding: 12px 16px calc(12px + var(--ord-mobile-bottom-space));
    box-sizing: border-box;
  }

  :global(.ord-dialog__footer > *) {
    min-height: 44px;
  }
}
</style>
