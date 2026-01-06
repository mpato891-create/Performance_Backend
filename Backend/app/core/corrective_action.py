"""
Corrective Action Analysis Module
تحليل Weekly Trend مع توليد Reasons ذكية بناءً على KPIs
"""

import pandas as pd
import numpy as np
import warnings
import re
from pathlib import Path
from typing import Dict, List, Any

warnings.filterwarnings("ignore")


# ==================== تعريف الثوابت ====================

CLASSIFICATION_MAP = {
    "Extra Reward": "A",
    "Development": "B",
    "Feedback": "C",
    "A": "A",
    "B": "B",
    "C": "C"
}

DECISION_RANK = {"C": 1, "B": 2, "A": 3}

# ✅ القائمة الكاملة للفرق السبعة
SHEETS = [
    "Inbound", 
    "Outbound", 
    "BackOffice", 
    "Medical", 
    "Medical_ER",
    "Digital_KSA",
    "Digital_Egypt"
]

# ✅ تحديد الـ KPIs لكل فريق (مع Sub-KPIs)
KPI_MAPPING = {
    "Inbound": {
        "main": "Productivity_Ach",
        "sub": ["Quality_Score_Ach", "C.R_Booking_Ach", "C.R_Confirmed_Ach", "Performance_Ach"]
    },
    "Outbound": {
        "main": "Productivity_Ach",
        "sub": ["Quality_Score_Ach", "C.R_Booking_Ach", "C.R_Confirmed_Ach", "Performance_Ach"]
    },
    "BackOffice": {
        "main": "Productivity_Ach",
        "sub": ["Quality_Score_Ach", "FRT_Ach", "C.R_Booking_Ach", "C.R_Confirmed_Ach"]
    },
    "Medical": {
        "main": "Productivity_Ach",
        "sub": ["Qualitative_Ach", "Quantitative_Ach", "C.R_Ach", "Leads_Ach"]
    },
    "Medical_ER": {
        "main": "Productivity_Ach",
        "sub": ["Qualitative_Ach", "Quantitative_Ach", "C.R_Ach", "Leads_Ach"]
    },
    "Digital_KSA": {
        "main": "Productivity",
        "sub": ["Qualitative", "Quantitative", "CR_Ach", "CPL_Ach"]
    },
    "Digital_Egypt": {
        "main": "Productivity",
        "sub": ["Qualitative", "Quantitative", "CR_Ach", "CPL_Ach"]
    }
}

# ✅ تحديد الـ Targets (White) لكل KPI
KPI_TARGETS = {
    "Inbound": {
        "Quality_Score_Ach": 0.90,
        "C.R_Booking_Ach": 0.85,
        "C.R_Confirmed_Ach": 0.80,
        "Performance_Ach": 0.90,
        "Productivity_Ach": 0.85
    },
    "Outbound": {
        "Quality_Score_Ach": 0.90,
        "C.R_Booking_Ach": 0.85,
        "C.R_Confirmed_Ach": 0.80,
        "Performance_Ach": 0.90,
        "Productivity_Ach": 0.85
    },
    "BackOffice": {
        "Quality_Score_Ach": 0.90,
        "FRT_Ach": 0.85,
        "C.R_Booking_Ach": 0.85,
        "C.R_Confirmed_Ach": 0.80,
        "Productivity_Ach": 0.85
    },
    "Medical": {
        "Qualitative_Ach": 0.90,
        "Quantitative_Ach": 0.85,
        "C.R_Ach": 0.80,
        "Leads_Ach": 0.75,
        "Productivity_Ach": 0.85
    },
    "Medical_ER": {
        "Qualitative_Ach": 0.90,
        "Quantitative_Ach": 0.85,
        "Leads_Ach": 0.75,
        "Productivity_Ach": 0.85
    },
    "Digital_KSA": {
        "Qualitative": 0.90,
        "Quantitative": 0.85,
        "CR_Ach": 0.80,
        "CPL_Ach": 0.75,
        "Productivity": 0.85
    },
    "Digital_Egypt": {
        "Qualitative": 0.90,
        "Quantitative": 0.85,
        "CR_Ach": 0.80,
        "CPL_Ach": 0.75,
        "Productivity": 0.85
    }
}


# ==================== دوال مساعدة ====================

