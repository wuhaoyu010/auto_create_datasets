<template>
  <div class="page-container project-list-page">
    <!-- 页面头部 -->
    <div class="page-header">
      <div class="page-header__left">
        <h1 class="page-title">项目管理</h1>
        <p class="page-subtitle">管理合成数据集项目、类别定义和素材</p>
      </div>
      <div class="page-header__right">
        <el-button type="primary" @click="openCreateDialog">
          <el-icon><Plus /></el-icon>
          <span>新建项目</span>
        </el-button>
      </div>
    </div>

    <!-- 工具栏：统计标签 + 搜索 -->
    <div class="toolbar">
      <div class="filter-tabs">
        <button
          v-for="tab in filterTabs"
          :key="tab.value"
          class="filter-tab"
          :class="{ 'filter-tab--active': statusFilter === tab.value }"
          @click="statusFilter = tab.value"
        >
          <span class="filter-tab__label">{{ tab.label }}</span>
          <span class="filter-tab__count">{{ tab.count }}</span>
        </button>
      </div>
      <el-input
        v-model="searchKeyword"
        placeholder="搜索项目名称..."
        :prefix-icon="Search"
        clearable
        class="search-input"
      />
    </div>

    <!-- 骨架屏 -->
    <div v-if="loading" class="project-grid">
      <div v-for="i in 3" :key="`sk-${i}`" class="skeleton-card skeleton-card--project">
        <el-skeleton :rows="5" animated>
          <template #template>
            <el-skeleton-item variant="h3" style="width: 50%" />
            <el-skeleton-item variant="text" style="margin-top: 16px; width: 30%" />
            <div style="margin-top: 16px; display: flex; gap: 8px">
              <el-skeleton-item variant="text" style="width: 60px" />
              <el-skeleton-item variant="text" style="width: 60px" />
              <el-skeleton-item variant="text" style="width: 60px" />
            </div>
            <el-skeleton-item variant="text" style="margin-top: 20px; width: 100%" />
            <el-skeleton-item variant="text" style="margin-top: 12px; width: 100%" />
          </template>
        </el-skeleton>
      </div>
    </div>

    <!-- 空状态 -->
    <div v-else-if="filteredProjects.length === 0" class="empty-state empty-state--card">
      <el-icon class="empty-state__icon"><FolderOpened /></el-icon>
      <div class="empty-state__title">暂无项目</div>
      <div class="empty-state__description">
        {{ searchKeyword || statusFilter !== 'all' ? '没有符合条件的项目，试试调整筛选条件' : '点击"新建项目"开始创建你的第一个合成数据集项目' }}
      </div>
      <el-button v-if="!searchKeyword && statusFilter === 'all'" type="primary" @click="openCreateDialog">
        <el-icon><Plus /></el-icon>
        新建项目
      </el-button>
    </div>

    <!-- 项目卡片网格 -->
    <div v-else class="project-grid">
      <div
        v-for="project in filteredProjects"
        :key="project.project_id"
        class="project-card"
        @click="goDetail(project.project_id)"
      >
        <div class="project-card__header">
          <h3 class="project-card__name" :title="project.name">{{ project.name }}</h3>
          <span
            class="status-badge"
            :class="project.status === 'active' ? 'status-badge--success' : 'status-badge--neutral'"
          >
            <span class="status-badge__dot"></span>
            {{ project.status === 'active' ? '活跃' : '已归档' }}
          </span>
        </div>

        <div class="project-card__classes">
          <template v-if="(project.class_schema || []).length">
            <span
              v-for="cls in (project.class_schema || []).slice(0, 3)"
              :key="cls.class_name"
              class="class-chip"
              :style="{ '--chip-color': cls.color }"
            >
              {{ cls.class_name }}
            </span>
            <span
              v-if="(project.class_schema || []).length > 3"
              class="class-chip class-chip--more"
            >
              +{{ (project.class_schema || []).length - 3 }}
            </span>
          </template>
          <span v-else class="no-classes">暂无类别</span>
        </div>

        <div class="project-card__stats">
          <div class="stat-item">
            <el-icon class="stat-item__icon stat-item__icon--defect"><Box /></el-icon>
            <div class="stat-item__body">
              <span class="stat-item__value">{{ (project as any).defect_count ?? 0 }}</span>
              <span class="stat-item__label">缺陷样本</span>
            </div>
          </div>
          <div class="stat-item">
            <el-icon class="stat-item__icon stat-item__icon--bg"><Picture /></el-icon>
            <div class="stat-item__body">
              <span class="stat-item__value">{{ (project as any).background_count ?? 0 }}</span>
              <span class="stat-item__label">背景图</span>
            </div>
          </div>
        </div>

        <div class="project-card__footer">
          <span class="project-card__time">
            <el-icon><Clock /></el-icon>
            {{ formatRelativeTime(project.created_at) }}
          </span>
          <div class="project-card__actions" @click.stop>
            <el-button text size="small" @click="goDetail(project.project_id)">
              <el-icon><View /></el-icon>
              查看
            </el-button>
            <el-button text size="small" @click="handleToggleStatus(project)">
              {{ project.status === 'active' ? '归档' : '恢复' }}
            </el-button>
            <el-button text size="small" type="danger" @click="handleDelete(project)">
              <el-icon><Delete /></el-icon>
            </el-button>
          </div>
        </div>
      </div>
    </div>

    <!-- 新建项目对话框 -->
    <el-dialog
      v-model="createDialogVisible"
      title="新建项目"
      width="680px"
      @closed="resetCreateForm"
    >
      <el-form
        ref="createFormRef"
        :model="createForm"
        :rules="createRules"
        label-width="100px"
        label-position="top"
      >
        <el-form-item label="项目名称" prop="name">
          <el-input
            v-model="createForm.name"
            placeholder="请输入项目名称（3-50字符）"
            maxlength="50"
            show-word-limit
          />
        </el-form-item>
        <el-form-item label="类别配置" required>
          <div class="class-schema-list">
            <div
              v-for="(item, index) in createForm.class_schema"
              :key="index"
              class="class-schema-row"
            >
              <el-input
                v-model="item.class_name"
                placeholder="类别名称"
                class="class-schema-row__name"
              />
              <el-select
                v-model="item.annotation_type"
                placeholder="标注类型"
                class="class-schema-row__type"
              >
                <el-option
                  v-for="t in annotationTypes"
                  :key="t.value"
                  :label="t.label"
                  :value="t.value"
                />
              </el-select>
              <el-color-picker v-model="item.color" />
              <el-button
                type="danger"
                :icon="Delete"
                circle
                size="small"
                :disabled="createForm.class_schema.length <= 1"
                @click="removeClass(index)"
              />
            </div>
            <el-button type="primary" plain :icon="Plus" @click="addClass">
              添加类别
            </el-button>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitCreate">
          确认创建
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import {
  Plus,
  Search,
  Delete,
  View,
  Box,
  Picture,
  Clock,
  FolderOpened,
} from '@element-plus/icons-vue'
import { useSynthesisStore } from '@/stores/synthesis'
import { useApi } from '@/composables/useApi'
import type { Project, ClassSchema } from '@/types/synthesis'

