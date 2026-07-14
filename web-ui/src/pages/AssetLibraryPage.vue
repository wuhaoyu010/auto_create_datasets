<template>
  <div class="page-container asset-library-page">
    <!-- 页面头部 -->
    <div class="page-header">
      <div class="page-header__left">
        <h1 class="page-title">素材库</h1>
        <p class="page-subtitle">管理合成素材，支持PNG上传与CVAT批量提取</p>
      </div>
      <div class="page-header__right">
        <el-button type="primary" @click="showUploadDialog = true">
          <el-icon><Upload /></el-icon>
          <span>上传PNG</span>
        </el-button>
        <el-button type="success" plain @click="handleExtractCVAT">
          <el-icon><Download /></el-icon>
          <span>批量提取CVAT</span>
        </el-button>
      </div>
    </div>

    <!-- 工具栏：筛选 + 搜索 + 刷新 -->
    <div class="toolbar">
      <div class="toolbar__filters">
        <el-select
          v-model="filters.category"
          placeholder="全部类别"
          clearable
          class="filter-select"
          @change="handleFilterChange"
        >
          <el-option label="吸烟" value="smoking" />
          <el-option label="烟雾" value="smoke" />
          <el-option label="手机" value="phone" />
          <el-option label="火焰" value="fire" />
          <el-option label="其他" value="other" />
        </el-select>

        <el-select
          v-model="filters.source"
          placeholder="全部来源"
          clearable
          class="filter-select"
          @change="handleFilterChange"
        >
          <el-option label="CVAT导入" value="cvat_import" />
          <el-option label="手动上传" value="manual_upload" />
        </el-select>

        <el-input
          v-model="searchKeyword"
          placeholder="搜索文件名..."
          :prefix-icon="Search"
          clearable
          class="search-input"
        />
      </div>

      <el-button :icon="Refresh" @click="handleRefresh">刷新</el-button>
    </div>

    <!-- 类别统计标签 -->
    <div class="category-tabs">
      <button
        v-for="tab in categoryTabs"
        :key="tab.value"
        class="filter-tab"
        :class="{ 'filter-tab--active': filters.category === tab.value }"
        @click="setCategoryFilter(tab.value)"
      >
        <span class="filter-tab__label">{{ tab.label }}</span>
        <span class="filter-tab__count">{{ tab.count }}</span>
      </button>
    </div>

    <!-- 骨架屏 -->
    <div v-if="loading" class="assets-grid">
      <div
        v-for="i in 6"
        :key="`sk-${i}`"
        class="skeleton-card skeleton-card--asset"
      >
        <el-skeleton :rows="4" animated>
          <template #template>
            <el-skeleton-item variant="image" style="width: 100%; height: 150px" />
            <el-skeleton-item variant="h3" style="margin-top: 12px; width: 70%" />
            <el-skeleton-item variant="text" style="margin-top: 12px; width: 40%" />
            <el-skeleton-item variant="text" style="margin-top: 8px; width: 50%" />
          </template>
        </el-skeleton>
      </div>
    </div>

    <!-- 空状态 -->
    <div v-else-if="filteredAssets.length === 0" class="empty-state empty-state--card">
      <el-icon class="empty-state__icon"><Picture /></el-icon>
      <div class="empty-state__title">暂无素材</div>
      <div class="empty-state__description">
        {{ hasActiveFilter ? '没有符合筛选条件的素材，试试调整筛选条件' : '点击"上传PNG"或"批量提取CVAT"开始添加素材' }}
      </div>
      <el-button v-if="!hasActiveFilter" type="primary" @click="showUploadDialog = true">
        <el-icon><Upload /></el-icon>
        上传PNG
      </el-button>
    </div>

    <!-- 素材卡片网格 -->
    <div v-else class="assets-grid">
      <div
        v-for="asset in filteredAssets"
        :key="asset.id"
        class="asset-card"
      >
        <div class="asset-card__preview">
          <el-image
            :src="asset.thumbnail_url || asset.file_url"
            :preview-src-list="[asset.file_url]"
            fit="contain"
            class="preview-image"
          >
            <template #error>
              <div class="image-placeholder">
                <el-icon><Picture /></el-icon>
              </div>
            </template>
            <template #placeholder>
              <div class="image-placeholder">
                <el-icon class="is-loading"><Loading /></el-icon>
              </div>
            </template>
          </el-image>
        </div>

        <div class="asset-card__body">
          <div class="asset-card__name" :title="asset.filename">{{ asset.filename }}</div>
          <div class="asset-card__meta">
            <span class="status-badge" :class="getCategoryBadgeClass(asset.category)">
              <span class="status-badge__dot"></span>
              {{ getCategoryText(asset.category) }}
            </span>
            <span class="status-badge" :class="getSourceBadgeClass(asset.source)">
              <span class="status-badge__dot"></span>
              {{ getSourceText(asset.source) }}
            </span>
          </div>
          <div class="asset-card__size">
            <el-icon><FullScreen /></el-icon>
            {{ asset.width }} × {{ asset.height }}
          </div>
        </div>

        <div class="asset-card__footer">
          <span class="asset-card__time">
            <el-icon><Clock /></el-icon>
            {{ formatRelativeTime(asset.created_at) }}
          </span>
          <el-button
            text
            type="danger"
            size="small"
            :loading="deletingIds.includes(asset.id)"
            @click="handleDelete(asset.id)"
          >
            <el-icon><Delete /></el-icon>
            删除
          </el-button>
        </div>
      </div>
    </div>

    <!-- 分页 -->
    <el-pagination
      v-if="!loading && total > pageSize"
      :current-page="currentPage"
      :page-size="pageSize"
      :total="total"
      layout="total, prev, pager, next"
      class="pagination"
      @current-change="handlePageChange"
    />

    <!-- 上传对话框 -->
    <el-dialog
      v-model="showUploadDialog"
      title="上传素材"
      width="520px"
      @closed="resetUploadForm"
    >
      <el-form :model="uploadForm" label-position="top">
        <el-form-item label="素材类别">
          <el-select v-model="uploadForm.category" style="width: 100%">
            <el-option label="吸烟" value="smoking" />
            <el-option label="烟雾" value="smoke" />
            <el-option label="手机" value="phone" />
            <el-option label="火焰" value="fire" />
            <el-option label="其他" value="other" />
          </el-select>
        </el-form-item>

        <el-form-item label="PNG文件">
          <el-upload
            ref="uploadRef"
            drag
            action="#"
            :auto-upload="false"
            :on-change="handleFileChange"
            :on-remove="handleFileRemove"
            accept="image/png"
            :limit="1"
          >
            <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
            <div class="el-upload__text">
              拖拽PNG文件到此处或<em>点击上传</em>
            </div>
            <template #tip>
              <div class="el-upload__tip">仅支持PNG格式</div>
            </template>
          </el-upload>
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="showUploadDialog = false">取消</el-button>
        <el-button type="primary" :loading="uploading" @click="handleUpload">
          确认上传
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import {
  Upload,
  Download,
  Refresh,
  Picture,
  Delete,
  UploadFilled,
  Search,
  Clock,
  FullScreen,
  Loading,
} from '@element-plus/icons-vue'
import type { UploadFile, UploadInstance } from 'element-plus'
import type { Asset, AssetCategory, AssetSource } from '@/types'
import { useAssetStore } from '@/stores'
import { useApi } from '@/composables/useApi'

