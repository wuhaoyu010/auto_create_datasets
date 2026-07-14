import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type {
  Template,
  Asset,
  AssetCategory,
  AssetSource,
  Task,
  ReviewTask,
  TaskProgress
} from '@/types'
import {
  mockTemplates,
  mockAssets,
  mockTasks,
  mockReviewTasks,
  mockDelay,
  mockAPIResponse,
  mockPaginatedResponse
} from '@/services/mock'

// 模板Store
export const useTemplateStore = defineStore('template', () => {
  const templates = ref<Template[]>([])
  const currentTemplate = ref<Template | null>(null)
  const loading = ref(false)

  const fetchTemplates = async () => {
    loading.value = true
    await mockDelay(300)
    templates.value = mockTemplates
    loading.value = false
    return mockAPIResponse(mockTemplates)
  }

  const fetchTemplate = async (id: string) => {
    loading.value = true
    await mockDelay(200)
    const template = mockTemplates.find(t => t.id === id)
    currentTemplate.value = template || null
    loading.value = false
    return mockAPIResponse(template)
  }

  return {
    templates,
    currentTemplate,
    loading,
    fetchTemplates,
    fetchTemplate
  }
})

// 素材Store
export const useAssetStore = defineStore('asset', () => {
  const assets = ref<Asset[]>([])
  const loading = ref(false)
  const filters = ref<{
    category?: AssetCategory
    source?: AssetSource
    page: number
    pageSize: number
  }>({
    page: 1,
    pageSize: 20
  })

  const filteredAssets = computed(() => {
    let result = mockAssets
    if (filters.value.category) {
      result = result.filter(a => a.category === filters.value.category)
    }
    if (filters.value.source) {
      result = result.filter(a => a.source === filters.value.source)
    }
    return result
  })

  const backgrounds = computed(() => filteredAssets.value.filter(a => a.category === 'other'))
  const objects = computed(() => filteredAssets.value.filter(a => a.category !== 'other'))

  const fetchAssets = async (params?: {
    category?: AssetCategory
    source?: AssetSource
    page?: number
    pageSize?: number
  }) => {
    loading.value = true
    await mockDelay(300)

    if (params) {
      filters.value = {
        ...filters.value,
        ...params,
        page: params.page || 1,
        pageSize: params.pageSize || 20
      }
    }

    assets.value = filteredAssets.value
    loading.value = false
    return mockAPIResponse(mockPaginatedResponse(filteredAssets.value, filters.value.page, filters.value.pageSize))
  }

  const uploadAsset = async (formData: FormData) => {
    loading.value = true
    await mockDelay(1000)
    const newAsset: Asset = {
      id: `asset-new-${Date.now()}`,
      filename: formData.get('file') as string || 'new_asset.png',
      category: formData.get('category') as AssetCategory || 'other',
      source: 'manual_upload',
      file_url: '/assets/new_asset.png',
      width: 512,
      height: 512,
      created_at: new Date().toISOString()
    }
    mockAssets.push(newAsset)
    assets.value = mockAssets
    loading.value = false
    return mockAPIResponse(newAsset)
  }

  const deleteAsset = async (id: string) => {
    loading.value = true
    await mockDelay(200)
    const index = mockAssets.findIndex(a => a.id === id)
    if (index > -1) {
      mockAssets.splice(index, 1)
      assets.value = mockAssets
    }
    loading.value = false
    return mockAPIResponse(undefined, true, '删除成功')
  }

  const extractFromCVAT = async () => {
    loading.value = true
    await mockDelay(2000)
    loading.value = false
    return mockAPIResponse({ count: 5 }, true, '成功提取5个素材')
  }

  return {
    assets,
    backgrounds,
    objects,
    loading,
    filters,
    fetchAssets,
    uploadAsset,
    deleteAsset,
    extractFromCVAT
  }
})

