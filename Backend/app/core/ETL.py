import pandas as pd
import re
import glob
import os
from pathlib import Path
from typing import Dict, Callable, Optional
import warnings
from datetime import datetime

warnings.filterwarnings("ignore")

# ================== SHEET RULES ==================
SHEET_RULES = [
    {"name": "inboundcc", "type": "Inbound", "skiprows": 17, "stop_at_gap": False},
    {"name": "outboundcc", "type": "Outbound", "skiprows": 17, "stop_at_gap": False},
    {"name": "backofficecc", "type": "BackOffice", "skiprows": 5, "stop_at_gap": False},
    {"name": "medicalaudit", "type": "Medical", "skiprows": 2, "stop_at_gap": True, "force_cols": 31},
    {"name": "medicalauditer", "type": "Medical_ER", "skiprows": 2, "stop_at_gap": True, "force_cols": 31},
    {"name": "digitalmarketingksa", "type": "Digital_KSA", "skiprows": 2, "stop_at_gap": False, "filter_latest_month": True},
    {"name": "digitalmarketingegypt", "type": "Digital_Egypt", "skiprows": 2, "stop_at_gap": False, "filter_latest_month": True},
]

# ================== HELPER FUNCTIONS ==================
def clean_col_name(s: str) -> str:
    """تنظيف أسماء الأعمدة من الرموز والمسافات"""
    s = "" if s is None else str(s)
    s = s.strip()
    s = re.sub(r"[^\w\s\.]", "", s)
    s = s.replace(" ", "_")
    s = re.sub(r"_{2,}", "_", s)
    return s.strip("_")

def normalize_p_col(s: str) -> str:
    """تطبيع اسم العمود للبحث عن Productivity"""
    return str(s).replace(".", "").replace(" ", "_").strip("_").lower()

def normalize_sheet_name(s: str) -> str:
    """تطبيع اسم الشيت"""
    s = str(s).lower()
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"[^a-z0-9]", "", s)
    return s

def cut_to_p_productivity(df: pd.DataFrame) -> pd.DataFrame:
    """قص الجدول عند عمود الإنتاجية"""
    # حذف الأعمدة غير المسماة
    df = df.loc[:, ~df.columns.str.contains('^Unnamed', case=False)]
    
    # البحث عن عمود الإنتاجية
    for c in df.columns:
        norm_c = normalize_p_col(c)
        if norm_c in ["p_productivity", "productivity", "productivity_ach"]:
            return df.loc[:, :c]
    
    # حد أقصى 60 عمود إذا الجدول ضخم
    if df.shape[1] > 100:
        return df.iloc[:, :60]
    
    return df

def extract_week_num(file_name: str) -> str:
    """استخراج رقم الأسبوع من اسم الملف"""
    m = re.search(r"\bW(\d+)\b", str(file_name), flags=re.IGNORECASE)
    return f"W{m.group(1)}" if m else "Missing_Week"

def detect_report_date(file_path: str, sheet_name: str) -> str:
    """اكتشاف تاريخ التقرير"""
    try:
        raw = pd.read_excel(file_path, sheet_name=sheet_name, header=None, engine="openpyxl", nrows=30)
        
        # البحث عن خلية "Current"
        for r in range(raw.shape[0]):
            for c in range(raw.shape[1]):
                v = raw.iat[r, c]
                if isinstance(v, str) and v.strip().lower() == "current":
                    if c + 1 < raw.shape[1]:
                        dt = pd.to_datetime(raw.iat[r, c + 1], errors="coerce")
                        if pd.notna(dt):
                            return dt.date().isoformat()
        
        # البحث عن أول تاريخ
        for r in range(min(25, raw.shape[0])):
            for c in range(min(10, raw.shape[1])):
                dt = pd.to_datetime(raw.iat[r, c], errors="coerce")
                if pd.notna(dt) and dt.year > 2020:
                    return dt.date().isoformat()
    except:
        pass
    
    return datetime.now().date().isoformat()

