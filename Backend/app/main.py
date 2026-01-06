"""
Main Application Entry Point
FastAPI Backend for Performance Tracker
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os

app = FastAPI(
    title="Performance Tracker API",
    version="2.0.0",
    description="Backend API for Performance Management System"
)

# ✅ CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# إنشاء المجلدات المطلوبة
os.makedirs("uploads", exist_ok=True)
os.makedirs("outputs", exist_ok=True)

# Mount Static Files للوصول المباشر للملفات
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
app.mount("/outputs", StaticFiles(directory="outputs"), name="outputs")

# ✅ تحميل الموجهات (Routers)
try:
    from app.routes import etl
    app.include_router(etl.router, prefix="/api", tags=["ETL"])
    print("✅ ETL routes loaded")
except Exception as e:
    print(f"⚠️ ETL routes error: {e}")

try:
    from app.routes import analysis
    app.include_router(analysis.router, prefix="/api/analysis", tags=["Analysis"])
    print("✅ Analysis routes loaded")
except Exception as e:
    print(f"⚠️ Analysis routes error: {e}")

try:
    from app.routes import digital
    app.include_router(digital.router, prefix="/api", tags=["Digital"])
    print("✅ Digital routes loaded")
except Exception as e:
    print(f"⚠️ Digital routes error: {e}")


@app.get("/")
async def root():
    return {
        "status": "online",
        "version": "2.0.0",
        "message": "Performance Tracker API",
        "docs": "/docs",
        "available_endpoints": [
            "/api/upload",
            "/api/output-files",
            "/api/analysis",
            "/api/digital",
            "/api/corrective-action"
        ]
    }


@app.get("/health")
async def health():
    return {"status": "healthy", "version": "2.0.0"}