def get_productivity_value(row: pd.Series, sheet: str) -> float:
    """
    استخراج قيمة الإنتاجية حسب نوع الفريق
    
    Args:
        row: صف البيانات
        sheet: اسم الفريق
    
    Returns:
        float: قيمة الإنتاجية
    """
    if sheet in ["Inbound", "Outbound", "BackOffice", "Medical", "Medical_ER"]:
        # كول سنتر + مديكال → Productivity_Ach
        for col in ["Productivity_Ach", "ProductivityAch"]:
            if col in row.index:
                val = row.get(col)
                if val is not None and val != 0:
                    return float(val)
        return 0.0
    else:
        # ديجيتال → Productivity
        for col in ["Productivity", "Productivity_Ach", "ProductivityAch"]:
            if col in row.index:
                val = row.get(col)
                if val is not None and val != 0:
                    return float(val)
        return 0.0


# ==================== دالة توليد الأسباب ====================

def generate_reason(curr_row: pd.Series, prev_row: pd.Series, sheet_name: str, change_dir: str) -> str:
    """
    توليد سبب التغيير بناءً على مقارنة الـ KPIs مع الـ Targets

    Args:
        curr_row: بيانات الموظف في الأسبوع الحالي
        prev_row: بيانات الموظف في الأسبوع السابق
        sheet_name: اسم الفريق
        change_dir: اتجاه التغيير (up/down/same/new)

    Returns:
        str: سبب التغيير المفصّل
    """
    if change_dir == "new":
        return "New Agent - No previous performance data"

    if change_dir == "same":
        return "Performance maintained at same level"

    # الحصول على KPIs الخاصة بالفريق
    kpi_config = KPI_MAPPING.get(sheet_name, {})
    main_kpi = kpi_config.get("main", "Productivity_Ach")
    sub_kpis = kpi_config.get("sub", [])
    
    # الحصول على الـ Targets
    targets = KPI_TARGETS.get(sheet_name, {})

    # ✅ المنطق الجديد: حسب اتجاه التغيير
    below_target_kpis = []
    significant_changes = []
    improvements = []

    for kpi in sub_kpis:
        try:
            curr_val = float(curr_row.get(kpi, 0) or 0)
            prev_val = float(prev_row.get(kpi, 0) or 0) if not prev_row.empty else 0
            diff = curr_val - prev_val
            target = targets.get(kpi)
            
            # تنظيف اسم الـ KPI
            kpi_name = kpi.replace("_Ach", "").replace("Ach", "").replace(".", " ").replace("_", " ").strip()

            # ✅ إذا UP → نشوف التحسن
            if change_dir == "up":
                # 1️⃣ أولاً: التحسن الكبير (> 5%)
                if diff >= 0.05:
                    improvements.append({
                        'name': kpi_name,
                        'diff': diff,
                        'prev': prev_val,
                        'curr': curr_val,
                        'type': 'improvement'
                    })
                # 2️⃣ ثانياً: وصول للـ Target
                elif target and prev_val < target <= curr_val:
                    improvements.append({
                        'name': kpi_name,
                        'diff': diff,
                        'prev': prev_val,
                        'curr': curr_val,
                        'type': 'reached_target'
                    })
            
            # ✅ إذا DOWN → نشوف التراجع
            elif change_dir == "down":
                # 1️⃣ أولاً: تحت الـ Target
                if target and curr_val < target:
                    gap = target - curr_val
                    below_target_kpis.append({
                        'name': kpi_name,
                        'curr': curr_val,
                        'target': target,
                        'gap': gap,
                        'type': 'below_target'
                    })
                # 2️⃣ ثانياً: تراجع كبير (> 5%)
                elif diff <= -0.05:
                    significant_changes.append({
                        'name': kpi_name,
                        'diff': diff,
                        'prev': prev_val,
                        'curr': curr_val,
                        'type': 'decline'
                    })

        except (ValueError, TypeError, AttributeError):
            continue

    # ✅ بناء الرسالة النهائية
    
    # 🟢 سيناريو UP: التحسن
    if change_dir == "up" and improvements:
        improvements.sort(key=lambda x: abs(x['diff']), reverse=True)
        
        parts = []
        for imp in improvements[:3]:
            if imp['type'] == 'reached_target':
                parts.append(f"{imp['name']} reached target ({imp['curr']:.0%})")
            else:
                parts.append(f"{imp['name']} ↑ {abs(imp['diff']):.1%}")
        
        return " | ".join(parts)
    
    # 🔴 سيناريو DOWN: التراجع
    elif change_dir == "down":
        # 1️⃣ أولوية: تحت الـ Target
        if below_target_kpis:
            below_target_kpis.sort(key=lambda x: x['gap'], reverse=True)
            
            parts = []
            for kpi in below_target_kpis[:3]:
                parts.append(f"{kpi['name']} below target ({kpi['curr']:.0%} vs {kpi['target']:.0%})")
            
            return " | ".join(parts)
        
        # 2️⃣ ثانوي: تراجع كبير
        elif significant_changes:
            significant_changes.sort(key=lambda x: abs(x['diff']), reverse=True)
            
            parts = []
            for change in significant_changes[:3]:
                parts.append(f"{change['name']} ↓ {abs(change['diff']):.1%}")
            
            return " | ".join(parts)
    
    # سيناريو عام: fallback
    try:
        curr_prod = float(curr_row.get(main_kpi, 0) or 0)
        prev_prod = float(prev_row.get(main_kpi, 0) or 0) if not prev_row.empty else 0
        prod_diff = curr_prod - prev_prod
        main_target = targets.get(main_kpi, 0.85)
        
        # إذا الـ Main KPI تحت الـ Target
        if curr_prod < main_target and curr_prod > 0:
            main_name = main_kpi.replace("_Ach", "").replace("Ach", "").replace("_", " ").strip()
            return f"{main_name} below target ({curr_prod:.0%} vs {main_target:.0%})"
        
        # إذا فيه تغيير بسيط في الـ Main KPI
        elif abs(prod_diff) >= 0.01:
            direction = "↑" if prod_diff > 0 else "↓"
            main_name = main_kpi.replace("_Ach", "").replace("Ach", "").replace("_", " ").strip()
            return f"{main_name} {direction} {abs(prod_diff):.1%}"
        
        # 🔥 Executive Level Insight
        else:
            if change_dir == "down":
                return "Decision downgraded despite stable KPIs – possible workload or behavioral factors"
            elif change_dir == "up":
                return "Decision upgraded – consistent performance meeting expectations"
            else:
                return "Performance maintained at same level"
    
    except (ValueError, TypeError, AttributeError):
        return "Overall performance improved" if change_dir == "up" else "Performance declined"


