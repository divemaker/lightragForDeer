import { create } from 'zustand'
import { persist, createJSONStorage } from 'zustand/middleware'
import { createSelectors } from '@/lib/utils'
import {
  ConversationSession,
  SessionResponse,
  SessionListResponse,
  CreateSessionRequest,
  UpdateSessionRequest,
  createSession,
  listSessions,
  getSession,
  updateSession,
  deleteSession,
  getSessionContext,
  generateSessionTitle
} from '@/api/sessions'

interface SessionsState {
  // Current active session
  currentSessionId: string | null
  currentSession: ConversationSession | null

  // Session list
  sessions: SessionResponse[]
  sessionsLoading: boolean
  sessionsError: string | null

  // Pagination
  totalCount: number
  activeCount: number
  currentPage: number
  pageSize: number

  // Actions
  setCurrentSession: (sessionId: string | null) => void
  loadSessions: (activeOnly?: boolean) => Promise<void>
  refreshSessions: () => Promise<void>
  createNewSession: (title?: string, firstMessage?: string) => Promise<SessionResponse>
  updateSessionTitle: (sessionId: string, title: string) => Promise<void>
  deleteSessionById: (sessionId: string) => Promise<void>
  loadSessionDetail: (sessionId: string) => Promise<void>
  getSessionHistory: (sessionId: string, maxMessages?: number) => Promise<Array<{ role: string; content: string }>>
  setCurrentPage: (page: number) => void
  setPageSize: (size: number) => void
  clearSessionsError: () => void

  // Session utility
  getConversationHistory: (sessionId: string) => Array<{ role: string; content: string }>
  isSessionActive: (sessionId: string) => boolean
}

const useSessionsStoreBase = create<SessionsState>()(
  persist(
    (set, get) => ({
      // Initial state
      currentSessionId: null,
      currentSession: null,
      sessions: [],
      sessionsLoading: false,
      sessionsError: null,
      totalCount: 0,
      activeCount: 0,
      currentPage: 0,
      pageSize: 20,

      // Set current session
      setCurrentSession: (sessionId: string | null) => {
        set({ currentSessionId: sessionId })

        // Load session details if session ID is provided
        if (sessionId) {
          get().loadSessionDetail(sessionId)
        } else {
          set({ currentSession: null })
        }
      },

      // Load sessions list
      loadSessions: async (activeOnly: boolean = false) => {
        const state = get()
        if (state.sessionsLoading) return

        try {
          set({ sessionsLoading: true, sessionsError: null })

          const response: SessionListResponse = await listSessions(
            activeOnly,
            state.pageSize,
            state.currentPage * state.pageSize
          )

          set({
            sessions: response.sessions,
            totalCount: response.total_count,
            activeCount: response.active_count,
            sessionsLoading: false
          })
        } catch (error) {
          console.error('Failed to load sessions:', error)
          set({
            sessionsError: errorMessage(error),
            sessionsLoading: false
          })
        }
      },

      // Refresh sessions (reload current page)
      refreshSessions: async () => {
        await get().loadSessions()
      },

      // Create new session
      createNewSession: async (title?: string, firstMessage?: string): Promise<SessionResponse> => {
        try {
          const sessionTitle = title || (firstMessage ? generateSessionTitle(firstMessage) : '新对话')

          const request: CreateSessionRequest = {
            title: sessionTitle,
            metadata: firstMessage ? { first_message: firstMessage } : undefined
          }

          const newSession = await createSession(request)

          // Refresh sessions list
          await get().loadSessions()

          // Set as current session
          get().setCurrentSession(newSession.session_id)

          return newSession
        } catch (error) {
          console.error('Failed to create session:', error)
          throw error
        }
      },

      // Update session title
      updateSessionTitle: async (sessionId: string, title: string) => {
        try {
          await updateSession(sessionId, { title })

          // Update in local state
          set((state) => ({
            sessions: state.sessions.map(session =>
              session.session_id === sessionId
                ? { ...session, title, updated_at: new Date().toISOString() }
                : session
            )
          }))

          // Update current session if it's the one being updated
          if (get().currentSessionId === sessionId) {
            set((state) => ({
              currentSession: state.currentSession
                ? { ...state.currentSession, title }
                : null
            }))
          }
        } catch (error) {
          console.error('Failed to update session title:', error)
          throw error
        }
      },

      // Delete session
      deleteSessionById: async (sessionId: string) => {
        try {
          await deleteSession(sessionId)

          // Remove from local state
          set((state) => ({
            sessions: state.sessions.filter(session => session.session_id !== sessionId),
            totalCount: state.totalCount - 1,
            activeCount: state.sessions.find(s => s.session_id === sessionId)?.is_active
              ? state.activeCount - 1
              : state.activeCount
          }))

          // Clear current session if it's the one being deleted
          if (get().currentSessionId === sessionId) {
            set({ currentSessionId: null, currentSession: null })
          }
        } catch (error) {
          console.error('Failed to delete session:', error)
          throw error
        }
      },

      // Load session detail
      loadSessionDetail: async (sessionId: string) => {
        try {
          const sessionDetail = await getSession(sessionId)
          set({
            currentSession: sessionDetail.session,
            currentSessionId: sessionId
          })
        } catch (error) {
          console.error('Failed to load session detail:', error)
          set({
            sessionsError: errorMessage(error),
            currentSession: null,
            currentSessionId: null
          })
        }
      },

      // Get session history for LLM
      getSessionHistory: async (sessionId: string, maxMessages: number = 20) => {
        try {
          const context = await getSessionContext(sessionId, maxMessages)
          return context.conversation_history
        } catch (error) {
          console.error('Failed to get session history:', error)
          return []
        }
      },

      // Pagination
      setCurrentPage: (page: number) => {
        set({ currentPage: page })
        get().loadSessions()
      },

      setPageSize: (size: number) => {
        set({ pageSize: size, currentPage: 0 })
        get().loadSessions()
      },

      // Clear error
      clearSessionsError: () => {
        set({ sessionsError: null })
      },

      // Utility functions
      getConversationHistory: (sessionId: string) => {
        const session = get().sessions.find(s => s.session_id === sessionId)
        if (!session) return []

        // For now, return empty history. In a real implementation,
        // you might want to load the full session details
        return []
      },

      isSessionActive: (sessionId: string) => {
        const session = get().sessions.find(s => s.session_id === sessionId)
        return session?.is_active ?? false
      }
    }),
    {
      name: 'sessions-storage',
      storage: createJSONStorage(() => localStorage),
      version: 1,
      // Only persist essential data, not loading states
      partialize: (state) => ({
        currentSessionId: state.currentSessionId,
        currentPage: state.currentPage,
        pageSize: state.pageSize
      })
    }
  )
)

const useSessionsStore = createSelectors(useSessionsStoreBase)

export { useSessionsStore, type SessionsState }

// Helper function to format error messages
function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message
  return String(error)
}