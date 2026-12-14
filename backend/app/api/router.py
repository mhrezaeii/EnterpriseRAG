from fastapi import APIRouter

from app.api.collections import router as collections_router

api_router = APIRouter()
api_router.include_router(collections_router)
