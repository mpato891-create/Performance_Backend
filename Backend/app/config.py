from pydantic_settings import BaseSettings
from pathlib import Path
from typing import List


class Settings(BaseSettings):
    PROJECT_NAME: str = "Performance Management System"
    VERSION: str = "2.0.0"
    
    # ✅ استخدام absolute paths بدل relative
    BASE_DIR: Path = Path(__file__).resolve().parent.parent  # مجلد الـ project الرئيسي
    UPLOAD_DIR: Path = BASE_DIR / "uploads"
    OUTPUT_DIR: Path = BASE_DIR / "outputs"
    
    # API Configuration
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    
    # ✅ File Upload Settings
    ALLOWED_EXTENSIONS: set = {".xlsx", ".xls"}
    MAX_FILE_SIZE: int = 50 * 1024 * 1024  # 50 MB
    
    # CORS & Debug
    DEBUG: bool = True
    CORS_ORIGINS: List[str] = ["*"]
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"


settings = Settings()


# Create directories automatically
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ✅ طباعة المسارات للتشخيص
if settings.DEBUG:
    print(f"📁 BASE_DIR: {settings.BASE_DIR}")
    print(f"📁 UPLOAD_DIR: {settings.UPLOAD_DIR}")
    print(f"📁 OUTPUT_DIR: {settings.OUTPUT_DIR}")
