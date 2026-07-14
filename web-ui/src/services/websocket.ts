import type { WSMessage, TaskProgress, ReviewTask } from '@/types'

type MessageHandler = (message: WSMessage) => void
type TaskProgressHandler = (progress: TaskProgress) => void
type ReviewNotificationHandler = (review: ReviewTask) => void

class WebSocketClient {
  private ws: WebSocket | null = null
  private url: string
  private reconnectAttempts = 0
  private maxReconnectAttempts = 5
  private reconnectDelay = 1000
  private messageHandlers: MessageHandler[] = []
  private taskProgressHandlers: Map<string, TaskProgressHandler[]> = new Map()
  private reviewHandlers: ReviewNotificationHandler[] = []
  private isConnected = false

  constructor(url?: string) {
    // 根据当前协议自动选择ws或wss
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const host = window.location.host
    this.url = url || `${protocol}//${host}/api/v1/ws`
  }

  connect(): Promise<void> {
    return new Promise((resolve, reject) => {
      try {
        this.ws = new WebSocket(this.url)

        this.ws.onopen = () => {
          console.log('WebSocket connected')
          this.isConnected = true
          this.reconnectAttempts = 0
          resolve()
        }

        this.ws.onmessage = (event) => {
          try {
            const message: WSMessage = JSON.parse(event.data)
            this.handleMessage(message)
          } catch (error) {
            console.error('Failed to parse WebSocket message:', error)
          }
        }

        this.ws.onerror = (error) => {
          console.error('WebSocket error:', error)
          reject(error)
        }

        this.ws.onclose = () => {
          console.log('WebSocket disconnected')
          this.isConnected = false
          this.handleReconnect()
        }
      } catch (error) {
        reject(error)
      }
    })
  }

  private handleMessage(message: WSMessage) {
    // 通知所有通用消息处理器
    this.messageHandlers.forEach(handler => handler(message))

    // 处理任务进度更新
    if (message.event === 'task_progress' && message.progress && message.task_id) {
      const handlers = this.taskProgressHandlers.get(message.task_id)
      if (handlers) {
        handlers.forEach(handler => handler(message.progress!))
      }
      // 也通知订阅了所有任务的处理器
      const allTaskHandlers = this.taskProgressHandlers.get('*')
      if (allTaskHandlers) {
        allTaskHandlers.forEach(handler => handler(message.progress!))
      }
    }

    // 处理复核通知
    if (message.event === 'review_notification' && message.review) {
      this.reviewHandlers.forEach(handler => handler(message.review!))
    }
  }

  private handleReconnect() {
    if (this.reconnectAttempts < this.maxReconnectAttempts) {
      this.reconnectAttempts++
      console.log(`Attempting to reconnect (${this.reconnectAttempts}/${this.maxReconnectAttempts})...`)
      setTimeout(() => {
        this.connect().catch(error => {
          console.error('Reconnect failed:', error)
        })
      }, this.reconnectDelay * this.reconnectAttempts)
    }
  }

  disconnect() {
    if (this.ws) {
      this.ws.close()
      this.ws = null
      this.isConnected = false
    }
  }

  send(data: any) {
    if (this.ws && this.isConnected) {
      this.ws.send(JSON.stringify(data))
    } else {
      console.warn('WebSocket is not connected')
    }
  }

  // 订阅任务进度
  subscribeTaskProgress(taskId: string, handler: TaskProgressHandler) {
    if (!this.taskProgressHandlers.has(taskId)) {
      this.taskProgressHandlers.set(taskId, [])
    }
    this.taskProgressHandlers.get(taskId)!.push(handler)

    // 如果已连接，发送订阅消息
    if (this.isConnected && taskId !== '*') {
      this.send({ action: 'subscribe', task_id: taskId })
    }

    // 返回取消订阅函数
    return () => {
      const handlers = this.taskProgressHandlers.get(taskId)
      if (handlers) {
        const index = handlers.indexOf(handler)
        if (index > -1) {
          handlers.splice(index, 1)
        }
        if (handlers.length === 0) {
          this.taskProgressHandlers.delete(taskId)
          // 发送取消订阅消息
          if (this.isConnected && taskId !== '*') {
            this.send({ action: 'unsubscribe', task_id: taskId })
          }
        }
      }
    }
  }

  // 订阅复核通知
  subscribeReviewNotifications(handler: ReviewNotificationHandler) {
    this.reviewHandlers.push(handler)

    return () => {
      const index = this.reviewHandlers.indexOf(handler)
      if (index > -1) {
        this.reviewHandlers.splice(index, 1)
      }
    }
  }

  // 添加通用消息处理器
  onMessage(handler: MessageHandler) {
    this.messageHandlers.push(handler)
    return () => {
      const index = this.messageHandlers.indexOf(handler)
      if (index > -1) {
        this.messageHandlers.splice(index, 1)
      }
    }
  }

  getConnectionStatus() {
    return this.isConnected
  }
}

// 导出单例实例
export const wsClient = new WebSocketClient()

export default WebSocketClient