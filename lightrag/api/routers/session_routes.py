"""
This module contains all session-related routes for the LightRAG API.
Provides conversation session management and context handling.
"""

import json
import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ascii_colors import trace_exception
from lightrag.api.utils_api import get_combined_auth_dependency

router = APIRouter(tags=["sessions"])
logger = logging.getLogger("lightrag")


class SessionMessage(BaseModel):
    """Represents a single message in a conversation session"""
    role: str = Field(..., description="Message role: 'user' or 'assistant'")
    content: str = Field(..., description="Message content")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Message timestamp")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Optional message metadata")


class ConversationSession(BaseModel):
    """Represents a conversation session with metadata"""
    session_id: str = Field(..., description="Unique session identifier")
    title: str = Field(..., description="Session title")
    messages: List[SessionMessage] = Field(default_factory=list, description="Conversation messages")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Session creation time")
    updated_at: datetime = Field(default_factory=datetime.utcnow, description="Last update time")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Optional session metadata")
    is_active: bool = Field(default=True, description="Whether the session is active")


class CreateSessionRequest(BaseModel):
    """Request model for creating a new session"""
    title: str = Field(..., min_length=1, max_length=200, description="Session title")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Optional session metadata")


class UpdateSessionRequest(BaseModel):
    """Request model for updating a session"""
    title: Optional[str] = Field(None, min_length=1, max_length=200, description="New session title")
    is_active: Optional[bool] = Field(None, description="Session active status")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Updated session metadata")


class AddMessageRequest(BaseModel):
    """Request model for adding a message to a session"""
    role: str = Field(..., pattern="^(user|assistant)$", description="Message role: 'user' or 'assistant'")
    content: str = Field(..., min_length=1, description="Message content")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Optional message metadata")


class SessionResponse(BaseModel):
    """Response model for session operations"""
    session_id: str
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime
    is_active: bool
    metadata: Optional[Dict[str, Any]] = None


class SessionListResponse(BaseModel):
    """Response model for session list"""
    sessions: List[SessionResponse]
    total_count: int
    active_count: int


class SessionDetailResponse(BaseModel):
    """Response model for detailed session information"""
    session: ConversationSession
    message_count: int
    context_summary: Optional[str] = None


# In-memory session storage (in production, use a proper database)
session_storage: Dict[str, ConversationSession] = {}


