from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pathlib import Path
import pandas as pd
import numpy as np
import re
from typing import Optional, Dict
from datetime import datetime

from app.config import settings
from app.models.responses import AnalysisResponse

router = APIRouter()


# ==================== RUN ANALYSIS ====================

@router.post("/run", response_model=AnalysisResponse)
async def run_analysis(weekly_trend_filename: str):
    """
    تشغيل تحليل Corrective Actions على ملف Weekly_Trend
    """
    from app.core.corrective_action import analyze_weekly_trend
    
    input_file = settings.OUTPUT_DIR / weekly_trend_filename
    
    if not input_file.exists():
        raise HTTPException(
            status_code=404,
            detail=f"File not found: {weekly_trend_filename}"
        )
    
    try:
        session_id = (
            weekly_trend_filename.replace("Weekly_Trend_", "").replace(".xlsx", "")
        )
        
        result = await analyze_weekly_trend(
            input_file_path=str(input_file),
            output_dir=str(settings.OUTPUT_DIR),
            session_id=session_id
        )
        
        return AnalysisResponse(
            success=True,
            message="Analysis completed successfully",
            output_file=f"/outputs/{result['output_filename']}",
            summary={"sheets_analyzed": result["summary_sheets"]},
            details_count=result["details_count"],
            change_stats=result["change_stats"]
        )
    
    except Exception as e:
        print(f"❌ Analysis error: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Analysis failed: {str(e)}"
        )


# ==================== LIST FILES ====================

@router.get("/files")
async def list_output_files():
    """
    عرض قائمة بكل ملفات المخرجات
    """
    files = []
    for file_path in settings.OUTPUT_DIR.glob("*.xlsx"):
        stat = file_path.stat()
        file_type = (
            "Summary"
            if "Summary" in file_path.name
            else "Weekly_Trend"
        )
        
        files.append({
            "filename": file_path.name,
            "size": stat.st_size,
            "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
            "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "type": file_type
        })
    
    return {
        "files": sorted(files, key=lambda x: x["created"], reverse=True),
        "total": len(files)
    }


# ==================== DASHBOARD STATS ====================

