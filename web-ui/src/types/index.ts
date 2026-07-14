// API类型定义

// 模板相关
export interface Template {
  id: string
  name: string
  description: string
  config_schema: Record<string, any>
  created_at: string
  updated_at: string
}

// 素材相关
export type AssetCategory = 'smoking' | 'smoke' | 'phone' | 'fire' | 'other'
export type AssetSource = 'cvat_import' | 'manual_upload'

export interface Asset {
  id: string
  filename: string
  category: AssetCategory
  source: AssetSource
  file_url: string
  thumbnail_url?: string
  width: number
  height: number
  created_at: string
}

// 任务相关
export type TaskStatus = 'pending' | 'running' | 'completed' | 'failed' | 'reviewing'
export type NodeStatus = 'pending' | 'running' | 'completed' | 'failed'

export interface TaskNode {
  id: string
  name: string
  status: NodeStatus
  started_at?: string
  completed_at?: string
  duration?: number
  error?: string
  output?: Record<string, any>
}

export interface TaskProgress {
  task_id: string
  status: TaskStatus
  current_node?: string
  progress_percentage: number
  nodes: TaskNode[]
  started_at?: string
  completed_at?: string
  created_at: string
}

export interface Task {
  id: string
  template_id: string
  template_name: string
  status: TaskStatus
  config: Record<string, any>
  background_asset_id: string
  background_url: string
  object_asset_ids: string[]
  object_urls: string[]
  result_url?: string
  yolo_url?: string
  coco_url?: string
  synthetic_image_urls?: string[]
  progress: TaskProgress
  created_at: string
  updated_at: string
}

// 审核相关
export interface ReviewResult {
  task_id: string
  score: number
  issues: string[]
  decision: 'approved' | 'rejected' | 'pending'
  reviewed_at?: string
  reviewer?: string
}

export interface ReviewTask {
  task_id: string
  task: Task
  review_result: ReviewResult
  created_at: string
}

// WebSocket消息
export interface WSMessage {
  event: string
  task_id?: string
  progress?: TaskProgress
  review?: ReviewTask
  timestamp: string
}

// API响应
export interface APIResponse<T> {
  success: boolean
  data?: T
  error?: string
  message?: string
}

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

// 批量任务相关（Task 17）
export interface AssetSelectionConfig {
  category: string
  count: number
  allow_duplicates: boolean
}

export interface BatchTaskCreateRequest {
  template_name: string
  batch_size: number
  background_category: string
  object_selections: AssetSelectionConfig[]
  config?: Record<string, any>
  allow_duplicate_backgrounds: boolean
}

export interface BatchTaskCreateResponse {
  batch_id: string
  task_ids: string[]
  total_tasks: number
  status: string
}

export interface BatchProgress {
  total_tasks: number
  completed: number
  failed: number
  running: number
  pending: number
  success_rate?: number
  avg_duration_seconds?: number
}

export interface BatchTaskStatusResponse {
  batch_id: string
  template_name: string
  progress: BatchProgress
  task_ids: string[]
  created_at: string
  estimated_completion?: string
}

// 灰度发布相关（Task 19）
export interface GrayscaleConfig {
  template_name: string
  stable_version: string
  grayscale_version: string
  percentage: number
  enabled: boolean
}

export interface GrayscaleVersionStats {
  total_tasks: number
  success_count: number
  failure_count: number
  success_rate: number
  avg_duration: number
  error_count: number
  last_updated: string
}

export interface GrayscaleDifferences {
  success_rate_diff: number
  avg_duration_diff: number
  failure_rate_diff: number
}

export interface GrayscaleStats {
  template_name: string
  v1_stats: GrayscaleVersionStats
  v2_stats: GrayscaleVersionStats
  differences: GrayscaleDifferences
  recommendation: string
}

export interface GrayscaleUpdateRequest {
  template_name: string
  percentage: number
}