const assetStore = useAssetStore()
const { call, confirm } = useApi()

const loading = ref(false)
const uploading = ref(false)
const showUploadDialog = ref(false)
const deletingIds = ref<string[]>([])
const uploadFile = ref<UploadFile | null>(null)
const uploadRef = ref<UploadInstance>()

// 素材数据
const allAssets = computed<Asset[]>(() => assetStore.assets)
const total = ref(0)
const currentPage = ref(1)
const pageSize = ref(20)

// 筛选条件
const filters = ref<{
  category?: AssetCategory
  source?: AssetSource
}>({})

// 搜索关键字（带防抖）
const searchKeyword = ref('')
const debouncedKeyword = ref('')
let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchKeyword, (val) => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    debouncedKeyword.value = val
    currentPage.value = 1
  }, 300)
})

// 客户端过滤（兼容搜索 + 分页）
const filteredAssets = computed(() => {
  let list = allAssets.value
  if (filters.value.source) {
    list = list.filter(a => a.source === filters.value.source)
  }
  const kw = debouncedKeyword.value.trim().toLowerCase()
  if (kw) {
    list = list.filter(a => a.filename.toLowerCase().includes(kw))
  }
  return list
})

const hasActiveFilter = computed(() => {
  return !!(filters.value.category || filters.value.source || debouncedKeyword.value.trim())
})

