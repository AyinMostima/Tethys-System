/**
 * Tethys WebSocket Client
 * Real-time communication with the FastAPI backend
 */

import { useSystemStore } from '@/stores/system'
import { useJobsStore } from '@/stores/jobs'
import { WS_BASE_URL } from './connection'

const WS_URL = WS_BASE_URL

type MessageHandler = (data: any) => void

interface WebSocketMessage {
  channel: string
  timestamp: string
  data: any
}

class TethysWebSocket {
  private ws: WebSocket | null = null
  private reconnectAttempts = 0
  private maxReconnectAttempts = 5
  private reconnectDelay = 2000
  private handlers: Map<string, MessageHandler[]> = new Map()
  private isConnecting = false

  connect(): void {
    if (this.ws?.readyState === WebSocket.OPEN || this.isConnecting) {
      return
    }

    this.isConnecting = true

    try {
      this.ws = new WebSocket(WS_URL)

      this.ws.onopen = () => {
        console.log('[WebSocket] Connected')
        this.isConnecting = false
        this.reconnectAttempts = 0

        // Subscribe to all channels
        this.send({
          type: 'subscribe',
          channels: ['progress', 'gpu', 'logs', 'status']
        })
      }

      this.ws.onmessage = (event) => {
        try {
          const message: WebSocketMessage = JSON.parse(event.data)
          this.handleMessage(message)
        } catch (error) {
          console.error('[WebSocket] Parse error:', error)
        }
      }

      this.ws.onclose = (event) => {
        console.log('[WebSocket] Disconnected:', event.code, event.reason)
        this.isConnecting = false
        this.ws = null
        this.attemptReconnect()
      }

      this.ws.onerror = (error) => {
        console.error('[WebSocket] Error:', error)
        this.isConnecting = false
      }
    } catch (error) {
      console.error('[WebSocket] Connection failed:', error)
      this.isConnecting = false
      this.attemptReconnect()
    }
  }

  private attemptReconnect(): void {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.log('[WebSocket] Max reconnect attempts reached')
      return
    }

    this.reconnectAttempts++
    const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1)
    
    console.log(`[WebSocket] Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts})`)
    
    setTimeout(() => {
      this.connect()
    }, delay)
  }

  private handleMessage(message: WebSocketMessage): void {
    const { channel, data } = message

    // Handle built-in channels
    switch (channel) {
      case 'gpu':
        this.handleGpuStats(data)
        break
      case 'status':
        this.handleStatus(data)
        break
      case 'progress':
        this.handleProgress(data)
        break
      case 'logs':
        this.handleLog(data)
        break
    }

    // Call custom handlers
    const handlers = this.handlers.get(channel)
    if (handlers) {
      handlers.forEach(handler => handler(data))
    }
  }

  private handleGpuStats(data: any): void {
    const systemStore = useSystemStore()
    systemStore.updateGpuStats({
      utilization: data.utilization || 0,
      memory_used_gb: data.memory_used_gb || 0,
      memory_total_gb: data.memory_total_gb || 0
    })
  }

  private handleStatus(data: any): void {
    const systemStore = useSystemStore()
    if (data.cpu_percent !== undefined) {
      systemStore.updateCpuStats({
        cpu_percent: data.cpu_percent,
        memory_percent: data.memory_percent || 0
      })
    }
  }

  private handleProgress(data: any): void {
    const jobsStore = useJobsStore()
    if (data.job_id) {
      jobsStore.updateProgress(data.job_id, {
        currentFile: data.current_file,
        currentBatch: data.current_batch,
        currentFilename: data.current_filename,
        status: data.status
      })
    }
  }

  private handleLog(data: any): void {
    // Could be connected to a log store
    console.log(`[${data.level}] ${data.source}: ${data.message}`)
  }

  send(data: any): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data))
    }
  }

  on(channel: string, handler: MessageHandler): void {
    if (!this.handlers.has(channel)) {
      this.handlers.set(channel, [])
    }
    this.handlers.get(channel)!.push(handler)
  }

  off(channel: string, handler: MessageHandler): void {
    const handlers = this.handlers.get(channel)
    if (handlers) {
      const index = handlers.indexOf(handler)
      if (index !== -1) {
        handlers.splice(index, 1)
      }
    }
  }

  disconnect(): void {
    if (this.ws) {
      this.ws.close()
      this.ws = null
    }
  }

  get isConnected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN
  }
}

// Export singleton instance
export const websocket = new TethysWebSocket()
export default websocket
