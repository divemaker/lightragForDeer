"""
This module contains all the routers for the LightRAG API.
"""

from .document_routes import router as document_router
from .query_routes import router as query_router
from .graph_routes import router as graph_router
from .session_routes import create_session_routes, router as session_router
from .ollama_api import OllamaAPI

__all__ = ["document_router", "query_router", "graph_router", "session_router", "create_session_routes", "OllamaAPI"]
