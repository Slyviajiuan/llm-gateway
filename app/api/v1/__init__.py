from fastapi import APIRouter

from . import chat, embeddings, health

router = APIRouter(prefix="/v1")
router.include_router(chat.router)
router.include_router(embeddings.router)
router.include_router(health.router)

__all__ = ["router"]
