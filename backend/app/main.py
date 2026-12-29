from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.auth import router as auth_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.documents import router as documents_router
from app.api.v1.finance import router as finance_router
from app.api.v1.health import router as health_router
from app.api.v1.memories import router as memories_router
from app.api.v1.productivity import router as productivity_router
from app.api.v1.profile import router as profile_router
from app.core.config import Settings, get_settings
from app.core.security import JWKSCache
from app.rag.embeddings.model_manager import EmbeddingModelManager
from app.services.auth_service import AuthService
from app.modules.documents.document_service import DocumentService
from app.modules.conversations.conversation_service import ConversationService
from app.modules.finance.finance_service import FinanceService
from app.modules.memory.extraction_service import KnowledgeExtractionService
from app.modules.memory.memory_service import MemoryService
from app.modules.productivity.productivity_service import ProductivityService
from app.rag.generation.providers import create_llm_provider
from app.services.profile_service import ProfileService


def create_app(
    settings: Settings | None = None,
    *,
    jwks_cache: JWKSCache | None = None,
    profile_service: ProfileService | None = None,
) -> FastAPI:
    app_settings = settings or get_settings()
    application = FastAPI(
        title="PLA-AI API",
        description="Authenticated identity, secure profiles, and private document ingestion API.",
        version="0.1.0",
    )
    application.state.settings = app_settings
    application.state.jwks_cache = jwks_cache or JWKSCache(app_settings)
    application.state.auth_service = AuthService(app_settings)
    application.state.profile_service = profile_service or ProfileService(app_settings)
    application.state.document_service = DocumentService(app_settings)
    application.state.embedding_model_manager = EmbeddingModelManager(app_settings)
    llm_provider = create_llm_provider(app_settings)
    application.state.memory_service = MemoryService(app_settings)
    application.state.finance_service = FinanceService(app_settings)
    application.state.productivity_service = ProductivityService(
        app_settings,
        finance_service=application.state.finance_service,
        memory_service=application.state.memory_service,
    )
    application.state.knowledge_extraction_service = KnowledgeExtractionService(llm_provider)
    application.state.conversation_service = ConversationService(
        app_settings,
        application.state.embedding_model_manager,
        llm_provider,
        memory_service=application.state.memory_service,
        finance_service=application.state.finance_service,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(app_settings.cors_allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "apikey"],
    )
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(auth_router, prefix="/api/v1/auth")
    application.include_router(profile_router, prefix="/api/v1/profile")
    application.include_router(documents_router, prefix="/api/v1/documents")
    application.include_router(conversations_router, prefix="/api/v1/conversations")
    application.include_router(memories_router, prefix="/api/v1/memories")
    application.include_router(finance_router, prefix="/api/v1/finance")
    application.include_router(productivity_router, prefix="/api/v1/productivity")
    return application


app = create_app()