# ==================== الدالة الرئيسية ====================

async def analyze_weekly_trend(
    input_file_path: str, 
    output_dir: str, 
    session_id: str
) -> Dict[str, Any]:
    """
    تحليل Weekly Trend وإنشاء تقرير Summary مع Reasons ذكية

    Args:
        input_file_path: مسار ملف Weekly_Trend الأصلي
        output_dir: مجلد حفظ الملف الناتج
        session_id: معرف الجلسة لتسمية الملف

    Returns:
        Dict: معلومات عن التحليل (اسم الملف، إحصائيات، إلخ)
    """
    print(f"📊 Starting analysis for: {input_file_path}")

    xlsx = pd.ExcelFile(input_file_path)

    # ✅ تسمية الملف الناتج
    output_path = Path(output_dir) / f"Weekly_Trend_Summary_{session_id}.xlsx"

    details_all = []
    summary_all = []
    change_stats = {"up": 0, "down": 0, "new": 0, "same": 0}

    for sheet in SHEETS:
        if sheet not in xlsx.sheet_names:
            print(f"⚠️ Sheet '{sheet}' not found, skipping...")
            continue

        try:
            df = pd.read_excel(input_file_path, sheet_name=sheet)

            if df.empty:
                print(f"⚠️ Sheet '{sheet}' is empty, skipping...")
                continue

            # توحيد منطق القرار للديجيتال
            if sheet.startswith("Digital") and "Classification" in df.columns:
                df["Decision"] = df["Classification"]

            if "Decision" not in df.columns:
                print(f"⚠️ Sheet '{sheet}' has no Decision column, skipping...")
                continue

            # تطبيع القرارات
            df["Decision"] = df["Decision"].apply(
                lambda x: CLASSIFICATION_MAP.get(str(x).strip(), "C")
            )

            # البحث عن الأعمدة الحيوية
            week_col = next((c for c in ["WeekNum", "Week_Num", "Week"] if c in df.columns), None)
            hr_col = next((c for c in ["HRCode", "HR_Code", "Code"] if c in df.columns), None)
            agent_col = next((c for c in ["AgentName", "Agent_Name", "Agent Name", "Name"] if c in df.columns), None)

            if not all([week_col, hr_col]):
                print(f"⚠️ Sheet '{sheet}' missing required columns, skipping...")
                continue

            # استخراج أرقام الأسابيع
            df["W_Int"] = df[week_col].apply(
                lambda x: int(re.search(r"(\d+)", str(x)).group(1))
                if re.search(r"(\d+)", str(x)) else 0
            )

            uweeks = sorted(df["W_Int"].unique(), reverse=True)

            if not uweeks:
                print(f"⚠️ Sheet '{sheet}' has no valid weeks, skipping...")
                continue

            curr_w = uweeks[0]
            prev_w = uweeks[1] if len(uweeks) > 1 else None

            df_curr = df[df["W_Int"] == curr_w].copy()
            df_prev = df[df["W_Int"] == prev_w].copy() if prev_w else pd.DataFrame()

            res_list = []

            for hr in df_curr[hr_col].unique():
                curr_rows = df_curr[df_curr[hr_col] == hr]
                if curr_rows.empty:
                    continue

                curr_row = curr_rows.iloc[-1]
                prev_rows = df_prev[df_prev[hr_col] == hr] if not df_prev.empty else pd.DataFrame()
                prev_row = prev_rows.iloc[-1] if not prev_rows.empty else pd.Series()

                p_dec = prev_row.get("Decision") if not prev_rows.empty else None
                c_dec = curr_row["Decision"]

                # تحديد اتجاه التغيير
                change_dir = "same"
                if not p_dec:
                    change_dir = "new"
                elif DECISION_RANK.get(c_dec, 0) > DECISION_RANK.get(p_dec, 0):
                    change_dir = "up"
                elif DECISION_RANK.get(c_dec, 0) < DECISION_RANK.get(p_dec, 0):
                    change_dir = "down"

                # ✅ توليد Reason الذكي (Target-Based مع UP/DOWN)
                reason = generate_reason(curr_row, prev_row, sheet, change_dir)

                # ✅ استخراج الإنتاجية بطريقة ذكية
                prev_productivity = get_productivity_value(prev_row, sheet) if not prev_rows.empty else 0.0
                curr_productivity = get_productivity_value(curr_row, sheet)

                res_list.append({
                    "Sheet": sheet,
                    "WeekNum": "W" + str(curr_w),
                    "HR_Code": hr,
                    "Agent_Name": curr_row.get(agent_col, "Unknown"),
                    "Project": curr_row.get("Project", sheet),
                    "PrevDecision": p_dec,
                    "Decision": c_dec,
                    "ChangeDir": change_dir,
                    "Reason": reason,
                    "Prev_Productivity_Ach": prev_productivity,
                    "Productivity_Ach": curr_productivity
                })

                change_stats[change_dir] += 1

            if res_list:
                res_df = pd.DataFrame(res_list)
                details_all.append(res_df)
                summary_all.append(
                    res_df.groupby(["Sheet", "WeekNum", "ChangeDir"]).size().reset_index(name="Count")
                )

                print(f"✅ Processed {len(res_list)} records from '{sheet}'")

        except Exception as e:
            print(f"❌ Error processing {sheet}: {str(e)}")
            import traceback
            traceback.print_exc()
            continue

    # ==================== حفظ الملف النهائي ====================

    print(f"💾 Saving results to: {output_path}")

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        # نسخ الشيتات الأصلية
        for s in xlsx.sheet_names:
            try:
                pd.read_excel(input_file_path, sheet_name=s).to_excel(
                    writer, sheet_name=s, index=False
                )
            except Exception as e:
                print(f"⚠️ Could not copy sheet '{s}': {str(e)}")

        # ✅ شيتات التحليل - مع underscore
        if summary_all:
            pd.concat(summary_all, ignore_index=True).to_excel(
                writer, sheet_name="Decisions_Summary", index=False
            )
            print("✅ Created 'Decisions_Summary' sheet")

        if details_all:
            pd.concat(details_all, ignore_index=True).to_excel(
                writer, sheet_name="Decisions_Details", index=False
            )
            print("✅ Created 'Decisions_Details' sheet")

    print(f"🎉 Analysis completed successfully!")

    return {
        "output_filename": output_path.name,
        "change_stats": change_stats,
        "summary_sheets": len(summary_all),
        "details_count": sum(len(x) for x in details_all)
    }
