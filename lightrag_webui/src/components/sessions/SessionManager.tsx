import React, { useState, useEffect } from 'react'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Card } from '@/components/ui/Card'
import { Badge } from '@/components/ui/Badge'
import { ScrollArea } from '@/components/ui/ScrollArea'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/Dialog'
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from '@/components/ui/AlertDialog'
import { Tooltip } from '@/components/ui/Tooltip'
import { useSessionsStore } from '@/stores/sessions'
import { formatSessionTime, truncateMessage } from '@/api/sessions'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import {
  PlusIcon,
  MessageSquareIcon,
  Edit3Icon,
  Trash2Icon,
  ClockIcon,
  CheckIcon
} from 'lucide-react'

interface SessionManagerProps {
  className?: string
  onSessionSelect?: (sessionId: string) => void
  currentSessionId?: string | null
}

export default function SessionManager({ className, onSessionSelect, currentSessionId }: SessionManagerProps) {
  const { t } = useTranslation()
  const {
    sessions,
    sessionsLoading,
    sessionsError,
    totalCount,
    activeCount,
    currentSessionId: storeCurrentSessionId,
    setCurrentSession,
    loadSessions,
    createNewSession,
    updateSessionTitle,
    deleteSessionById,
    refreshSessions
  } = useSessionsStore()

  const [newSessionTitle, setNewSessionTitle] = useState('')
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null)
  const [editingTitle, setEditingTitle] = useState('')
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false)
  const [sessionToDelete, setSessionToDelete] = useState<string | null>(null)
  const [createDialogOpen, setCreateDialogOpen] = useState(false)

  const effectiveCurrentSessionId = currentSessionId || storeCurrentSessionId

  // Load sessions on mount
  useEffect(() => {
    loadSessions()
  }, [loadSessions])

  const handleCreateSession = async () => {
    if (!newSessionTitle.trim()) return

    try {
      const newSession = await createNewSession(newSessionTitle.trim())
      setNewSessionTitle('')
      setCreateDialogOpen(false)
      toast.success(t('sessions.createSuccess', 'Session created successfully'))
      onSessionSelect?.(newSession.session_id)
    } catch (error) {
      toast.error(t('sessions.createError', 'Failed to create session'))
      console.error('Failed to create session:', error)
    }
  }

  const handleSelectSession = (sessionId: string) => {
    setCurrentSession(sessionId)
    onSessionSelect?.(sessionId)
  }

  const handleStartEditing = (sessionId: string, currentTitle: string) => {
    setEditingSessionId(sessionId)
    setEditingTitle(currentTitle)
  }

  const handleSaveEdit = async () => {
    if (!editingSessionId || !editingTitle.trim()) return

    try {
      await updateSessionTitle(editingSessionId, editingTitle.trim())
      setEditingSessionId(null)
      setEditingTitle('')
      toast.success(t('sessions.updateSuccess', 'Session updated successfully'))
    } catch (error) {
      toast.error(t('sessions.updateError', 'Failed to update session'))
      console.error('Failed to update session:', error)
    }
  }

  const handleCancelEdit = () => {
    setEditingSessionId(null)
    setEditingTitle('')
  }

  const handleDeleteSession = (sessionId: string) => {
    setSessionToDelete(sessionId)
    setDeleteDialogOpen(true)
  }

  const handleConfirmDelete = async () => {
    if (!sessionToDelete) return

    try {
      await deleteSessionById(sessionToDelete)
      setDeleteDialogOpen(false)
      setSessionToDelete(null)
      toast.success(t('sessions.deleteSuccess', 'Session deleted successfully'))
    } catch (error) {
      toast.error(t('sessions.deleteError', 'Failed to delete session'))
      console.error('Failed to delete session:', error)
    }
  }

  const handleRefresh = async () => {
    try {
      await refreshSessions()
      toast.success(t('sessions.refreshSuccess', 'Sessions refreshed'))
    } catch (error) {
      toast.error(t('sessions.refreshError', 'Failed to refresh sessions'))
    }
  }

  if (sessionsError) {
    return (
      <Card className={`p-4 ${className}`}>
        <div className="flex items-center justify-between">
          <div>
            <h3 className="font-medium text-red-600">
              {t('sessions.errorLoading', 'Error loading sessions')}
            </h3>
            <p className="text-sm text-muted-foreground mt-1">{sessionsError}</p>
          </div>
          <Button variant="outline" size="sm" onClick={handleRefresh}>
            {t('common.retry', 'Retry')}
          </Button>
        </div>
      </Card>
    )
  }

  return (
    <div className={`flex flex-col h-full ${className}`}>
      {/* Header */}
      <div className="flex items-center justify-between p-4 border-b">
        <div>
          <h2 className="text-lg font-semibold">{t('sessions.title', 'Sessions')}</h2>
          <p className="text-sm text-muted-foreground">
            {activeCount} {t('sessions.active', 'active')} • {totalCount} {t('sessions.total', 'total')}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Tooltip content={t('sessions.refresh', 'Refresh sessions')}>
            <Button variant="outline" size="sm" onClick={handleRefresh} disabled={sessionsLoading}>
              <ClockIcon className="h-4 w-4" />
            </Button>
          </Tooltip>
          <Dialog open={createDialogOpen} onOpenChange={setCreateDialogOpen}>
            <DialogTrigger asChild>
              <Button size="sm">
                <PlusIcon className="h-4 w-4 mr-1" />
                {t('sessions.new', 'New')}
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>{t('sessions.createNew', 'Create New Session')}</DialogTitle>
              </DialogHeader>
              <div className="space-y-4">
                <Input
                  placeholder={t('sessions.titlePlaceholder', 'Enter session title...')}
                  value={newSessionTitle}
                  onChange={(e) => setNewSessionTitle(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      handleCreateSession()
                    }
                  }}
                />
                <div className="flex justify-end gap-2">
                  <Button variant="outline" onClick={() => setCreateDialogOpen(false)}>
                    {t('common.cancel', 'Cancel')}
                  </Button>
                  <Button onClick={handleCreateSession} disabled={!newSessionTitle.trim()}>
                    {t('sessions.create', 'Create')}
                  </Button>
                </div>
              </div>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {/* Sessions List */}
      <ScrollArea className="flex-1">
        <div className="p-2">
          {sessionsLoading && sessions.length === 0 ? (
            <div className="flex items-center justify-center py-8">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
            </div>
          ) : sessions.length === 0 ? (
            <div className="text-center py-8">
              <MessageSquareIcon className="h-12 w-12 mx-auto text-muted-foreground mb-4" />
              <h3 className="font-medium text-muted-foreground mb-2">
                {t('sessions.noSessions', 'No sessions yet')}
              </h3>
              <p className="text-sm text-muted-foreground mb-4">
                {t('sessions.noSessionsDesc', 'Create your first session to start chatting')}
              </p>
              <Button onClick={() => setCreateDialogOpen(true)} size="sm">
                <PlusIcon className="h-4 w-4 mr-1" />
                {t('sessions.createFirst', 'Create First Session')}
              </Button>
            </div>
          ) : (
            <div className="space-y-2">
              {sessions.map((session) => (
                <Card
                  key={session.session_id}
                  className={`p-3 cursor-pointer transition-all hover:shadow-md ${
                    effectiveCurrentSessionId === session.session_id
                      ? 'ring-2 ring-primary bg-primary/5'
                      : ''
                  }`}
                  onClick={() => handleSelectSession(session.session_id)}
                >
                  <div className="flex items-start justify-between">
                    <div className="flex-1 min-w-0">
                      {editingSessionId === session.session_id ? (
                        <div className="flex items-center gap-2 mb-2" onClick={(e) => e.stopPropagation()}>
                          <Input
                            value={editingTitle}
                            onChange={(e) => setEditingTitle(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter') {
                                handleSaveEdit()
                              } else if (e.key === 'Escape') {
                                handleCancelEdit()
                              }
                            }}
                            className="h-8"
                            autoFocus
                          />
                          <Button size="sm" onClick={(e) => { e.stopPropagation(); handleSaveEdit() }}>
                            <CheckIcon className="h-3 w-3" />
                          </Button>
                          <Button variant="outline" size="sm" onClick={(e) => { e.stopPropagation(); handleCancelEdit() }}>
                            ×
                          </Button>
                        </div>
                      ) : (
                        <div className="flex items-center gap-2 mb-2">
                          <h3 className="font-medium truncate">{session.title}</h3>
                          {session.is_active && (
                            <Badge variant="secondary" className="text-xs">
                              {t('sessions.active', 'Active')}
                            </Badge>
                          )}
                        </div>
                      )}
                      <div className="flex items-center gap-4 text-sm text-muted-foreground">
                        <span>{session.message_count} {t('sessions.messages', 'messages')}</span>
                        <span>{formatSessionTime(session.updated_at)}</span>
                      </div>
                    </div>
                    <div className="flex items-center gap-1 ml-2" onClick={(e) => e.stopPropagation()}>
                      {editingSessionId !== session.session_id && (
                        <>
                          <Tooltip content={t('sessions.edit', 'Edit title')}>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => handleStartEditing(session.session_id, session.title)}
                            >
                              <Edit3Icon className="h-3 w-3" />
                            </Button>
                          </Tooltip>
                          <Tooltip content={t('sessions.delete', 'Delete session')}>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => handleDeleteSession(session.session_id)}
                            >
                              <Trash2Icon className="h-3 w-3" />
                            </Button>
                          </Tooltip>
                        </>
                      )}
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      </ScrollArea>

      {/* Delete Confirmation Dialog */}
      <AlertDialog open={deleteDialogOpen} onOpenChange={setDeleteDialogOpen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t('sessions.deleteConfirm', 'Delete Session?')}</AlertDialogTitle>
            <AlertDialogDescription>
              {t('sessions.deleteConfirmDesc', 'This action cannot be undone. All messages in this session will be permanently deleted.')}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>{t('common.cancel', 'Cancel')}</AlertDialogCancel>
            <AlertDialogAction onClick={handleConfirmDelete} className="bg-destructive text-destructive-foreground">
              {t('sessions.delete', 'Delete')}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}