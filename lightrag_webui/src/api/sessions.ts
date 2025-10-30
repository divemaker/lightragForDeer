import axios, { AxiosError } from 'axios'
import { backendBaseUrl } from '@/lib/constants'
import { errorMessage } from '@/lib/utils'
import { useSettingsStore } from '@/stores/settings'

// Types for session management
export interface SessionMessage {
  role: 'user' | 'assistant'
  content: string
  timestamp: string
  metadata?: Record<string, any>
}

export interface ConversationSession {
  session_id: string
  title: string
  messages: SessionMessage[]
  created_at: string
  updated_at: string
  metadata?: Record<string, any>
  is_active: boolean
}

export interface CreateSessionRequest {
  title: string
  metadata?: Record<string, any>
}

export interface UpdateSessionRequest {
  title?: string
  is_active?: boolean
  metadata?: Record<string, any>
}

export interface AddMessageRequest {
  role: 'user' | 'assistant'
  content: string
  metadata?: Record<string, any>
}

export interface SessionResponse {
  session_id: string
  title: string
  message_count: number
  created_at: string
  updated_at: string
  is_active: boolean
  metadata?: Record<string, any>
}

export interface SessionListResponse {
  sessions: SessionResponse[]
  total_count: number
  active_count: number
}

export interface SessionDetailResponse {
  session: ConversationSession
  message_count: number
  context_summary?: string
}

export interface SessionContextResponse {
  session_id: string
  conversation_history: Array<{ role: string; content: string }>
  message_count: number
  last_updated: string
  session_title: string
}

// Axios instance for session API
const sessionAxiosInstance = axios.create({
  baseURL: backendBaseUrl,
  headers: {
    'Content-Type': 'application/json'
  }
})

// Add authentication interceptors
sessionAxiosInstance.interceptors.request.use((config) => {
  const apiKey = useSettingsStore.getState().apiKey
  const token = localStorage.getItem('LIGHTRAG-API-TOKEN');

  if (token) {
    config.headers['Authorization'] = `Bearer ${token}`
  }
  if (apiKey) {
    config.headers['X-API-Key'] = apiKey
  }
  return config
})

sessionAxiosInstance.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    if (error.response?.status === 401) {
      window.location.href = '/login'
    }
    throw new Error(
      `${error.response?.status} ${error.response?.statusText}\n${JSON.stringify(
        error.response?.data
      )}`
    )
  }
)

// Session API functions
export const createSession = async (request: CreateSessionRequest): Promise<SessionResponse> => {
  const response = await sessionAxiosInstance.post('/sessions', request)
  return response.data
}

export const listSessions = async (
  activeOnly: boolean = false,
  limit: number = 50,
  offset: number = 0
): Promise<SessionListResponse> => {
  const params = new URLSearchParams({
    active_only: activeOnly.toString(),
    limit: limit.toString(),
    offset: offset.toString()
  })

  const response = await sessionAxiosInstance.get(`/sessions?${params}`)
  return response.data
}

export const getSession = async (sessionId: string): Promise<SessionDetailResponse> => {
  const response = await sessionAxiosInstance.get(`/sessions/${sessionId}`)
  return response.data
}

export const updateSession = async (
  sessionId: string,
  request: UpdateSessionRequest
): Promise<SessionResponse> => {
  const response = await sessionAxiosInstance.put(`/sessions/${sessionId}`, request)
  return response.data
}

export const deleteSession = async (sessionId: string): Promise<{ message: string }> => {
  const response = await sessionAxiosInstance.delete(`/sessions/${sessionId}`)
  return response.data
}

export const addMessage = async (
  sessionId: string,
  request: AddMessageRequest
): Promise<SessionMessage> => {
  const response = await sessionAxiosInstance.post(`/sessions/${sessionId}/messages`, request)
  return response.data
}

export const getSessionContext = async (
  sessionId: string,
  maxMessages: number = 20
): Promise<SessionContextResponse> => {
  const params = new URLSearchParams({
    max_messages: maxMessages.toString()
  })

  const response = await sessionAxiosInstance.get(`/sessions/${sessionId}/context?${params}`)
  return response.data
}

export const clearSessionMessages = async (sessionId: string): Promise<{
  message: string
  session_id: string
  messages_cleared: number
}> => {
  const response = await sessionAxiosInstance.delete(`/sessions/${sessionId}/messages`)
  return response.data
}

// Helper functions for session management
export const generateSessionTitle = (firstMessage: string): string => {
  // Generate a concise title from the first user message
  const words = firstMessage.trim().split(/\s+/).slice(0, 6)
  return words.join(' ') + (words.length === 6 ? '...' : '')
}

export const formatSessionTime = (timestamp: string): string => {
  const date = new Date(timestamp)
  const now = new Date()
  const diffMs = now.getTime() - date.getTime()
  const diffMins = Math.floor(diffMs / 60000)
  const diffHours = Math.floor(diffMs / 3600000)
  const diffDays = Math.floor(diffMs / 86400000)

  if (diffMins < 1) return '刚刚'
  if (diffMins < 60) return `${diffMins}分钟前`
  if (diffHours < 24) return `${diffHours}小时前`
  if (diffDays < 7) return `${diffDays}天前`

  return date.toLocaleDateString('zh-CN', {
    month: 'short',
    day: 'numeric'
  })
}

export const truncateMessage = (message: string, maxLength: number = 50): string => {
  if (message.length <= maxLength) return message
  return message.substring(0, maxLength) + '...'
}