# ================== MAIN PROCESS ==================
async def process_files(
    folder_path: str,
    output_dir: str,
    session_id: str,
    progress_callback: Optional[Callable] = None
) -> Dict:
    """معالجة ملفات Excel وإنشاء Weekly_Trend"""
    output_filename = f"Weekly_Trend_{session_id}.xlsx"
    output_path = Path(output_dir) / output_filename
    
    file_paths = glob.glob(os.path.join(folder_path, "*.xlsx"))
    
    if not file_paths:
        raise ValueError("No Excel files found in the upload folder")
    
    # حاويات البيانات للفرق السبعة
    frames_by_type = {
        "Inbound": [],
        "Outbound": [],
        "BackOffice": [],
        "Medical": [],
        "Medical_ER": [],
        "Digital_KSA": [],
        "Digital_Egypt": []
    }
    
    files_processed = 0
    total_files = len(file_paths)
    total_rows_count = 0
    
    for idx, file_path in enumerate(file_paths):
        file_name_only = os.path.basename(file_path)
        week_num = extract_week_num(file_name_only)
        
        if progress_callback:
            progress_callback(idx + 1, total_files, file_name_only)
        
        try:
            xls = pd.ExcelFile(file_path, engine="openpyxl")
        except:
            continue
        
        # معالجة كل شيت
        for sheet_name in xls.sheet_names:
            sh_norm = normalize_sheet_name(sheet_name)
            rule = next((r for r in SHEET_RULES if r["name"] == sh_norm), None)
            
            if not rule:
                continue
            
            try:
                df = pd.read_excel(
                    file_path,
                    sheet_name=sheet_name,
                    skiprows=rule["skiprows"],
                    header=0,
                    engine="openpyxl"
                )
                
                # منطق الميديكال (الوقف عند أول سطر فارغ)
                if rule.get("stop_at_gap"):
                    mask = df.isnull().all(axis=1)
                    if mask.any():
                        df = df.iloc[:mask.idxmax()]
                
                # تنظيف أسماء الأعمدة
                df.columns = [
                    clean_col_name(c) if str(c).strip() else f"Unnamed_{i}"
                    for i, c in enumerate(df.columns)
                ]
                df = df.loc[:, ~df.columns.duplicated()].copy()
                
                # حذف أعمدة قديمة
                for c in ["Current_Date", "Week_Num"]:
                    if c in df.columns:
                        df = df.drop(columns=[c])
                
                # فلترة أحدث شهر للديجيتال
                report_date = detect_report_date(file_path, sheet_name)
                
                if rule.get("filter_latest_month") and "Month" in df.columns:
                    df['Month_DT'] = pd.to_datetime(df['Month'], errors='coerce')
                    latest_month = df['Month_DT'].max()
                    if pd.notnull(latest_month):
                        df = df[df['Month_DT'] == latest_month].copy()
                        report_date = latest_month.date().isoformat()
                    df = df.drop(columns=['Month_DT'], errors='ignore')
                
                # قص الأعمدة الزائدة
                df = cut_to_p_productivity(df)
                
                if rule.get("force_cols"):
                    df = df.iloc[:, :rule["force_cols"]]
                
                # إضافة الأعمدة الإدارية
                df.insert(0, "Current_Date", report_date)
                df.insert(1, "Week_Num", week_num)
                
                df = df.dropna(how="all").reset_index(drop=True)
                
                frames_by_type[rule["type"]].append(df)
                total_rows_count += len(df)
                
            except Exception as e:
                print(f"[WARN] Error in sheet '{sheet_name}': {e}")
                continue
        
        files_processed += 1
    
    # تصدير النتائج
    sheets_created = []
    target_order = ["Inbound", "Outbound", "BackOffice", "Medical", "Medical_ER", "Digital_KSA", "Digital_Egypt"]
    
    with pd.ExcelWriter(output_path, engine="xlsxwriter") as writer:
        for k in target_order:
            data_frames = frames_by_type.get(k, [])
            if data_frames:
                out = pd.concat(data_frames, ignore_index=True)
                
                # ترتيب تاريخي
                out["__date"] = pd.to_datetime(out["Current_Date"], errors="coerce")
                out = out.sort_values(["__date", "Week_Num"], na_position="last").drop(columns="__date")
                
                out.to_excel(writer, sheet_name=k, index=False)
                sheets_created.append(k)
            else:
                pd.DataFrame().to_excel(writer, sheet_name=k, index=False)
    
    return {
        "files_processed": files_processed,
        "output_filename": output_filename,
        "sheets_created": sheets_created,
        "total_rows": total_rows_count
    }
