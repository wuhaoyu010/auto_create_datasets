import { ElMessage, ElMessageBox } from 'element-plus'
import { ref } from 'vue'

export function useApi() {
  const loading = ref(false)

  async function call<T>(
    fn: () => Promise<any>,
    options: {
      successMsg?: string
      errorMsg?: string
      showSuccess?: boolean
      showError?: boolean
    } = {}
  ): Promise<T | null> {
    loading.value = true
    try {
      const res = await fn()
      const data = res?.data ?? res
      if (options.showSuccess !== false && options.successMsg) {
        ElMessage.success(options.successMsg)
      }
      return data as T
    } catch (e: any) {
      const msg = options.errorMsg || e?.response?.data?.detail || e?.message || '操作失败'
      if (options.showError !== false) {
        ElMessage.error(msg)
      }
      return null
    } finally {
      loading.value = false
    }
  }

  async function confirm(
    message: string,
    title: string = '确认操作',
    type: 'warning' | 'error' | 'info' | 'success' = 'warning'
  ): Promise<boolean> {
    try {
      await ElMessageBox.confirm(message, title, {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type,
      })
      return true
    } catch {
      return false
    }
  }

  return { loading, call, confirm }
}
