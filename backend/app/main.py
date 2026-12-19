from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.academics import router as academics_router
from app.api.auth import router as auth_router
from app.api.ml_status import router as ml_router
from app.api.portal import admin_portal, student_portal, teacher_portal
from app.api.student import router as student_router
from app.api.teacher import router as teacher_router
from app.core.config import settings

app = FastAPI(title=settings.app_name, docs_url="/api/docs", openapi_url="/api/openapi.json")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)

app.include_router(auth_router, prefix="/api")
app.include_router(teacher_router, prefix="/api")
app.include_router(teacher_portal, prefix="/api")
app.include_router(student_router, prefix="/api")
app.include_router(student_portal, prefix="/api")
app.include_router(admin_portal, prefix="/api")
app.include_router(academics_router, prefix="/api")
app.include_router(ml_router, prefix="/api")


@app.get("/api/health")
def health():
    return {"ok": True, "environment": settings.environment}