def create_session_routes(rag, api_key: Optional[str] = None):
    """Create session management routes"""
    combined_auth = get_combined_auth_dependency(api_key)

    @router.post(
        "/sessions",
        response_model=SessionResponse,
        dependencies=[Depends(combined_auth)],
        responses={
            200: {
                "description": "Session created successfully",
                "content": {
                    "application/json": {
                        "example": {
                            "session_id": "session_123456",
                            "title": "AI Research Discussion",
                            "message_count": 0,
                            "created_at": "2024-01-01T00:00:00Z",
                            "updated_at": "2024-01-01T00:00:00Z",
                            "is_active": True,
                            "metadata": {"topic": "AI research"}
                        }
                    }
                }
            },
            400: {"description": "Bad Request - Invalid session data"},
            500: {"description": "Internal Server Error"}
        }
    )
    async def create_session(request: CreateSessionRequest):
        """
        Create a new conversation session.

        Args:
            request: Session creation data with title and optional metadata

        Returns:
            SessionResponse: Created session information

        Raises:
            HTTPException: If session creation fails
        """
        try:
            session_id = f"session_{uuid.uuid4().hex[:12]}"

            session = ConversationSession(
                session_id=session_id,
                title=request.title,
                metadata=request.metadata or {}
            )

            session_storage[session_id] = session

            logger.info(f"Created new session: {session_id} with title: {request.title}")

            return SessionResponse(
                session_id=session.session_id,
                title=session.title,
                message_count=len(session.messages),
                created_at=session.created_at,
                updated_at=session.updated_at,
                is_active=session.is_active,
                metadata=session.metadata
            )

        except Exception as e:
            logger.error(f"Failed to create session: {str(e)}")
            trace_exception(e)
            raise HTTPException(status_code=500, detail=f"Failed to create session: {str(e)}")

    @router.get(
        "/sessions",
        response_model=SessionListResponse,
        dependencies=[Depends(combined_auth)],
        responses={
            200: {
                "description": "Session list retrieved successfully",
                "content": {
                    "application/json": {
                        "example": {
                            "sessions": [
                                {
                                    "session_id": "session_123456",
                                    "title": "AI Research Discussion",
                                    "message_count": 5,
                                    "created_at": "2024-01-01T00:00:00Z",
                                    "updated_at": "2024-01-01T01:00:00Z",
                                    "is_active": True
                                }
                            ],
                            "total_count": 1,
                            "active_count": 1
                        }
                    }
                }
            }
        }
    )
    async def list_sessions(
        active_only: bool = Query(False, description="Filter only active sessions"),
        limit: int = Query(50, ge=1, le=100, description="Maximum number of sessions to return"),
        offset: int = Query(0, ge=0, description="Number of sessions to skip")
    ):
        """
        List conversation sessions with pagination and filtering.

        Args:
            active_only: Filter only active sessions
            limit: Maximum number of sessions to return
            offset: Number of sessions to skip

        Returns:
            SessionListResponse: List of sessions with counts
        """
        try:
            sessions = list(session_storage.values())

            # Filter active sessions if requested
            if active_only:
                sessions = [s for s in sessions if s.is_active]

            # Sort by updated_at (most recent first)
            sessions.sort(key=lambda x: x.updated_at, reverse=True)

            # Apply pagination
            total_count = len(sessions)
            active_count = len([s for s in session_storage.values() if s.is_active])

            paginated_sessions = sessions[offset:offset + limit]

            session_responses = [
                SessionResponse(
                    session_id=session.session_id,
                    title=session.title,
                    message_count=len(session.messages),
                    created_at=session.created_at,
                    updated_at=session.updated_at,
                    is_active=session.is_active,
                    metadata=session.metadata
                )
                for session in paginated_sessions
            ]

            return SessionListResponse(
                sessions=session_responses,
                total_count=total_count,
                active_count=active_count
            )

        except Exception as e:
            logger.error(f"Failed to list sessions: {str(e)}")
            trace_exception(e)
            raise HTTPException(status_code=500, detail=f"Failed to list sessions: {str(e)}")

    @router.get(
        "/sessions/{session_id}",
        response_model=SessionDetailResponse,
        dependencies=[Depends(combined_auth)],
        responses={
            200: {"description": "Session details retrieved successfully"},
            404: {"description": "Session not found"},
            500: {"description": "Internal Server Error"}
        }
    )
    async def get_session(session_id: str):
        """
        Get detailed information about a specific session.

        Args:
            session_id: Unique session identifier

        Returns:
            SessionDetailResponse: Detailed session information

        Raises:
            HTTPException: If session is not found
        """
        try:
            if session_id not in session_storage:
                raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

            session = session_storage[session_id]

            # Generate context summary (simple implementation)
            context_summary = None
            if session.messages:
                # Simple summary: first user message or title
                first_user_msg = next((msg for msg in session.messages if msg.role == "user"), None)
                if first_user_msg:
                    context_summary = first_user_msg.content[:100] + "..." if len(first_user_msg.content) > 100 else first_user_msg.content

            return SessionDetailResponse(
                session=session,
                message_count=len(session.messages),
                context_summary=context_summary
            )

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to get session {session_id}: {str(e)}")
            trace_exception(e)
            raise HTTPException(status_code=500, detail=f"Failed to get session: {str(e)}")

    @router.put(
        "/sessions/{session_id}",
        response_model=SessionResponse,
        dependencies=[Depends(combined_auth)],
        responses={
            200: {"description": "Session updated successfully"},
            404: {"description": "Session not found"},
            400: {"description": "Bad Request - Invalid update data"},
            500: {"description": "Internal Server Error"}
        }
    )
    async def update_session(session_id: str, request: UpdateSessionRequest):
        """
        Update an existing session.

        Args:
            session_id: Unique session identifier
            request: Update data

        Returns:
            SessionResponse: Updated session information

        Raises:
            HTTPException: If session is not found or update fails
        """
        try:
            if session_id not in session_storage:
                raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

            session = session_storage[session_id]

            # Update fields
            if request.title is not None:
                session.title = request.title
            if request.is_active is not None:
                session.is_active = request.is_active
            if request.metadata is not None:
                session.metadata = request.metadata

            # Update timestamp
            session.updated_at = datetime.utcnow()

            logger.info(f"Updated session {session_id}")

            return SessionResponse(
                session_id=session.session_id,
                title=session.title,
                message_count=len(session.messages),
                created_at=session.created_at,
                updated_at=session.updated_at,
                is_active=session.is_active,
                metadata=session.metadata
            )

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to update session {session_id}: {str(e)}")
            trace_exception(e)
            raise HTTPException(status_code=500, detail=f"Failed to update session: {str(e)}")

    @router.delete(
        "/sessions/{session_id}",
        dependencies=[Depends(combined_auth)],
        responses={
            200: {"description": "Session deleted successfully"},
            404: {"description": "Session not found"},
            500: {"description": "Internal Server Error"}
        }
    )
    async def delete_session(session_id: str):
        """
        Delete a conversation session.

        Args:
            session_id: Unique session identifier

        Returns:
            Dict: Deletion confirmation

        Raises:
            HTTPException: If session is not found
        """
        try:
            if session_id not in session_storage:
                raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

            del session_storage[session_id]

            logger.info(f"Deleted session {session_id}")

            return {"message": f"Session {session_id} deleted successfully"}

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to delete session {session_id}: {str(e)}")
            trace_exception(e)
            raise HTTPException(status_code=500, detail=f"Failed to delete session: {str(e)}")

    @router.post(
        "/sessions/{session_id}/messages",
        response_model=SessionMessage,
        dependencies=[Depends(combined_auth)],
        responses={
            200: {"description": "Message added successfully"},
            404: {"description": "Session not found"},
            400: {"description": "Bad Request - Invalid message data"},
            500: {"description": "Internal Server Error"}
        }
    )
    async def add_message(session_id: str, request: AddMessageRequest):
        """
        Add a message to a conversation session.

        Args:
            session_id: Unique session identifier
            request: Message data

        Returns:
            SessionMessage: Added message information

        Raises:
            HTTPException: If session is not found or message is invalid
        """
        try:
            if session_id not in session_storage:
                raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

            session = session_storage[session_id]

            message = SessionMessage(
                role=request.role,
                content=request.content,
                metadata=request.metadata or {}
            )

            session.messages.append(message)
            session.updated_at = datetime.utcnow()

            logger.info(f"Added {request.role} message to session {session_id}")

            return message

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to add message to session {session_id}: {str(e)}")
            trace_exception(e)
            raise HTTPException(status_code=500, detail=f"Failed to add message: {str(e)}")

    @router.get(
        "/sessions/{session_id}/context",
        dependencies=[Depends(combined_auth)],
        responses={
            200: {
                "description": "Session context retrieved successfully",
                "content": {
                    "application/json": {
                        "example": {
                            "session_id": "session_123456",
                            "conversation_history": [
                                {"role": "user", "content": "What is AI?"},
                                {"role": "assistant", "content": "AI is artificial intelligence..."}
                            ],
                            "message_count": 2,
                            "last_updated": "2024-01-01T01:00:00Z"
                        }
                    }
                }
            },
            404: {"description": "Session not found"},
            500: {"description": "Internal Server Error"}
        }
    )
    async def get_session_context(
        session_id: str,
        max_messages: int = Query(20, ge=1, le=100, description="Maximum number of messages to return")
    ):
        """
        Get conversation context for a session, formatted for LLM queries.

        Args:
            session_id: Unique session identifier
            max_messages: Maximum number of recent messages to include

        Returns:
            Dict: Session context formatted for LLM consumption

        Raises:
            HTTPException: If session is not found
        """
        try:
            if session_id not in session_storage:
                raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

            session = session_storage[session_id]

            # Get recent messages (most recent first)
            recent_messages = session.messages[-max_messages:] if session.messages else []

            # Format for LLM consumption
            conversation_history = [
                {
                    "role": msg.role,
                    "content": msg.content
                }
                for msg in recent_messages
            ]

            return {
                "session_id": session_id,
                "conversation_history": conversation_history,
                "message_count": len(session.messages),
                "last_updated": session.updated_at.isoformat(),
                "session_title": session.title
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to get context for session {session_id}: {str(e)}")
            trace_exception(e)
            raise HTTPException(status_code=500, detail=f"Failed to get session context: {str(e)}")

    @router.delete(
        "/sessions/{session_id}/messages",
        dependencies=[Depends(combined_auth)],
        responses={
            200: {"description": "Messages cleared successfully"},
            404: {"description": "Session not found"},
            500: {"description": "Internal Server Error"}
        }
    )
    async def clear_session_messages(session_id: str):
        """
        Clear all messages from a session while keeping the session itself.

        Args:
            session_id: Unique session identifier

        Returns:
            Dict: Clear confirmation

        Raises:
            HTTPException: If session is not found
        """
        try:
            if session_id not in session_storage:
                raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

            session = session_storage[session_id]
            message_count = len(session.messages)
            session.messages.clear()
            session.updated_at = datetime.utcnow()

            logger.info(f"Cleared {message_count} messages from session {session_id}")

            return {
                "message": f"Cleared {message_count} messages from session {session_id}",
                "session_id": session_id,
                "messages_cleared": message_count
            }

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to clear messages from session {session_id}: {str(e)}")
            trace_exception(e)
            raise HTTPException(status_code=500, detail=f"Failed to clear messages: {str(e)}")

    return router