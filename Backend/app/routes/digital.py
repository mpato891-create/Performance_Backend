"""
Digital Marketing Team Routes + Analysis
"""
from fastapi import APIRouter, HTTPException, Query
from typing import Optional, Dict
import pandas as pd
import os
from datetime import datetime

router = APIRouter(prefix="/digital", tags=["Digital Marketing"])

# ==================== CONFIGURATION ====================
UPLOADS_FOLDER = "uploads"

PRODUCTIVITY_WEIGHTS = {
    'Vol_Ach': 0.15,
    'CPL_Ach': 0.35,
    'Leads_Ach': 0.30,
    'Cost_Ratio_Ach': 0.20
}


# ==================== HELPER FUNCTIONS ====================
def get_latest_file() -> str:
    """Get most recent Weekly_Trend_Summary file"""
    files = [f for f in os.listdir(UPLOADS_FOLDER) if f.startswith("Weekly_Trend_Summary")]
    if not files:
        raise HTTPException(status_code=404, detail="No data files found")
    files.sort(reverse=True)
    return os.path.join(UPLOADS_FOLDER, files[0])


def load_digital_data(team_name: str) -> pd.DataFrame:
    """Load Digital team data from latest file"""
    file_path = get_latest_file()
    try:
        df = pd.read_excel(file_path, sheet_name=team_name, engine='openpyxl')
        df.columns = df.columns.str.strip().str.replace(' ', '_')
        return df
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error loading {team_name}: {str(e)}"
        )


def calculate_productivity(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate Productivity based on formula"""
    df = df.copy()
    df['Productivity_Ach'] = 0
    
    for kpi, weight in PRODUCTIVITY_WEIGHTS.items():
        if kpi in df.columns:
            df[kpi] = pd.to_numeric(df[kpi], errors='coerce').fillna(0)
            df['Productivity_Ach'] += df[kpi] * weight
    
    df['Productivity_Ach'] = df['Productivity_Ach'].round(2)
    return df


def assign_classification(df: pd.DataFrame) -> pd.DataFrame:
    """Assign A/B/C classification"""
    def classify(score):
        if pd.isna(score):
            return 'N/A'
        if score >= 90:
            return 'A'
        elif score >= 70:
            return 'B'
        else:
            return 'C'
    
    if 'Productivity_Ach' not in df.columns:
        df = calculate_productivity(df)
    
    df['Classification'] = df['Productivity_Ach'].apply(classify)
    return df


# ==================== API ENDPOINTS ====================
@router.get("/teams")
async def get_available_teams():
    """Get list of available Digital teams"""
    return {
        "teams": ["Digital_KSA", "Digital_Egypt"],
        "description": "Available Digital Marketing teams"
    }


@router.get("/teams/{team_name}/summary")
async def get_team_summary(team_name: str):
    """
    Get performance summary for specific team
    """
    valid_teams = ["Digital_KSA", "Digital_Egypt"]
    if team_name not in valid_teams:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid team. Must be one of: {valid_teams}"
        )
    
    try:
        df = load_digital_data(team_name)
        df = assign_classification(df)
        
        summary = {
            "team_name": team_name,
            "total_records": len(df),
            "avg_productivity": df['Productivity_Ach'].mean().round(2) if 'Productivity_Ach' in df.columns else 0,
            "classification_distribution": df['Classification'].value_counts().to_dict() if 'Classification' in df.columns else {},
            "data_source": get_latest_file(),
            "timestamp": datetime.now().isoformat()
        }
        
        return summary
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/teams/{team_name}/top-performers")
async def get_top_performers(
    team_name: str,
    top_n: int = Query(default=10, le=50)
):
    """Get top N performers by productivity"""
    try:
        df = load_digital_data(team_name)
        df = calculate_productivity(df)
        df = assign_classification(df)
        
        top = df.nlargest(top_n, 'Productivity_Ach')
        
        cols = ['Agent_Name', 'HR_Code', 'Productivity_Ach', 'Classification']
        cols = [c for c in cols if c in top.columns]
        
        return {
            "team": team_name,
            "top_count": top_n,
            "performers": top[cols].to_dict(orient='records')
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
