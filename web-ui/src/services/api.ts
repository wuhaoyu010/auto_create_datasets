import axios from 'axios'
import type { AxiosInstance, AxiosRequestConfig } from 'axios'
import type {
  Template,
  Asset,
  AssetCategory,
  AssetSource,
  Task,
  ReviewTask,
  APIResponse,
  PaginatedResponse,
  BatchTaskCreateRequest,
  BatchTaskCreateResponse,
  BatchTaskStatusResponse
} from '@/types'

// 创建axios实例
const apiClient: AxiosInstance = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json'
  }
})

// ----------------------------------------------------------------------
// 图片预览 URL 辅助函数
// ----------------------------------------------------------------------
/**
 * 将后端返回的文件系统路径转换为可访问的预览 URL。
 * 后端通过 GET /api/v1/synthesis/preview?path=... 提供文件访问。
 */
export function filePathToUrl(filePath: string | undefined | null): string {
  if (!filePath) return ''
  const encoded = encodeURIComponent(filePath)
  return `/api/v1/synthesis/preview?path=${encoded}`
}

/**
 * 将文件路径转换为缩略图 URL（服务端生成，WebP 编码，带缓存）。
 */
export function thumbnailUrl(
  filePath: string | undefined | null,
  size: number = 240
): string {
  if (!filePath) return ''
  const encoded = encodeURIComponent(filePath)
  return `/api/v1/synthesis/preview/thumbnail?path=${encoded}&size=${size}`
}