type AnnotationType = ClassSchema['annotation_type']
type StatusFilter = 'all' | 'active' | 'archived'

interface ClassSchemaForm {
  class_name: string
  annotation_type: AnnotationType
  color: string
}

const router = useRouter()
const store = useSynthesisStore()
const { call, confirm } = useApi()

const annotationTypes: { label: string; value: AnnotationType }[] = [
  { label: 'Box', value: 'box' },
  { label: 'Polygon', value: 'polygon' },
  { label: 'OBB', value: 'obb' },
  { label: 'Keypoints', value: 'keypoints' },
]

const presetColors = [
  '#4F46E5', '#10B981', '#F59E0B', '#EF4444', '#3B82F6',
  '#8B5CF6', '#EC4899', '#14B8A6', '#F97316', '#84CC16',
]

const loading = computed(() => store.loading)

const statusFilter = ref<StatusFilter>('all')
const searchKeyword = ref('')
const debouncedKeyword = ref('')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchKeyword, (val) => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    debouncedKeyword.value = val
  }, 300)
})

const filterTabs = computed(() => {
  const all = store.projects
  return [
    { label: '全部', value: 'all' as const, count: all.length },
    { label: '活跃', value: 'active' as const, count: all.filter(p => p.status === 'active').length },
    { label: '已归档', value: 'archived' as const, count: all.filter(p => p.status === 'archived').length },
  ]
})