@router.get("/stats")
async def get_dashboard_stats():
    """إحصائيات الداشبورد العامة بناءً على أحدث تقرير"""
    try:
        output_dir = settings.OUTPUT_DIR
        all_files = list(output_dir.glob("*.xlsx"))
        
        trend_files = [
            f for f in all_files 
            if f.name.startswith("Weekly_Trend_") and "Summary" not in f.name
        ]
        summary_files = [f for f in all_files if "Summary" in f.name]
        
        change_stats = {"up": 0, "down": 0, "new": 0, "same": 0}
        total_agents = 0
        performance_trend = 0
        last_update_ts = None
        
        if summary_files:
            latest_summary_file = max(summary_files, key=lambda x: x.stat().st_mtime)
            last_update_ts = latest_summary_file.stat().st_mtime
            
            try:
                df_summary = pd.read_excel(
                    latest_summary_file,
                    sheet_name="Decisions_Summary"
                )
                df_details = pd.read_excel(
                    latest_summary_file,
                    sheet_name="Decisions_Details"
                )
                
                # حساب التغييرات
                for _, row in df_summary.iterrows():
                    cdir = str(row.get("ChangeDir", "")).lower().strip()
                    count = int(row.get("Count", 0) or 0)
                    if cdir in change_stats:
                        change_stats[cdir] += count
                
                # عدد الموظفين
                if "HR_Code" in df_details.columns:
                    total_agents = int(df_details["HR_Code"].nunique())
                
                # اتجاه الأداء
                total_changes = change_stats["up"] + change_stats["down"]
                if total_changes > 0:
                    performance_trend = int(
                        round((change_stats["up"] / total_changes) * 100)
                    )
            
            except Exception as e:
                print(f"⚠️ Error processing summary file: {e}")
        
        return {
            "total_files_processed": int(len(trend_files)),
            "pending_analysis": int(max(len(trend_files) - len(summary_files), 0)),
            "performance_trend": f"+{performance_trend}%" if performance_trend > 0 else f"{performance_trend}%",
            "active_agents": int(total_agents),
            "change_stats": {
                "up": int(change_stats["up"]),
                "down": int(change_stats["down"]),
                "new": int(change_stats["new"]),
                "same": int(change_stats["same"])
            },
            "last_update": float(last_update_ts) if last_update_ts else None
        }
    
    except Exception as e:
        print(f"❌ Stats error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== CLASSIFICATION BREAKDOWN ====================

@router.get("/classification-breakdown")
async def get_classification_breakdown(weekly_trend_filename: Optional[str] = None):
    """
    توزيع التصنيفات الكامل (يدعم الكول سنتر والديجيتال)
    """
    try:
        output_dir = settings.OUTPUT_DIR
        
        trend_files = [
            f for f in output_dir.glob("*.xlsx")
            if f.name.startswith("Weekly_Trend_") and "Summary" not in f.name
        ]
        
        if not trend_files:
            return {
                "total_agents": 0,
                "by_team": {},
                "overall": {
                    "current": {"A": 0, "B": 0, "C": 0},
                    "previous": {"A": 0, "B": 0, "C": 0},
                    "change": {"A": 0, "B": 0, "C": 0}
                }
            }
        
        # اختيار الملف
        if weekly_trend_filename:
            latest_trend = output_dir / weekly_trend_filename
            if not latest_trend.exists():
                raise HTTPException(
                    status_code=404,
                    detail="Weekly_Trend file not found"
                )
        else:
            latest_trend = max(trend_files, key=lambda x: x.stat().st_mtime)
        
        last_update_ts = latest_trend.stat().st_mtime
        xlsx = pd.ExcelFile(latest_trend)
        
        print(f"📊 Processing file: {latest_trend.name}")
        print(f"📋 Available sheets: {xlsx.sheet_names}")
        
        teams = [
            "Inbound", "Outbound", "BackOffice",
            "Medical", "Medical_ER", "MedicalER",
            "Digital_KSA", "DigitalKSA",
            "Digital_Egypt", "DigitalEgypt"
        ]
        
        by_team = {}
        overall_current = {"A": 0, "B": 0, "C": 0}
        overall_previous = {"A": 0, "B": 0, "C": 0}
        total_agents = 0
        
        for sheet in teams:
            if sheet not in xlsx.sheet_names:
                continue
            
            try:
                print(f"\n🔍 Processing sheet: {sheet}")
                df = pd.read_excel(latest_trend, sheet_name=sheet)
                df.columns = [str(c).strip() for c in df.columns]
                print(f"   ✅ Loaded {len(df)} rows")
                
                if df.empty:
                    print(f"   ⚠️ Sheet is empty")
                    continue
                
                is_digital_team = "digital" in sheet.lower()
                
                if is_digital_team:
                    print(f"   🎯 Digital team detected")
                    
                    prod_col = None
                    for col_name in ["Productivity_Ach", "ProductivityAch", "Productivity"]:
                        if col_name in df.columns:
                            prod_col = col_name
                            break
                    
                    if not prod_col:
                        print(f"   ❌ No productivity column found")
                        continue
                    
                    print(f"   ✅ Using productivity column: {prod_col}")
                    
                    def classify_digital(p):
                        if pd.isna(p):
                            return "C"
                        try:
                            val = float(p)
                            normalized = val if val <= 1 else val / 100
                            
                            if normalized >= 0.90:
                                return "A"
                            elif normalized >= 0.70:
                                return "B"
                            else:
                                return "C"
                        except:
                            return "C"
                    
                    df["Decision"] = df[prod_col].apply(classify_digital)
                    decision_col = "Decision"
                    print(f"   ✅ Classifications: A={int((df['Decision']=='A').sum())}, B={int((df['Decision']=='B').sum())}, C={int((df['Decision']=='C').sum())}")
                
                else:
                    print(f"   🎯 Call Center/Medical team")
                    decision_col = next(
                        (c for c in ["Decision", "Classification"] if c in df.columns),
                        None
                    )
                    
                    if not decision_col:
                        print(f"   ❌ No Decision column")
                        continue
                    
                    CLASSIFICATION_MAP = {
                        "Extra Reward": "A",
                        "Development": "B",
                        "Feedback": "C",
                        "A": "A", "B": "B", "C": "C"
                    }
                    
                    df[decision_col] = df[decision_col].apply(
                        lambda x: CLASSIFICATION_MAP.get(str(x).strip(), "C")
                    )
                
                week_col = next(
                    (c for c in ["Week_Num", "WeekNum", "Week"] if c in df.columns),
                    None
                )
                
                hr_col = next(
                    (c for c in ["HR_Code", "Code", "HRCode"] if c in df.columns),
                    None
                )
                
                if not all([decision_col, week_col, hr_col]):
                    print(f"   ❌ Missing required columns")
                    continue
                
                def extract_week_number(w):
                    if pd.isna(w):
                        return 0
                    m = re.search(r"(\d+)", str(w))
                    return int(m.group(1)) if m else 0
                
                df["WInt"] = df[week_col].apply(extract_week_number)
                
                unique_weeks = sorted(df["WInt"].unique(), reverse=True)
                if not unique_weeks or unique_weeks[0] == 0:
                    print(f"   ❌ No valid weeks")
                    continue
                
                curr_week = unique_weeks[0]
                prev_week = unique_weeks[1] if len(unique_weeks) > 1 else None
                
                curr_agents = df[df["WInt"] == curr_week]
                prev_agents = df[df["WInt"] == prev_week] if prev_week else pd.DataFrame()
                
                team_curr = {
                    "A": int((curr_agents[decision_col] == "A").sum()),
                    "B": int((curr_agents[decision_col] == "B").sum()),
                    "C": int((curr_agents[decision_col] == "C").sum())
                }
                
                if not prev_agents.empty:
                    team_prev = {
                        "A": int((prev_agents[decision_col] == "A").sum()),
                        "B": int((prev_agents[decision_col] == "B").sum()),
                        "C": int((prev_agents[decision_col] == "C").sum())
                    }
                else:
                    team_prev = {"A": 0, "B": 0, "C": 0}
                
                print(f"   📊 Current: {team_curr}, Previous: {team_prev}")
                
                for k in "ABC":
                    overall_current[k] += team_curr[k]
                    overall_previous[k] += team_prev[k]
                
                normalized_name = sheet
                if sheet == "MedicalER":
                    normalized_name = "Medical_ER"
                elif sheet == "DigitalKSA":
                    normalized_name = "Digital_KSA"
                elif sheet == "DigitalEgypt":
                    normalized_name = "Digital_Egypt"
                
                by_team[normalized_name] = {
                    "current": team_curr,
                    "previous": team_prev,
                    "change": {k: team_curr[k] - team_prev[k] for k in "ABC"},
                    "total": sum(team_curr.values())
                }
                
                total_agents += sum(team_curr.values())
            
            except Exception as e:
                print(f"   ❌ Error: {str(e)}")
                import traceback
                traceback.print_exc()
                continue
        
        print(f"\n✅ Total: {total_agents} agents, {len(by_team)} teams")
        
        return {
            "total_agents": int(total_agents),
            "by_team": by_team,
            "overall": {
                "current": {k: int(v) for k, v in overall_current.items()},
                "previous": {k: int(v) for k, v in overall_previous.items()},
                "change": {
                    k: int(overall_current[k] - overall_previous[k])
                    for k in "ABC"
                }
            },
            "last_update": float(last_update_ts) if last_update_ts else None,
            "file_used": str(latest_trend.name)
        }
    
    except Exception as e:
        print(f"❌ Classification breakdown error: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


# ==================== READ ANALYSIS FILE ====================

@router.get("/read/{filename}")
async def read_analysis_file(filename: str):
    """
    قراءة محتوى ملف الـ Summary الناتج
    """
    file_path = settings.OUTPUT_DIR / filename
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    try:
        summary_df = pd.read_excel(file_path, sheet_name="Decisions_Summary")
        details_df = pd.read_excel(file_path, sheet_name="Decisions_Details")
        
        summary_df = summary_df.where(pd.notnull(summary_df), None)
        details_df = details_df.where(pd.notnull(details_df), None)
        
        change_stats = {"up": 0, "down": 0, "new": 0, "same": 0}
        
        if "ChangeDir" in summary_df.columns and "Count" in summary_df.columns:
            for _, row in summary_df.iterrows():
                cdir = str(row.get("ChangeDir", "")).lower()
                if cdir in change_stats:
                    change_stats[cdir] += int(row.get("Count", 0) or 0)
        
        # Top Issues
        top_issues = {}
        for _, row in details_df.iterrows():
            reason = str(row.get("Reason", ""))
            sheet = str(row.get("Sheet", "Unknown"))
            
            if any(keyword in reason for keyword in ["Raised", "Dropped", "Stayed"]):
                kpi = reason.split()[0] if reason else "Unknown"
                key = f"{kpi}|{sheet}"
                
                if key not in top_issues:
                    top_issues[key] = {
                        "kpi": kpi,
                        "sheet": sheet,
                        "count": 0,
                        "impact": "Low"
                    }
                
                top_issues[key]["count"] += 1
        
        sorted_issues = sorted(
            top_issues.values(),
            key=lambda x: x["count"],
            reverse=True
        )
        
        for issue in sorted_issues:
            if issue["count"] >= 10:
                issue["impact"] = "High"
            elif issue["count"] >= 5:
                issue["impact"] = "Medium"
            else:
                issue["impact"] = "Low"
        
        return {
            "summary": summary_df.to_dict(orient="records"),
            "details": details_df.to_dict(orient="records"),
            "top_issues": sorted_issues[:10],
            "stats": {
                "total_changes": len(details_df),
                "sheets": sorted(
                    details_df["Sheet"].unique().tolist()
                ) if "Sheet" in details_df.columns else [],
                "weeks": sorted(
                    details_df["WeekNum"].unique().tolist()
                ) if "WeekNum" in details_df.columns else [],
                "change_stats": change_stats
            }
        }
    
    except Exception as e:
        print(f"❌ Error reading analysis file: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


# ==================== DOWNLOAD FILE ====================

@router.get("/download/{filename}")
async def download_analysis(filename: str):
    """
    تحميل ملف التحليل من مجلد المخرجات
    """
    file_path = settings.OUTPUT_DIR / filename
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheet.sheet"
    )


# ==================== DELETE FILE ====================

@router.delete("/delete/{filename}")
async def delete_output_file(filename: str):
    """
    حذف ملف من مخرجات التحليل
    """
    file_path = settings.OUTPUT_DIR / filename
    
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    
    try:
        file_path.unlink()
        return {
            "success": True,
            "message": f"Deleted {filename}",
            "deleted_at": datetime.now().isoformat()
        }
    
    except Exception as e:
        print(f"❌ Error deleting file: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete file: {str(e)}"
        )
