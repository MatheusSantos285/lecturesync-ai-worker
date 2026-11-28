from fastapi import APIRouter
from app.api.v1.endpoints import transcription

api_v1_router = APIRouter()
api_v1_router.include_router(transcription.router)