const filteredProjects = computed(() => {
  let list = store.projects as Project[]
  if (statusFilter.value !== 'all') {
    list = list.filter(p => p.status === statusFilter.value)
  }
  const kw = debouncedKeyword.value.trim().toLowerCase()
  if (kw) {
    list = list.filter(p => p.name.toLowerCase().includes(kw))
  }
  return list
})

const loadProjects = async () => {
  await store.fetchProjects()
  if (store.error) {
    ElMessage.error(store.error)
  }
}

// 新建项目
const createDialogVisible = ref(false)
const submitting = ref(false)
const createFormRef = ref<FormInstance>()
const createForm = reactive<{ name: string; class_schema: ClassSchemaForm[] }>({
  name: '',
  class_schema: [{ class_name: '', annotation_type: 'box', color: presetColors[0] }],
})

const createRules: FormRules = {
  name: [
    { required: true, message: '请输入项目名称', trigger: 'blur' },
    { min: 3, max: 50, message: '长度在 3 到 50 个字符', trigger: 'blur' },
  ],
}

const addClass = () => {
  const idx = createForm.class_schema.length
  createForm.class_schema.push({
    class_name: '',
    annotation_type: 'box',
    color: presetColors[idx % presetColors.length],
  })
}

const removeClass = (index: number) => {
  if (createForm.class_schema.length <= 1) {
    ElMessage.warning('至少保留一个类别')
    return
  }
  createForm.class_schema.splice(index, 1)
}

const resetCreateForm = () => {
  createForm.name = ''
  createForm.class_schema = [{ class_name: '', annotation_type: 'box', color: presetColors[0] }]
  createFormRef.value?.clearValidate()
}

const openCreateDialog = () => {
  createDialogVisible.value = true
}

const submitCreate = async () => {
  if (!createFormRef.value) return
  await createFormRef.value.validate(async (valid) => {
    if (!valid) return
    const hasEmpty = createForm.class_schema.some(c => !c.class_name.trim())
    if (hasEmpty) {
      ElMessage.warning('请填写所有类别名称')
      return
    }
    submitting.value = true
    const result = await call(
      () => store.createProject({
        name: createForm.name.trim(),
        class_schema: createForm.class_schema.map(c => ({
          class_name: c.class_name.trim(),
          annotation_type: c.annotation_type,
          color: c.color,
        })),
      }),
      { successMsg: '项目创建成功' }
    )
    submitting.value = false
    if (result) {
      createDialogVisible.value = false
    }
  })
}

// 状态切换
const handleToggleStatus = async (project: Project) => {
  const newStatus = project.status === 'active' ? 'archived' : 'active'
  const action = newStatus === 'archived' ? '归档' : '恢复'
  const ok = await confirm(
    `确认将项目「${project.name}」${action}？`,
    `${action}项目`
  )
  if (!ok) return
  await call(
    () => store.updateProjectStatus(project.project_id, newStatus),
    { successMsg: `${action}成功` }
  )
}

// 删除
const handleDelete = async (project: Project) => {
  const ok = await confirm(
    `确认删除项目「${project.name}」？此操作不可恢复。`,
    '删除项目',
    'error'
  )
  if (!ok) return
  await call(
    () => store.deleteProject(project.project_id),
    { successMsg: '删除成功' }
  )
}

const goDetail = (id: string) => {
  router.push(`/synthesis/projects/${id}`)
}

const formatRelativeTime = (dateString: string): string => {
  if (!dateString) return '-'
  const date = new Date(dateString)
  const now = new Date()
  const diffMs = now.getTime() - date.getTime()
  const diffSec = Math.floor(diffMs / 1000)
  const diffMin = Math.floor(diffSec / 60)
  const diffHour = Math.floor(diffMin / 60)
  const diffDay = Math.floor(diffHour / 24)
  if (diffSec < 0) return date.toLocaleDateString('zh-CN')
  if (diffSec < 60) return '刚刚'
  if (diffMin < 60) return `${diffMin}分钟前`
  if (diffHour < 24) return `${diffHour}小时前`
  if (diffDay < 30) return `${diffDay}天前`
  return date.toLocaleDateString('zh-CN')
}

onMounted(() => {
  loadProjects()
})
</script>

