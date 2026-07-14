/**
 * 滚动状态管理器
 *
 * 专业软件如 Lightroom / Eagle / macOS Finder 在快速滚动时不会立即触发图片加载，
 * 而是等滚动停止后再加载可视区域。这避免了大量无效请求和渲染抖动。
 *
 * 原理：
 * - 监听全局 scroll/wheel 事件（capture 模式以捕获所有滚动容器）
 * - 滚动开始时 isScrolling=true
 * - 滚动停止 150ms 后 isScrolling=false，并通知所有订阅者
 *
 * LazyImage 在滚动期间暂存加载请求，滚动停止后批量执行，
 * 显著降低 CPU 和网络压力，提升滚动流畅度。
 */

type ScrollListener = (isScrolling: boolean) => void

class ScrollManager {
  private scrolling = false
  private timer: number | null = null
  private listeners = new Set<ScrollListener>()
  private attached = false
  /** 滚动停止后的延迟（ms） */
  private readonly settleDelay = 150

  /** 当前是否正在滚动 */
  get isScrolling(): boolean {
    return this.scrolling
  }

  private onScroll = () => {
    if (!this.scrolling) {
      this.scrolling = true
      this.notify(true)
    }
    if (this.timer !== null) {
      clearTimeout(this.timer)
    }
    this.timer = window.setTimeout(() => {
      this.scrolling = false
      this.notify(false)
    }, this.settleDelay)
  }

  private notify(scrolling: boolean) {
    this.listeners.forEach((fn) => fn(scrolling))
  }

  /**
   * 注册滚动状态监听器
   * @returns 取消订阅函数
   */
  subscribe(listener: ScrollListener): () => void {
    this.listeners.add(listener)
    this.ensureAttached()
    return () => {
      this.listeners.delete(listener)
      if (this.listeners.size === 0) {
        this.detach()
      }
    }
  }

  private ensureAttached() {
    if (this.attached) return
    // capture: true 以捕获所有嵌套滚动容器的事件
    // passive: true 避免阻塞滚动
    window.addEventListener('scroll', this.onScroll, { passive: true, capture: true })
    window.addEventListener('wheel', this.onScroll, { passive: true })
    this.attached = true
  }

  private detach() {
    if (!this.attached) return
    window.removeEventListener('scroll', this.onScroll, { capture: true } as EventListenerOptions)
    window.removeEventListener('wheel', this.onScroll)
    this.attached = false
    if (this.timer !== null) {
      clearTimeout(this.timer)
      this.timer = null
    }
    this.scrolling = false
  }
}

/** 全局单例 */
export const scrollManager = new ScrollManager()
export default scrollManager
