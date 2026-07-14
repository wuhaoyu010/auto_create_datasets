export interface ClassSchema {
  class_name: string
  annotation_type: 'box' | 'polygon' | 'obb' | 'keypoints'
  color: string
}

export interface Project {
  project_id: string
  name: string
  class_schema: ClassSchema[]
  status: 'active' | 'archived'
  created_at: string
}

export interface DefectSample {
  defect_id: string
  project_id: string
  class_name: string
  annotation_type: string
  source_image_path: string | null
  source_annotation: Record<string, any> | null
  extracted_png_path: string | null
  angle: number
  width: number | null
  height: number | null
  metadata: Record<string, any> | null
  created_at: string | null
}

export interface BackgroundImage {
  bg_id: string
  project_id: string
  image_path: string
  width: number | null
  height: number | null
  source: string | null
  metadata: Record<string, any> | null
  created_at: string | null
}

export interface SynthesisConfig {
  target_count: number
  multi_defect: boolean
  max_defects_per_image: number
  aug_preset: string
  enable_review: boolean
  enable_auto_filter: boolean
  export_formats: string[]
}

export interface BatchJob {
  job_id: string
  project_id: string
  total_tasks: number
  completed: number
  failed: number
  running: number
  pending: number
  status: 'pending' | 'running' | 'paused' | 'completed' | 'failed'
  config: SynthesisConfig | null
  created_at: string
}

export interface SubTask {
  task_id: string
  job_id: string
  background_id: string
  defect_ids: string[]
  status: 'pending' | 'running' | 'completed' | 'failed'
  result_path: string | null
  error: string | null
  annotations: Annotation[] | null
  started_at: string | null
  completed_at: string | null
}

export interface Annotation {
  class_name: string
  bbox: [number, number, number, number]
  defect_id?: string
}

export interface ReviewItem {
  item_id: string
  job_id: string
  task_id: string
  image_path: string
  annotations: Annotation[]
  auto_score: number | null
  auto_issues: string[] | null
  status: 'pending' | 'approved' | 'rejected'
  manual_reviewer: string | null
  manual_comment: string | null
  created_at: string
}

export interface JobProgress {
  total: number
  completed: number
  failed: number
  running: number
  pending: number
  status: string
}

export interface DatasetVersion {
  version_id: string
  project_id: string
  job_id: string | null
  version_tag: string
  total_images: number
  split_config: Record<string, number>
  export_formats: string[]
  file_path: string | null
  created_at: string
}

export interface ExportResult {
  version_tag: string
  formats: string[]
  total_images: number
  split: { train: number; val: number; test: number }
  output_dir: string
}

export interface ProjectStats {
  defect_count: number
  background_count: number
  job_count: number
  version_count: number
}