// 类别统计标签
const categoryTabs = computed(() => {
  const base = allAssets.value
  const countBy = (cat: AssetCategory | undefined) =>
    cat ? base.filter(a => a.category === cat).length : base.length
  return [
    { label: '全部', value: undefined as AssetCategory | undefined, count: base.length },
    { label: '吸烟', value: 'smoking' as AssetCategory, count: countBy('smoking') },
    { label: '烟雾', value: 'smoke' as AssetCategory, count: countBy('smoke') },
    { label: '手机', value: 'phone' as AssetCategory, count: countBy('phone') },
    { label: '火焰', value: 'fire' as AssetCategory, count: countBy('fire') },
    { label: '其他', value: 'other' as AssetCategory, count: countBy('other') },
  ]
})

const setCategoryFilter = (cat: AssetCategory | undefined) => {
  filters.value.category = cat
  currentPage.value = 1
}

// 上传表单
const uploadForm = ref<{ category: AssetCategory }>({
  category: 'other'
})

// 徽章样式映射
const getCategoryBadgeClass = (category: AssetCategory) => {
  const map: Record<AssetCategory, string> = {
    smoking: 'status-badge--danger',
    smoke: 'status-badge--warning',
    phone: 'status-badge--info',
    fire: 'status-badge--danger',
    other: 'status-badge--neutral'
  }
  return map[category] || 'status-badge--neutral'
}

const getCategoryText = (category: AssetCategory) => {
  const map: Record<AssetCategory, string> = {
    smoking: '吸烟',
    smoke: '烟雾',
    phone: '手机',
    fire: '火焰',
    other: '其他'
  }
  return map[category] || category
}

const getSourceBadgeClass = (source: AssetSource) => {
  const map: Record<AssetSource, string> = {
    cvat_import: 'status-badge--success',
    manual_upload: 'status-badge--info'
  }
  return map[source] || 'status-badge--neutral'
}

const getSourceText = (source: AssetSource) => {
  const map: Record<AssetSource, string> = {
    cvat_import: 'CVAT导入',
    manual_upload: '手动上传'
  }
  return map[source] || '未知'
}

// 相对时间格式化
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

// 数据加载
const fetchAssets = async () => {
  loading.value = true
  const data = await call(() => assetStore.fetchAssets({
    category: filters.value.category,
    source: filters.value.source,
    page: currentPage.value,
    pageSize: pageSize.value
  }))
  if (data) {
    total.value = (data as any).total ?? allAssets.value.length
  }
  loading.value = false
}

const handleFilterChange = async () => {
  currentPage.value = 1
  await fetchAssets()
}

const handleRefresh = async () => {
  await fetchAssets()
}

const handlePageChange = async (page: number) => {
  currentPage.value = page
  await fetchAssets()
}

// 上传
const handleFileChange = (file: UploadFile) => {
  uploadFile.value = file
}

const handleFileRemove = () => {
  uploadFile.value = null
}

const resetUploadForm = () => {
  uploadFile.value = null
  uploadForm.value.category = 'other'
  uploadRef.value?.clearFiles()
}

