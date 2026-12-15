from fastapi import APIRouter

from app.api.answers import router as answers_router
from app.api.audit import router as audit_router
from app.api.auth import router as auth_router
from app.api.collections import router as collections_router
from app.api.conversations import router as conversations_router
from app.api.documents import router as documents_router
from app.api.search import router as search_router
from app.api.memberships import router as memberships_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(audit_router)
api_router.include_router(memberships_router)
api_router.include_router(answers_router)
api_router.include_router(conversations_router)
api_router.include_router(collections_router)
api_router.include_router(documents_router)
api_router.include_router(search_router)