// 请求拦截器
apiClient.interceptors.request.use(
  (config) => {
    // 可以在这里添加token等
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// 响应拦截器
apiClient.interceptors.response.use(
  (response) => {
    return response.data
  },
  (error) => {
    console.error('API Error:', error)
    return Promise.reject(error)
  }
)

// 模板API
export const templateAPI = {
  // 获取模板列表
  list: () =>
    apiClient.get<any, APIResponse<Template[]>>('/templates/'),

  // 获取单个模板
  get: (id: string) =>
    apiClient.get<any, APIResponse<Template>>(`/templates/${id}/`)
}

// 素材API
export const assetAPI = {
  // 获取素材列表
  list: (params?: {
    category?: AssetCategory
    source?: AssetSource
    page?: number
    page_size?: number
  }) =>
    apiClient.get<any, APIResponse<PaginatedResponse<Asset>>>('/assets/', { params }),

  // 上传素材
  upload: (formData: FormData, config?: AxiosRequestConfig) =>
    apiClient.post<any, APIResponse<Asset>>('/assets/upload/', formData, {
      ...config,
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    }),

  // 删除素材
  delete: (id: string) =>
    apiClient.delete<any, APIResponse<void>>(`/assets/${id}/`),

  // 批量提取CVAT素材
  extractFromCVAT: () =>
    apiClient.post<any, APIResponse<{ count: number }>>('/assets/extract-cvat/')
}

// 数据集API
export const datasetAPI = {
  // 导入CVAT数据集
  importDataset: async (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    const response = await fetch('/api/v1/datasets/import/', {
      method: 'POST',
      body: formData
    })
    return response.json()
  },

  // 查询导入进度
  getImportStatus: async (importId: string) => {
    const response = await fetch(`/api/v1/datasets/imports/${importId}`)
    return response.json()
  },

  // 列出所有数据集
  listDatasets: async () => {
    const response = await fetch('/api/v1/datasets/')
    return response.json()
  },

  // 获取数据集详情
  getDataset: async (datasetId: string) => {
    const response = await fetch(`/api/v1/datasets/${datasetId}/`)
    return response.json()
  }
}

// 任务API
export const taskAPI = {
  // 创建任务
  create: (data: {
    template_id: string
    background_asset_id: string
    object_asset_ids: string[]
    config: Record<string, any>
  }) =>
    apiClient.post<any, APIResponse<Task>>('/tasks/', data),

  // 获取任务详情
  get: (id: string) =>
    apiClient.get<any, APIResponse<Task>>(`/tasks/${id}/`),

  // 获取任务列表
  list: (params?: {
    status?: string
    page?: number
    page_size?: number
  }) =>
    apiClient.get<any, APIResponse<PaginatedResponse<Task>>>('/tasks/', { params }),

  // 取消任务
  cancel: (id: string) =>
    apiClient.post<any, APIResponse<void>>(`/tasks/${id}/cancel/`),

  // 删除任务
  delete: (id: string) =>
    apiClient.delete<any, APIResponse<void>>(`/tasks/${id}/`),

  // 下载结果
  downloadResult: (id: string, type: 'yolo' | 'coco' | 'synthetic') => {
    const url = `/api/v1/tasks/${id}/download/${type}/`
    window.open(url, '_blank')
  },

  // 批量任务创建（Task 17.1）
  createBatch: (data: BatchTaskCreateRequest) =>
    apiClient.post<any, BatchTaskCreateResponse>('/tasks/batch/', data),

  // 批量任务状态查询（Task 17.3）
  getBatchStatus: (batchId: string) =>
    apiClient.get<any, BatchTaskStatusResponse>(`/tasks/batch/${batchId}/`),

  // 从数据集创建批量任务
  createBatchFromDataset: (datasetId: string, data: { template_name?: string; config?: Record<string, any> }) =>
    apiClient.post<any, BatchTaskCreateResponse>(`/tasks/batch/from-dataset/${datasetId}/`, data)
}

// 审核API
export const reviewAPI = {
  // 获取待审核任务列表
  getPending: (params?: {
    page?: number
    page_size?: number
  }) =>
    apiClient.get<any, APIResponse<PaginatedResponse<ReviewTask>>>('/reviews/pending/', { params }),

  // 通过审核
  approve: (taskId: string) =>
    apiClient.post<any, APIResponse<void>>(`/reviews/${taskId}/approve/`),

  // 拒绝审核
  reject: (taskId: string, reason?: string) =>
    apiClient.post<any, APIResponse<void>>(`/reviews/${taskId}/reject/`, { reason }),

  // 获取审核历史
  getHistory: (params?: {
    page?: number
    page_size?: number
  }) =>
    apiClient.get<any, APIResponse<PaginatedResponse<ReviewTask>>>('/reviews/history/', { params })
}

// 合成数据集平台API
export const synthesisAPI = {
  // 项目管理
  projects: {
    create: (data: { name: string; class_schema: Array<{ class_name: string; annotation_type: string; color: string }> }) =>
      apiClient.post('/synthesis/projects/', data),
    list: (status?: string) =>
      apiClient.get('/synthesis/projects/', { params: { status } }),
    get: (projectId: string) =>
      apiClient.get(`/synthesis/projects/${projectId}`),
    updateStatus: (projectId: string, status: string) =>
      apiClient.patch(`/synthesis/projects/${projectId}/status`, { status }),
    delete: (projectId: string) =>
      apiClient.delete(`/synthesis/projects/${projectId}`),
  },

  // CVAT导入
  importCVAT: (projectId: string, file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return apiClient.post(`/synthesis/projects/${projectId}/import-cvat`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    })
  },

  // 本地目录导入（支持合并数据集场景）
  importLocalDataset: (projectId: string, datasetDir: string) =>
    apiClient.post(`/synthesis/projects/${projectId}/import-local-dataset`, { dataset_dir: datasetDir }),

  // 素材管理
  assets: {
    uploadBackground: (projectId: string, file: File) => {
      const formData = new FormData()
      formData.append('file', file)
      return apiClient.post(`/synthesis/projects/${projectId}/backgrounds/upload`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      })
    },
    listDefects: (projectId: string, className?: string) =>
      apiClient.get(`/synthesis/projects/${projectId}/defects`, { params: { class_name: className } }),
    listDefectsPaginated: (projectId: string, params: { page?: number; page_size?: number; class_name?: string }) =>
      apiClient.get(`/synthesis/projects/${projectId}/defects`, {
        params: { ...params, paginated: true }
      }),
    listBackgrounds: (projectId: string) =>
      apiClient.get(`/synthesis/projects/${projectId}/backgrounds`),
    listBackgroundsPaginated: (projectId: string, params: { page?: number; page_size?: number }) =>
      apiClient.get(`/synthesis/projects/${projectId}/backgrounds`, {
        params: { ...params, paginated: true }
      }),
    getStats: (projectId: string) =>
      apiClient.get(`/synthesis/projects/${projectId}/stats`),
  },

  // 批量作业
  jobs: {
    create: (data: { project_id: string; config: Record<string, any> }) =>
      apiClient.post('/synthesis/jobs/', data),
    list: (projectId?: string) =>
      apiClient.get('/synthesis/jobs/', { params: { project_id: projectId } }),
    get: (jobId: string) =>
      apiClient.get(`/synthesis/jobs/${jobId}`),
    getProgress: (jobId: string) =>
      apiClient.get(`/synthesis/jobs/${jobId}/progress`),
    listSubtasks: (jobId: string, status?: string) =>
      apiClient.get(`/synthesis/jobs/${jobId}/tasks`, { params: { status } }),
    listSubtasksPaginated: (jobId: string, params: { page?: number; page_size?: number; status?: string }) =>
      apiClient.get(`/synthesis/jobs/${jobId}/tasks`, {
        params: { ...params, paginated: true }
      }),
    pause: (jobId: string) =>
      apiClient.post(`/synthesis/jobs/${jobId}/pause`),
    resume: (jobId: string) =>
      apiClient.post(`/synthesis/jobs/${jobId}/resume`),
    run: (jobId: string) =>
      apiClient.post(`/synthesis/jobs/${jobId}/run`),
  },

  // 审核
  review: {
    listPending: (jobId: string) =>
      apiClient.get(`/synthesis/jobs/${jobId}/review/pending`),
    approve: (itemId: string, data?: { reviewer?: string; comment?: string }) =>
      apiClient.post(`/synthesis/review/${itemId}/approve`, data || {}),
    reject: (itemId: string, data?: { reviewer?: string; comment?: string }) =>
      apiClient.post(`/synthesis/review/${itemId}/reject`, data || {}),
  },

  // 导出
  export: {
    create: (data: { project_id: string; job_id: string; formats: string[]; split_config?: Record<string, number>; version_tag?: string }) =>
      apiClient.post('/synthesis/export/', data),
    listVersions: (projectId: string) =>
      apiClient.get(`/synthesis/projects/${projectId}/versions`),
  },
}

export default apiClient