const handleUpload = async () => {
  if (!uploadFile.value) {
    await confirm('请先选择要上传的PNG文件', '提示', 'info')
    return
  }

  uploading.value = true
  const formData = new FormData()
  formData.append('file', uploadFile.value.raw as File)
  formData.append('category', uploadForm.value.category)

  const result = await call(() => assetStore.uploadAsset(formData), {
    successMsg: '上传成功'
  })
  uploading.value = false

  if (result) {
    showUploadDialog.value = false
    await fetchAssets()
  }
}

// 删除
const handleDelete = async (assetId: string) => {
  const ok = await confirm('确认删除该素材？此操作不可恢复。', '删除素材', 'error')
  if (!ok) return

  deletingIds.value.push(assetId)
  const result = await call(() => assetStore.deleteAsset(assetId), {
    successMsg: '删除成功'
  })
  deletingIds.value = deletingIds.value.filter(id => id !== assetId)

  if (result) {
    await fetchAssets()
  }
}

// 批量提取CVAT
const handleExtractCVAT = async () => {
  const ok = await confirm(
    '确认从CVAT批量提取素材？这将解析CVAT标注数据并提取素材。',
    '批量提取',
    'info'
  )
  if (!ok) return

  const result = await call<{ count: number }>(() => assetStore.extractFromCVAT())
  if (result) {
    await fetchAssets()
  }
}

// 生命周期
onMounted(async () => {
  await fetchAssets()
})
</script>

<style scoped lang="scss">
.asset-library-page {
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

.page-header__right {
  display: flex;
  gap: var(--space-sm);
  flex-shrink: 0;
}

.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-lg);
  margin-bottom: var(--space-md);
  flex-wrap: wrap;
}

.toolbar__filters {
  display: flex;
  align-items: center;
  gap: var(--space-sm);
  flex-wrap: wrap;
}

.filter-select {
  width: 150px;
}

.search-input {
  width: 240px;
}

.category-tabs {
  display: inline-flex;
  gap: var(--space-xs);
  background-color: var(--color-bg-alt);
  padding: var(--space-xs);
  border-radius: var(--radius-lg);
  margin-bottom: var(--space-xl);
  flex-wrap: wrap;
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

.assets-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: var(--space-lg);
}

.skeleton-card--asset {
  padding: var(--space-md);
  min-height: 280px;
}

.asset-card {
  background-color: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  transition: all var(--transition-base);
}

.asset-card:hover {
  border-color: var(--color-primary-lighter);
  box-shadow: var(--shadow-lg);
  transform: translateY(-2px);
}

.asset-card__preview {
  width: 100%;
  height: 160px;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--color-bg-alt);
  overflow: hidden;
}

.preview-image {
  width: 100%;
  height: 100%;
}

.image-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  color: var(--color-text-tertiary);
  font-size: 40px;
}

.asset-card__body {
  padding: var(--space-md);
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: var(--space-sm);
}

.asset-card__name {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.asset-card__meta {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-xs);
}

.asset-card__size {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.asset-card__footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-sm);
  padding: var(--space-sm) var(--space-md);
  border-top: 1px solid var(--color-border-light);
}

.asset-card__time {
  display: inline-flex;
  align-items: center;
  gap: var(--space-xs);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.empty-state--card {
  background-color: var(--color-surface);
  border: 1px dashed var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-3xl) var(--space-xl);
}

.pagination {
  justify-content: flex-end;
  padding-top: var(--space-xl);
}

@media (max-width: 768px) {
  .page-header {
    flex-direction: column;
    align-items: stretch;
  }

  .page-header__right {
    flex-wrap: wrap;
  }

  .toolbar {
    flex-direction: column;
    align-items: stretch;
  }

  .toolbar__filters {
    flex-direction: column;
    align-items: stretch;
  }

  .filter-select,
  .search-input {
    width: 100%;
  }

  .category-tabs {
    overflow-x: auto;
    flex-wrap: nowrap;
  }
}
</style>