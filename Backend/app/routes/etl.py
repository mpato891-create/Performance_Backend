from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
from typing import List, Dict
import shutil
import os
import time
from pathlib import Path
from datetime import datetime

from app.config import settings
from app.models.responses import ETLResponse, ProgressResponse
from app.core.ETL import process_files

router = APIRouter()

# Global progress tracking
processing_status = {
    "status": "idle",
    "progress": 0,
    "current_file": None,
    "message": "Ready"
}


def update_progress(current: int, total: int, current_file: str = None):
    """تحديث حالة التقدم"""
    global processing_status
    processing_status["progress"] = int((current / total) * 100) if total > 0 else 0
    processing_status["current_file"] = current_file
    processing_status["message"] = f"Processing file {current}/{total}"


@router.post("/upload", response_model=ETLResponse)
async def upload_files(files: List[UploadFile] = File(...)):
    """
    رفع ومعالجة ملفات Excel الأسبوعية
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")
    
    # Validate files
    errors = []
    for file in files:
        if not file.filename:
            errors.append("File without name detected")
            continue
        
        ext = Path(file.filename).suffix.lower()
        if ext not in settings.ALLOWED_EXTENSIONS:
            errors.append(f"Invalid file type: {file.filename}")
    
    if errors:
        raise HTTPException(status_code=400, detail={"errors": errors})
    
    # Create session folder
    session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_folder = settings.UPLOAD_DIR / session_id
    session_folder.mkdir(parents=True, exist_ok=True)
    
    # Save uploaded files
    saved_files = []
    for file in files:
        file_path = session_folder / file.filename
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        saved_files.append(str(file_path))
    
    # Process files
    try:
        global processing_status
        processing_status = {
            "status": "processing",
            "progress": 0,
            "current_file": saved_files[0] if saved_files else None,
            "message": "Starting ETL process..."
        }
        
        result = await process_files(
            folder_path=str(session_folder),
            output_dir=str(settings.OUTPUT_DIR),
            session_id=session_id,
            progress_callback=update_progress
        )
        
        processing_status["status"] = "completed"
        processing_status["progress"] = 100
        processing_status["message"] = "ETL completed successfully"
        
        return ETLResponse(
            success=True,
            message="Files processed successfully",
            files_processed=result["files_processed"],
            output_file=f"/outputs/{result['output_filename']}",
            sheets_created=result["sheets_created"],
            errors=[],
            total_rows={"total": result["total_rows"]}
        )
    
    except Exception as e:
        processing_status["status"] = "failed"
        processing_status["message"] = str(e)
        raise HTTPException(status_code=500, detail=f"ETL processing failed: {str(e)}")


@router.get("/status", response_model=ProgressResponse)
async def get_status():
    """الحصول على حالة المعالجة الحالية"""
    return ProgressResponse(**processing_status)


# ================== LIST OUTPUT FILES ==================
@router.get("/output-files")
async def list_output_files() -> Dict:
    """
    عرض قائمة الملفات المُنتجة
    """
    try:
        output_path = Path(settings.OUTPUT_DIR)
        if not output_path.exists():
            return {"files": []}
        
        files = []
        for file_path in output_path.glob("*.xlsx"):
            stat = file_path.stat()
            
            # تحديد نوع الملف
            file_type = "Summary" if "Summary" in file_path.name else "Weekly_Trend"
            
            files.append({
                "filename": file_path.name,
                "size": stat.st_size,
                "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "type": file_type
            })
        
        # ترتيب حسب تاريخ الإنشاء (الأحدث أولاً)
        files.sort(key=lambda x: x["created"], reverse=True)
        
        return {"files": files}
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list files: {str(e)}")


# ================== DOWNLOAD FILE ==================
@router.get("/download/{filename}")
async def download_file(filename: str):
    """تحميل ملف المخرجات"""
    file_path = settings.OUTPUT_DIR / filename
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    # التحقق من الأمان
    if not file_path.resolve().is_relative_to(settings.OUTPUT_DIR.resolve()):
        raise HTTPException(status_code=403, detail="Access denied")
    
    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


# ================== DELETE FILE ==================
@router.delete("/output-files/{filename}")
async def delete_output_file(filename: str) -> Dict:
    """
    حذف ملف من مجلد outputs
    """
    try:
        file_path = Path(settings.OUTPUT_DIR) / filename
        
        # التحقق من وجود الملف
        if not file_path.exists():
            raise HTTPException(
                status_code=404,
                detail=f"File '{filename}' not found"
            )
        
        # التحقق من الأمان (Security Check)
        if not file_path.resolve().is_relative_to(Path(settings.OUTPUT_DIR).resolve()):
            raise HTTPException(
                status_code=403,
                detail="Access denied: Invalid file path"
            )
        
        # محاولة الحذف مع retry mechanism
        max_attempts = 3
        for attempt in range(max_attempts):
            try:
                os.remove(file_path)
                return {
                    "message": f"File '{filename}' deleted successfully",
                    "filename": filename,
                    "deleted_at": datetime.now().isoformat()
                }
            except PermissionError:
                if attempt < max_attempts - 1:
                    time.sleep(0.5)
                else:
                    raise HTTPException(
                        status_code=403,
                        detail=f"Permission denied: Cannot delete '{filename}'. "
                               f"File may be open in another program (Excel, etc.)"
                    )
    
    except HTTPException:
        raise
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"File '{filename}' not found"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete file: {str(e)}"
        )
