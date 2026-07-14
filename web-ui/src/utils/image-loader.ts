/**
 * 图片加载器（专业软件级实现）
 *
 * 核心优化：
 * 1. 并发上限：限制同时加载的图片数量，避免网络拥塞
 * 2. LRU 缓存：限制缓存大小，避免内存爆炸（默认 200 张）
 * 3. 请求去重：相同 URL 的并发请求只发一次，复用结果
 * 4. 请求取消：组件卸载时取消排队中的请求，释放资源
 * 5. 异步解码：使用 img.decode() 避免大图解码阻塞主线程
 * 6. 优先级：数字越大优先级越高，可视区域可优先加载
 *
 * 参考实现：
 * - macOS NSImageCache：LRU + 内存上限
 * - Chrome 图片解码：decode() 异步
 * - React Native Image：请求去重
 */

/** LRU（最近最少使用）缓存，避免无限增长导致内存爆炸 */
class LRUCache<K, V> {
  private map = new Map<K, V>()

  constructor(private maxSize: number) {}

  get(key: K): V | undefined {
    const value = this.map.get(key)
    if (value !== undefined) {
      // 移到末尾（标记为最近使用）
      this.map.delete(key)
      this.map.set(key, value)
    }
    return value
  }

  set(key: K, value: V) {
    if (this.map.has(key)) {
      this.map.delete(key)
    } else if (this.map.size >= this.maxSize) {
      // 删除最久未使用的（Map 迭代按插入顺序）
      const firstKey = this.map.keys().next().value
      if (firstKey !== undefined) {
        this.map.delete(firstKey)
      }
    }
    this.map.set(key, value)
  }

  clear() {
    this.map.clear()
  }

  get size(): number {
    return this.map.size
  }
}

type LoadTask = {
  url: string
  priority: number
  resolve: (img: HTMLImageElement) => void
  reject: (err: Error) => void
  canceled: boolean
}

class ImageLoader {
  private queue: LoadTask[] = []
  private active = 0
  private maxConcurrent: number
  private cached: LRUCache<string, HTMLImageElement>
  /** 正在加载中的 URL → 等待任务列表（用于请求去重） */
  private loading = new Map<string, LoadTask[]>()

  constructor(maxConcurrent = 6, cacheSize = 200) {
    this.maxConcurrent = maxConcurrent
    this.cached = new LRUCache<string, HTMLImageElement>(cacheSize)
  }

  /**
   * 请求加载图片
   * @param url 图片 URL
   * @param priority 优先级（数字越大越优先），默认 0
   * @returns { promise, cancel }
   *          - promise: 加载完成时 resolve(HTMLImageElement)
   *          - cancel(): 取消排队中的请求（已开始加载的无法取消，但 promise 不会 resolve）
   */
  request(
    url: string,
    priority: number = 0
  ): { promise: Promise<HTMLImageElement>; cancel: () => void } {
    if (!url) {
      return {
        promise: Promise.reject(new Error('empty url')),
        cancel: () => {}
      }
    }

    // 命中缓存，立即返回
    const cached = this.cached.get(url)
    if (cached) {
      return { promise: Promise.resolve(cached), cancel: () => {} }
    }

    // 已有相同 URL 在加载，复用（请求去重）
    const existing = this.loading.get(url)
    if (existing) {
      const task: LoadTask = {
        url,
        priority,
        resolve: () => {},
        reject: () => {},
        canceled: false
      }
      const promise = new Promise<HTMLImageElement>((resolve, reject) => {
        task.resolve = resolve
        task.reject = reject
      })
      existing.push(task)
      return {
        promise,
        cancel: () => {
          task.canceled = true
        }
      }
    }

    // 新建任务
    const task: LoadTask = {
      url,
      priority,
      resolve: () => {},
      reject: () => {},
      canceled: false
    }
    const promise = new Promise<HTMLImageElement>((resolve, reject) => {
      task.resolve = resolve
      task.reject = reject
    })

    this.queue.push(task)
    this.loading.set(url, [task])
    // 按优先级排序（大的先执行）
    this.queue.sort((a, b) => b.priority - a.priority)
    this.flush()

    return {
      promise,
      cancel: () => {
        task.canceled = true
        // 从队列中移除（如果还在排队）
        const idx = this.queue.indexOf(task)
        if (idx >= 0) {
          this.queue.splice(idx, 1)
        }
      }
    }
  }

  /** 尝试从队列取出任务执行，直到达到并发上限或队列空 */
  private flush() {
    while (this.active < this.maxConcurrent && this.queue.length > 0) {
      const task = this.queue.shift()!
      if (task.canceled) continue
      this.active++
      this.loadOne(task)
    }
  }

  private loadOne(task: LoadTask, attempt: number = 1) {
    const img = new Image()
    img.onload = () => {
      this.active--
      // 使用 decode() 异步解码，避免大图解码阻塞主线程
      // 这是专业图片软件的关键优化点
      const decodePromise =
        typeof img.decode === 'function'
          ? img.decode()
          : Promise.resolve()

      decodePromise
        .then(() => {
          this.cached.set(task.url, img)
          // 通知所有等待此 URL 的任务（请求去重的复用方）
          const waiters = this.loading.get(task.url) || []
          this.loading.delete(task.url)
          waiters.forEach((t) => {
            if (!t.canceled) t.resolve(img)
          })
        })
        .catch(() => {
          // decode 失败也算加载失败
          const waiters = this.loading.get(task.url) || []
          this.loading.delete(task.url)
          waiters.forEach((t) => {
            if (!t.canceled) t.reject(new Error(`decode failed: ${task.url}`))
          })
        })
        .finally(() => {
          this.flush()
        })
    }
    img.onerror = () => {
      if (attempt < 2) {
        // 首次失败时短暂延迟后重试一次，缓解瞬时网络/服务端压力
        setTimeout(() => {
          this.loadOne(task, attempt + 1)
        }, 500)
        return
      }
      this.active--
      const waiters = this.loading.get(task.url) || []
      this.loading.delete(task.url)
      waiters.forEach((t) => {
        if (!t.canceled) t.reject(new Error(`Failed to load: ${task.url}`))
      })
      this.flush()
    }
    img.src = task.url
  }

  /** 清除缓存（切换页面时调用，释放内存） */
  clearCache() {
    this.cached.clear()
  }

  /** 当前缓存大小 */
  get cacheSize(): number {
    return this.cached.size
  }
}

/** 全局单例：并发上限 6，缓存上限 200 张 */
export const imageLoader = new ImageLoader(6, 200)
export default imageLoader
