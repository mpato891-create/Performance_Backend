from pydantic import BaseModel
from typing import Optional, List, Dict, Any

class ETLResponse(BaseModel):
    success: bool
    message: str
    files_processed: int
    output_file: Optional[str] = None
    sheets_created: List[str] = []
    errors: List[str] = []
    total_rows: Dict[str, int] = {}

class AnalysisResponse(BaseModel):
    success: bool
    message: str
    output_file: Optional[str] = None
    summary: Optional[Dict[str, Any]] = None
    details_count: int = 0
    change_stats: Optional[Dict[str, int]] = None

class ProgressResponse(BaseModel):
    status: str  # "idle" | "processing" | "completed" | "failed"
    progress: int  # 0-100
    current_file: Optional[str] = None
    message: str