<style scoped>
.project-list-page {
  padding: var(--space-xl);
  max-width: var(--content-max-width);
  margin: 0 auto;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: var(--space-xl);
  gap: var(--space-lg);
}

.page-header__left {
  flex: 1;
  min-width: 0;
}

.page-title {
  font-size: var(--font-size-2xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-xs);
  line-height: 1.3;
}

.page-subtitle {
  font-size: var(--font-size-base);
  color: var(--color-text-secondary);
}

.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-lg);
  margin-bottom: var(--space-xl);
  flex-wrap: wrap;
}

.filter-tabs {
  display: inline-flex;
  gap: var(--space-xs);
  background-color: var(--color-bg-alt);
  padding: var(--space-xs);
  border-radius: var(--radius-lg);
}

.filter-tab {
  display: inline-flex;
  align-items: center;
  gap: var(--space-sm);
  padding: var(--space-sm) var(--space-lg);
  border: none;
  background: transparent;
  border-radius: var(--radius-md);
  cursor: pointer;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-secondary);
  transition: all var(--transition-fast);
  font-family: inherit;
}

.filter-tab:hover {
  color: var(--color-text-primary);
  background-color: var(--color-surface);
}

.filter-tab--active {
  background-color: var(--color-surface);
  color: var(--color-primary);
  box-shadow: var(--shadow-xs);
}

.filter-tab__count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: var(--radius-full);
  background-color: var(--color-bg-alt);
  color: var(--color-text-tertiary);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
}

.filter-tab--active .filter-tab__count {
  background-color: var(--color-primary-bg);
  color: var(--color-primary);
}

.search-input {
  width: 280px;
}

.project-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--space-lg);
}

.skeleton-card--project {
  padding: var(--space-xl);
  min-height: 200px;
}

.project-card {
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-xl);
  cursor: pointer;
  transition: all var(--transition-base);
  display: flex;
  flex-direction: column;
  gap: var(--space-md);
}

.project-card:hover {
  border-color: var(--color-primary-lighter);
  box-shadow: var(--shadow-lg);
  transform: translateY(-2px);
}

.project-card__header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--space-md);
}

.project-card__name {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
  min-width: 0;
}

.project-card__classes {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
  min-height: 24px;
  align-items: center;
}

.class-chip {
  display: inline-flex;
  align-items: center;
  padding: 3px 10px 3px 20px;
  border-radius: var(--radius-full);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-medium);
  background-color: var(--color-bg-alt);
  color: var(--color-text-secondary);
  position: relative;
  line-height: 1.5;
}

.class-chip::before {
  content: '';
  position: absolute;
  left: 8px;
  top: 50%;
  transform: translateY(-50%);
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background-color: var(--chip-color, var(--color-primary));
}

.class-chip--more {
  padding: 3px 10px;
  background-color: var(--color-primary-bg);
  color: var(--color-primary);
}

.class-chip--more::before {
  display: none;
}

.no-classes {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  font-style: italic;
}

.project-card__stats {
  display: flex;
  gap: var(--space-xl);
  padding: var(--space-md) 0;
  border-top: 1px solid var(--color-border-light);
  border-bottom: 1px solid var(--color-border-light);
}

.stat-item {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}

.stat-item__icon {
  font-size: 20px;
  padding: var(--space-sm);
  border-radius: var(--radius-md);
}

.stat-item__icon--defect {
  color: var(--color-warning);
  background-color: var(--color-warning-bg);
}

.stat-item__icon--bg {
  color: var(--color-info);
  background-color: var(--color-info-bg);
}

.stat-item__body {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
}

.stat-item__value {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
}

.stat-item__label {
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
  margin-top: 2px;
}

.project-card__footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-sm);
}

.project-card__time {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.project-card__actions {
  display: flex;
  align-items: center;
  gap: 0;
}

.empty-state--card {
  background-color: var(--color-surface);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-3xl) var(--space-xl);
}

.class-schema-list {
  width: 100%;
}

.class-schema-row {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  margin-bottom: var(--space-sm);
}

.class-schema-row__name {
  flex: 1;
}

.class-schema-row__type {
  width: 150px;
}

@media (max-width: 768px) {
  .toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .search-input {
    width: 100%;
  }

  .filter-tabs {
    overflow-x: auto;
  }
}
</style>