// 任务Store
export const useTaskStore = defineStore('task', () => {
  const tasks = ref<Task[]>([])
  const currentTask = ref<Task | null>(null)
  const loading = ref(false)
  const taskProgress = ref<TaskProgress | null>(null)

  const fetchTasks = async (params?: { status?: string; page?: number; pageSize?: number }) => {
    loading.value = true
    await mockDelay(300)
    let filteredTasks = mockTasks
    if (params?.status) {
      filteredTasks = filteredTasks.filter(t => t.status === params.status)
    }
    tasks.value = filteredTasks
    loading.value = false
    return mockAPIResponse(mockPaginatedResponse(filteredTasks, params?.page || 1, params?.pageSize || 20))
  }

  const fetchTask = async (id: string) => {
    loading.value = true
    await mockDelay(200)
    const task = mockTasks.find(t => t.id === id)
    currentTask.value = task || null
    taskProgress.value = task?.progress || null
    loading.value = false
    return mockAPIResponse(task)
  }

  const createTask = async (data: {
    template_id: string
    background_asset_id: string
    object_asset_ids: string[]
    config: Record<string, any>
  }) => {
    loading.value = true
    await mockDelay(500)

    const template = mockTemplates.find(t => t.id === data.template_id)
    const background = mockAssets.find(a => a.id === data.background_asset_id)
    const objects = mockAssets.filter(a => data.object_asset_ids.includes(a.id))

    const newTask: Task = {
      id: `task-new-${Date.now()}`,
      template_id: data.template_id,
      template_name: template?.name || '未知模板',
      status: 'pending',
      config: data.config,
      background_asset_id: data.background_asset_id,
      background_url: background?.file_url || '',
      object_asset_ids: data.object_asset_ids,
      object_urls: objects.map(o => o.file_url),
      progress: {
        task_id: `task-new-${Date.now()}`,
        status: 'pending',
        progress_percentage: 0,
        nodes: [],
        created_at: new Date().toISOString()
      },
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString()
    }

    mockTasks.push(newTask)
    tasks.value = mockTasks
    currentTask.value = newTask
    loading.value = false
    return mockAPIResponse(newTask)
  }

  const updateTaskProgress = (progress: TaskProgress) => {
    taskProgress.value = progress
    if (currentTask.value && currentTask.value.id === progress.task_id) {
      currentTask.value.progress = progress
      currentTask.value.status = progress.status
    }
  }

  const cancelTask = async (id: string) => {
    loading.value = true
    await mockDelay(200)
    const task = mockTasks.find(t => t.id === id)
    if (task) {
      task.status = 'failed'
      task.progress.status = 'failed'
    }
    loading.value = false
    return mockAPIResponse(undefined, true, '任务已取消')
  }

  const deleteTask = async (id: string) => {
    loading.value = true
    await mockDelay(200)
    const index = mockTasks.findIndex(t => t.id === id)
    if (index > -1) {
      mockTasks.splice(index, 1)
      tasks.value = mockTasks
    }
    loading.value = false
    return mockAPIResponse(undefined, true, '任务已删除')
  }

  return {
    tasks,
    currentTask,
    taskProgress,
    loading,
    fetchTasks,
    fetchTask,
    createTask,
    updateTaskProgress,
    cancelTask,
    deleteTask
  }
})

// 审核Store
export const useReviewStore = defineStore('review', () => {
  const reviewTasks = ref<ReviewTask[]>([])
  const loading = ref(false)

  const fetchPendingReviews = async (params?: { page?: number; pageSize?: number }) => {
    loading.value = true
    await mockDelay(300)
    reviewTasks.value = mockReviewTasks
    loading.value = false
    return mockAPIResponse(mockPaginatedResponse(mockReviewTasks, params?.page || 1, params?.pageSize || 20))
  }

  const approveReview = async (taskId: string) => {
    loading.value = true
    await mockDelay(200)
    const review = mockReviewTasks.find(r => r.task_id === taskId)
    if (review) {
      review.review_result.decision = 'approved'
      review.review_result.reviewed_at = new Date().toISOString()
      review.review_result.reviewer = 'current_user'
      const index = mockReviewTasks.indexOf(review)
      if (index > -1) {
        mockReviewTasks.splice(index, 1)
        reviewTasks.value = mockReviewTasks
      }
    }
    loading.value = false
    return mockAPIResponse(undefined, true, '审核通过')
  }

  const rejectReview = async (taskId: string, reason?: string) => {
    loading.value = true
    await mockDelay(200)
    const review = mockReviewTasks.find(r => r.task_id === taskId)
    if (review) {
      review.review_result.decision = 'rejected'
      review.review_result.reviewed_at = new Date().toISOString()
      review.review_result.reviewer = 'current_user'
      if (reason) {
        review.review_result.issues.push(reason)
      }
      const index = mockReviewTasks.indexOf(review)
      if (index > -1) {
        mockReviewTasks.splice(index, 1)
        reviewTasks.value = mockReviewTasks
      }
    }
    loading.value = false
    return mockAPIResponse(undefined, true, '审核拒绝')
  }

  const addReviewTask = (review: ReviewTask) => {
    reviewTasks.value.unshift(review)
  }

  return {
    reviewTasks,
    loading,
    fetchPendingReviews,
    approveReview,
    rejectReview,
    addReviewTask
  }
})