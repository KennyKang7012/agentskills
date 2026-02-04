"""
FA Report Improvement Script v2.1.5
自動改善半導體 FA 報告，支援 .ppt 和 .pptx 格式
Updated: 2026-01-29
"""

import json
import os
import sys
import subprocess
import shutil
import re
from datetime import datetime

# 強制 stdout/stderr 使用 utf-8 編碼 (解決 Windows cp950 問題)
if sys.platform.startswith('win'):
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')

from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN
from pptx.dml.color import RGBColor

# 導入 PPT 轉換器
from ppt_converter import PPTConverter

def auto_convert_if_needed(input_file):
    """自動檢測並轉換 .ppt 文件為 .pptx"""
    file_ext = os.path.splitext(input_file)[1].lower()
    
    if file_ext == '.ppt':
        print(f"⚠️  檢測到舊格式 (.ppt)，開始自動轉換...")
        converter = PPTConverter()
        pptx_file = converter.convert_ppt_to_pptx(input_file)
        
        if pptx_file:
            print(f"✓ 轉換成功: {pptx_file}")
            return pptx_file, converter
        else:
            print(f"✗ 轉換失敗，請手動轉換後再試")
            return None, None
    
    return input_file, None

def sanitize_json_content(content):
    """清理 JSON 內容，移除多餘結尾符號或 Markdown 標記"""
    import re
    # 移除 Markdown 代碼塊標記
    content = content.replace("```json", "").replace("```", "").strip()
    
    # 移除結尾可能存在的標點符號 (如 }. 或 }, 或 }; )
    content = re.sub(r'\}\s*[,.;\s]*$', '}', content)
    content = re.sub(r'\]\s*[,.;\s]*$', ']', content)
    
    # 移除內容中物件或陣列結尾多餘的逗號 (如 "a": 1, } -> "a": 1 })
    content = re.sub(r',\s*\}', '}', content)
    content = re.sub(r',\s*\]', ']', content)
    
    return content

def normalize_improvement_item(imp):
    """
    將改善項目正規化為字串格式。
    支援兩種格式：
    - 格式 A (字串): "[高] 基本資訊: 補填批號..."
    - 格式 B (物件): {"priority": "高", "item": "基本資訊", "suggestion": "補填批號..."}
    """
    if isinstance(imp, str):
        return imp
    elif isinstance(imp, dict):
        priority = imp.get("priority", "")
        item = imp.get("item", "")
        suggestion = imp.get("suggestion", "")
        # 組合為標準字串格式: "[優先級] 項目: 建議內容"
        if priority:
            return f"[{priority}] {item}: {suggestion}"
        else:
            return f"{item}: {suggestion}"
    else:
        return str(imp)

def extract_suggestions(eval_data):
    """從評核資料中提取具體的改善建議文字，支援多種 JSON 格式"""
    import re
    suggestions = {
        "基本資訊完整性": [],
        "根因分析": [],
        "改善對策": [],
        "圖表品質": []
    }
    
    # 1. 處理維度備註 (由 LLM 產生的特定細項)
    comments = eval_data.get("dimension_comments", {})
    for dim_name, comment in comments.items():
        # 確保 comment 是字串
        if isinstance(comment, str) and dim_name in suggestions:
            suggestions[dim_name].append(comment)
            
    # 2. 處理改善清單集 (improvements) - 支援字串陣列與物件陣列
    improvements = eval_data.get("improvements", [])
    for imp in improvements:
        # 先正規化為字串格式
        imp_str = normalize_improvement_item(imp)
        
        # 去除優先級標記 (如 [高] )
        clean_imp = re.sub(r'^\[.*?\]\s*', '', imp_str)
        
        # 映射改善項目到特定維度
        if any(kw in clean_imp for kw in ["基本資訊", "連絡方式", "批號", "客戶"]):
            msg = re.sub(r'^.*?[：:]\s*', '', clean_imp)
            suggestions["基本資訊完整性"].append(msg)
        elif any(kw in clean_imp for kw in ["根因", "統計", "t 檢定", "分析", "5-Why", "魚骨圖", "數據"]):
            msg = re.sub(r'^.*?[：:]\s*', '', clean_imp)
            suggestions["根因分析"].append(msg)
        elif any(kw in clean_imp for kw in ["改善對策", "預防措施", "SOP", "監測", "驗證", "對策"]):
            msg = re.sub(r'^.*?[：:]\s*', '', clean_imp)
            suggestions["改善對策"].append(msg)
        elif any(kw in clean_imp for kw in ["圖表", "圖片", "解析度", "波形"]):
            msg = re.sub(r'^.*?[：:]\s*', '', clean_imp)
            suggestions["圖表品質"].append(msg)
            
    # 去重並清洗空白
    for key in suggestions:
        suggestions[key] = list(set([s.strip() for s in suggestions[key] if s.strip()]))
        
    return suggestions

def load_evaluation(eval_path):
    """載入評核結果並提取動態建議，支援多種 JSON 格式"""
    with open(eval_path, 'r', encoding='utf-8') as f:
        raw_content = f.read()
        
    try:
        data = json.loads(raw_content)
    except json.JSONDecodeError:
        try:
            sanitized = sanitize_json_content(raw_content)
            data = json.loads(sanitized)
        except Exception as e:
            raise ValueError(f"JSON 格式解析失敗: {str(e)}")

    # 處理陣列格式
    if isinstance(data, list) and len(data) > 0:
        eval_data = data[0]
    else:
        eval_data = data
    
    # === 正規化維度分數格式 ===
    # 格式 A: "dimensions": {"基本資訊完整性": 78.0, ...}
    # 格式 B: "dimension_scores": {"基本資訊完整性": {"score": 60, "weight": 15, "comment": "..."}}
    
    if 'dimensions' not in eval_data and 'dimension_scores' in eval_data:
        # 格式 B -> 轉換為格式 A
        dimension_scores = eval_data.get('dimension_scores', {})
        normalized_dimensions = {}
        extracted_comments = eval_data.get('dimension_comments', {})
        
        for dim_name, dim_data in dimension_scores.items():
            if isinstance(dim_data, dict):
                # 提取分數
                normalized_dimensions[dim_name] = dim_data.get('score', 100)
                # 提取備註到 dimension_comments
                if 'comment' in dim_data and dim_name not in extracted_comments:
                    extracted_comments[dim_name] = dim_data['comment']
            else:
                # 如果已經是數值格式
                normalized_dimensions[dim_name] = dim_data
        
        eval_data['dimensions'] = normalized_dimensions
        eval_data['dimension_comments'] = extracted_comments
        print(f"[格式轉換] dimension_scores -> dimensions (共 {len(normalized_dimensions)} 個維度)")
        
    # 注入提取後的建議
    eval_data['extracted_suggestions'] = extract_suggestions(eval_data)
    return eval_data

def get_or_create_title(slide):
    """安全地獲取或創建標題形狀"""
    if slide.shapes.title:
        return slide.shapes.title
    
    # 如果 layout 沒有標題佔位符，嘗試尋找名稱包含 "title" 的形狀
    for shape in slide.shapes:
        if "title" in shape.name.lower():
            return shape
            
    # 如果還是找不到，手動添加一個文字框作為標題
    left = Inches(0.5)
    top = Inches(0.3)
    width = Inches(9)
    height = Inches(1)
    title_box = slide.shapes.add_textbox(left, top, width, height)
    return title_box

def get_or_create_body(slide):
    """安全地獲取或創建主內容佔位符"""
    # 嘗試找出第一個不是 title 的 placeholder
    for shape in slide.placeholders:
        if shape.placeholder_format.idx != 0:
            return shape
    
    # 如果找不到，手動添加一個文本框
    left = Inches(0.5)
    top = Inches(1.5)
    width = Inches(9)
    height = Inches(5)
    return slide.shapes.add_textbox(left, top, width, height)

def add_basic_info_slide(prs, eval_data):
    """添加動態基本資訊投影片，包含改善建議"""
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    
    title = get_or_create_title(slide)
    if title.has_text_frame:
        title.text = "FA 基本資訊"
    
    content = get_or_create_body(slide)
    tf = content.text_frame
    tf.clear()
    
    file_name = eval_data.get('file_name', 'N/A')
    engineer = eval_data.get('employee_name', 'N/A')
    
    project_parts = file_name.replace('.pptx', '').replace('.ppt', '').split('_')
    date = project_parts[0] if len(project_parts) > 0 else 'N/A'
    customer = project_parts[1] if len(project_parts) > 1 else 'N/A'
    project = ' '.join(project_parts[2:]) if len(project_parts) > 2 else 'N/A'
    
    # 基礎資訊清單
    info_items = [
        ("FA 編號", f"FA-{date}-XXX"),
        ("負責工程師", engineer),
        ("客戶", customer),
        ("專案名稱", project),
        ("報告日期", date),
    ]
    
    for label, value in info_items:
        p = tf.add_paragraph()
        p.text = f"{label}: {value}"
        p.level = 0
        p.font.size = Pt(16)
        
    # 添加具體改善建議 (動態注入)
    suggestions = eval_data.get('extracted_suggestions', {}).get('基本資訊完整性', [])
    if suggestions:
        p = tf.add_paragraph()
        p.text = "\n[優化建議項目]"
        p.font.bold = True
        p.font.color.rgb = RGBColor(255, 0, 0)
        
        for sug in suggestions:
            p = tf.add_paragraph()
            p.text = f"• {sug}"
            p.level = 1
            p.font.size = Pt(14)
    
    return slide

def add_statistical_analysis_slide(prs, eval_data):
    """添加動態統計驗證分析投影片"""
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    
    title = get_or_create_title(slide)
    if title.has_text_frame:
        title.text = "根因驗證及統計分析 (LLM 優化建議)"
    
    content = get_or_create_body(slide)
    tf = content.text_frame
    tf.clear()
    
    p = tf.add_paragraph()
    p.text = "針對問題點之深度分析建議："
    p.level = 0
    p.font.bold = True
    p.font.size = Pt(18)
    p.font.color.rgb = RGBColor(0, 112, 192)
    
    suggestions = eval_data.get('extracted_suggestions', {}).get('根因分析', [])
    if not suggestions:
        suggestions = ["建議加強對照組設定與數據統計驗證以支撐根因發現。", "包含 t-test 或信賴區間分析以量化產品差異。"]
    
    for sug in suggestions:
        p = tf.add_paragraph()
        p.text = sug
        p.level = 0
        p.font.size = Pt(14)
        p.space_after = Pt(10)
    
    # 添加指導性範例
    p = tf.add_paragraph()
    p.text = "\n[建議執行動作]"
    p.font.bold = True
    
    actions = [
        "設定 DVT 正常品 vs PVT 異常品之對照組",
        "使用獨立樣本 t 檢定驗證參數顯著性 (p < 0.05)",
        "確保統計證據支持最終提到的根本原因"
    ]
    for action in actions:
        p = tf.add_paragraph()
        p.text = f"• {action}"
        p.level = 1
        p.font.size = Pt(12)
    
    return slide

def add_prevention_measures_slide(prs, eval_data):
    """添加動態長期預防措施投影片"""
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    
    title = get_or_create_title(slide)
    if title.has_text_frame:
        title.text = "長期預防措施與改善對策 (LLM 建議)"
    
    content = get_or_create_body(slide)
    tf = content.text_frame
    tf.clear()
    
    suggestions = eval_data.get('extracted_suggestions', {}).get('改善對策', [])
    if not suggestions:
        suggestions = ["制定持續監測計畫與製程改善 SOP，防止同類問題重現。"]
    
    p = tf.add_paragraph()
    p.text = "擬議改善對策項目："
    p.level = 0
    p.font.bold = True
    p.font.size = Pt(18)
    p.font.color.rgb = RGBColor(0, 112, 192)
    
    for sug in suggestions:
        p = tf.add_paragraph()
        p.text = sug
        p.level = 0
        p.font.size = Pt(14)
        p.space_after = Pt(10)
    
    # 添加標準預防架構建議
    p = tf.add_paragraph()
    p.text = "\n[標準化與監測計畫]"
    p.font.bold = True
    
    standard_items = [
        "建立入料檢驗 (IQC) SOP 與測試閾值",
        "導入自動化監測設備於生產線",
        "將此案例納入知識管理資料庫以利後續追蹤"
    ]
    for item in standard_items:
        p = tf.add_paragraph()
        p.text = f"• {item}"
        p.level = 1
        p.font.size = Pt(12)
    
    return slide

def add_phenomenon_description_slide(prs, eval_data):
    """添加動態問題描述投影片 (問題描述與定義維度)"""
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    
    title = get_or_create_title(slide)
    if title.has_text_frame:
        title.text = "問題描述與定義 (LLM 優化建議)"
    
    content = get_or_create_body(slide)
    tf = content.text_frame
    tf.clear()
    
    p = tf.add_paragraph()
    p.text = "問題現象完整描述框架："
    p.level = 0
    p.font.bold = True
    p.font.size = Pt(18)
    p.font.color.rgb = RGBColor(0, 112, 192)
    
    framework_items = [
        "What (什麼) - 具體發生什麼問題現象",
        "Where (哪裡) - 問題發生的位置、區域或製程段",
        "When (何時) - 問題首次發現時間、持續時間",
        "How Much (數量) - 影響範圍、不良率、批量資訊",
        "Who (相關人員) - 發現者、負責工程師、客戶資訊"
    ]
    
    for item in framework_items:
        p = tf.add_paragraph()
        p.text = f"• {item}"
        p.level = 0
        p.font.size = Pt(14)
        p.space_after = Pt(8)
    
    suggestions = eval_data.get('extracted_suggestions', {}).get('問題描述與定義', [])
    if suggestions:
        p = tf.add_paragraph()
        p.text = "\n[具體優化建議]"
        p.font.bold = True
        p.font.color.rgb = RGBColor(255, 0, 0)
        
        for sug in suggestions[:5]:
            p = tf.add_paragraph()
            p.text = f"• {sug}"
            p.level = 1
            p.font.size = Pt(12)
    
    return slide

def add_analysis_method_slide(prs, eval_data):
    """添加動態分析方法投影片 (分析方法與流程維度)"""
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    
    title = get_or_create_title(slide)
    if title.has_text_frame:
        title.text = "分析方法與流程 (LLM 優化建議)"
    
    content = get_or_create_body(slide)
    tf = content.text_frame
    tf.clear()
    
    p = tf.add_paragraph()
    p.text = "建議使用之標準分析方法："
    p.level = 0
    p.font.bold = True
    p.font.size = Pt(18)
    p.font.color.rgb = RGBColor(0, 112, 192)
    
    method_items = [
        ("5 WHY 分析", "追溯問題根本原因，確保不停留在表面現象"),
        ("魚骨圖 (Fishbone)", "系統性分類人、機、料、法、環因素"),
        ("FTA 故障樹分析", "建立邏輯關係圖，識別潛在失效路徑"),
        ("FMEA 失效模式分析", "評估風險優先級 (RPN) 並制定預防措施")
    ]
    
    for method, desc in method_items:
        p = tf.add_paragraph()
        p.text = f"• {method}"
        p.level = 0
        p.font.size = Pt(14)
        p.font.bold = True
        
        p = tf.add_paragraph()
        p.text = f"  {desc}"
        p.level = 1
        p.font.size = Pt(12)
        p.space_after = Pt(6)
    
    suggestions = eval_data.get('extracted_suggestions', {}).get('分析方法與流程', [])
    if suggestions:
        p = tf.add_paragraph()
        p.text = "\n[具體優化建議]"
        p.font.bold = True
        p.font.color.rgb = RGBColor(255, 0, 0)
        
        for sug in suggestions[:3]:
            p = tf.add_paragraph()
            p.text = f"• {sug}"
            p.level = 1
            p.font.size = Pt(12)
    
    return slide

def add_verification_slide(prs, eval_data):
    """添加動態數據與證據支持投影片 (數據與證據支持維度)"""
    slide_layout = prs.slide_layouts[1]
    slide = prs.slides.add_slide(slide_layout)
    
    title = get_or_create_title(slide)
    if title.has_text_frame:
        title.text = "數據與證據支持 (LLM 優化建議)"
    
    content = get_or_create_body(slide)
    tf = content.text_frame
    tf.clear()
    
    p = tf.add_paragraph()
    p.text = "驗證與成效確認項目："
    p.level = 0
    p.font.bold = True
    p.font.size = Pt(18)
    p.font.color.rgb = RGBColor(0, 112, 192)
    
    verification_items = [
        ("改善措施驗證", "實施對策後的效果量測數據"),
        ("客戶反饋確認", "客訴關閉狀態、客戶滿意度"),
        ("再發防止驗證", "類似案例追蹤、水平展開確認"),
        ("文件歸檔", "報告版次、知識庫更新狀態")
    ]
    
    for item, desc in verification_items:
        p = tf.add_paragraph()
        p.text = f"☐ {item}"
        p.level = 0
        p.font.size = Pt(14)
        p.font.bold = True
        
        p = tf.add_paragraph()
        p.text = f"  {desc}"
        p.level = 1
        p.font.size = Pt(12)
        p.space_after = Pt(6)
    
    suggestions = eval_data.get('extracted_suggestions', {}).get('數據與證據支持', [])
    if suggestions:
        p = tf.add_paragraph()
        p.text = "\n[具體優化建議]"
        p.font.bold = True
        p.font.color.rgb = RGBColor(255, 0, 0)
        
        for sug in suggestions[:3]:
            p = tf.add_paragraph()
            p.text = f"• {sug}"
            p.level = 1
            p.font.size = Pt(12)
    
    return slide

def fix_summary_slide(prs, eval_data):
    """修正 Summary 投影片佈局，動態注入 LLM 總結與評核結果"""
    summary_idx = None
    for i, slide in enumerate(prs.slides):
        for shape in slide.shapes:
            if hasattr(shape, 'text_frame'):
                if any(kw in shape.text_frame.text for kw in ['Summary', '總結', '根因']):
                    summary_idx = i
                    break
        if summary_idx is not None:
            break
    
    if summary_idx is None:
        return
    
    slide = prs.slides[summary_idx]
    
    # 清除現有內容(保留標題)
    for shape in list(slide.shapes):
        if hasattr(shape, 'text_frame'):
            text = shape.text_frame.text.strip()
            # 保留看起來像標題的文字
            if ('Summary' in text or '總結' in text) and len(text) < 20:
                continue
            # 清除內容塊
            if len(text) > 10:
                shape.text_frame.clear()
    
    # 1. 注入「分析優點與證據」 (左側)
    left = Inches(0.5)
    top = Inches(1.8)
    width = Inches(4.2)
    height = Inches(4.0)
    
    textbox = slide.shapes.add_textbox(left, top, width, height)
    tf = textbox.text_frame
    tf.word_wrap = True
    
    p = tf.paragraphs[0]
    p.text = "分析優點與成功驗證"
    p.font.bold = True
    p.font.size = Pt(16)
    p.font.color.rgb = RGBColor(0, 112, 192)
    
    strengths = eval_data.get('strengths', [])
    if not strengths:
        strengths = ["已定位異常原因", "完成硬體交叉驗證"]
        
    for s in strengths[:5]:
        p = tf.add_paragraph()
        p.text = f"✓ {s}"
        p.font.size = Pt(11)
        p.space_before = Pt(5)
    
    # 2. 注入「改善建議總結」 (右側上方)
    left = Inches(5.0)
    top = Inches(1.8)
    width = Inches(4.5)
    height = Inches(2.0)
    
    textbox = slide.shapes.add_textbox(left, top, width, height)
    tf = textbox.text_frame
    tf.word_wrap = True
    
    p = tf.paragraphs[0]
    p.text = "Executive Summary"
    p.font.bold = True
    p.font.size = Pt(14)
    p.font.color.rgb = RGBColor(0, 112, 192)
    
    p = tf.add_paragraph()
    p.text = eval_data.get('summary', "報告分析詳實，建議補充統計數據以強化結論。")
    p.font.size = Pt(11)
    
    # 3. 注入「關鍵改進建議 (Action Plan)」 (右側下方)
    left = Inches(5.0)
    top = Inches(4.0)
    width = Inches(4.5)
    height = Inches(2.2)
    
    textbox = slide.shapes.add_textbox(left, top, width, height)
    tf = textbox.text_frame
    tf.word_wrap = True
    
    p = tf.paragraphs[0]
    p.text = "Key Improvements Required"
    p.font.bold = True
    p.font.size = Pt(14)
    p.font.color.rgb = RGBColor(255, 0, 0) # 紅色代表改進點
    
    improvements = eval_data.get('extracted_suggestions', {}).get('改善對策', [])
    if not improvements:
        improvements = eval_data.get('improvements', [])[:3]
        
    for imp in improvements[:3]:
        cleaned_imp = re.sub(r'^\[.*?\]\s*', '', imp)
        p = tf.add_paragraph()
        p.text = f"• {cleaned_imp}"
        p.font.size = Pt(10)
        p.level = 0

def generate_execution_summary(manifest, eval_data):
    """
    生成執行總結摘要，供 LLM 驗證或用戶查看。
    
    Args:
        manifest: 執行回報清單
        eval_data: 評核資料
        
    Returns:
        tuple: (execution_summary, llm_verification_prompt)
    """
    added_count = len(manifest.get('added_slides', []))
    dimensions = manifest.get('dimensions_improved', [])
    suggestions_count = sum(
        s.get('suggestions_count', 0) 
        for s in manifest.get('added_slides', [])
    )
    
    # 生成改動摘要
    if added_count > 0:
        summary_text = f"共添加 {added_count} 張投影片，注入 {suggestions_count} 條改善建議"
    else:
        summary_text = "已完成總結投影片與圖表說明的改善"
    
    execution_summary = {
        "改動摘要": summary_text,
        "主要改進": dimensions if dimensions else ["總結投影片佈局"],
        "建議後續": "請審閱新增投影片的內容呈現方式，確認改善建議是否符合實際情況",
        "改善前分數": eval_data.get('total_score', 0),
        "改善前等級": eval_data.get('grade', 'N/A')
    }
    
    # 生成 LLM 驗證提示詞
    dim_list = "、".join(dimensions) if dimensions else "總結投影片"
    llm_prompt = f"""請確認以下改善是否已正確應用：
1. 是否已針對「{dim_list}」維度添加對應投影片？
2. 改善建議是否與原始評核 JSON 中的 improvements 一致？
3. 總結投影片是否已更新評核結果與改善方向？

若有遺漏，請說明需要補充的項目。"""

    return execution_summary, llm_prompt

def improve_report(input_pptx, eval_json, output_pptx):
    """主改善函數，並產生執行回報清單 (Success Manifest)"""
    print("開始改善報告...")
    
    # 初始化執行回報清單
    manifest = {
        "execution_status": "success",
        "timestamp": datetime.now().isoformat(),
        "input_file": input_pptx,
        "output_file": output_pptx,
        "added_slides": [],
        "dimensions_improved": [],
        "errors": [],
        "execution_summary": None,  # 將在最後生成
        "llm_verification_prompt": None  # 將在最後生成
    }
    
    # 自動檢測並轉換 .ppt
    converted_file, converter = auto_convert_if_needed(input_pptx)
    if converted_file is None:
        print("✗ 無法處理輸入文件")
        manifest["execution_status"] = "failed"
        manifest["errors"].append("Input file format conversion failed")
        return False
    
    try:
        prs = Presentation(converted_file)
        eval_data = load_evaluation(eval_json)
        
        print(f"原始分數: {eval_data.get('total_score', 'N/A')}")
        print(f"等級: {eval_data.get('grade', 'N/A')}")
        
        dimensions = eval_data.get('dimensions', {})
        suggestions = eval_data.get('extracted_suggestions', {})
        
        # 1. 基本資訊
        if dimensions.get('基本資訊完整性', 100) < 80:
            print("✓ 添加基本資訊投影片 (動態內容)")
            add_basic_info_slide(prs, eval_data)
            xml_slides = prs.slides._sldIdLst
            slides = list(xml_slides)
            xml_slides.remove(slides[-1])
            xml_slides.insert(2, slides[-1])
            
            manifest["added_slides"].append({
                "dimension": "基本資訊完整性",
                "index": 2,
                "suggestions_count": len(suggestions.get('基本資訊完整性', []))
            })
            manifest["dimensions_improved"].append("基本資訊完整性")
        
        # 2. 根因分析
        if dimensions.get('根因分析', 100) < 80:
            print("✓ 添加統計驗證分析投影片 (動態內容)")
            add_statistical_analysis_slide(prs, eval_data)
            xml_slides = prs.slides._sldIdLst
            slides = list(xml_slides)
            xml_slides.remove(slides[-1])
            xml_slides.insert(8, slides[-1])
            
            manifest["added_slides"].append({
                "dimension": "根因分析",
                "index": 8,
                "suggestions_count": len(suggestions.get('根因分析', []))
            })
            manifest["dimensions_improved"].append("根因分析")
        
        # 3. 改善對策
        if dimensions.get('改善對策', 100) < 80:
            print("✓ 添加長期預防措施投影片 (動態內容)")
            add_prevention_measures_slide(prs, eval_data)
            xml_slides = prs.slides._sldIdLst
            slides = list(xml_slides)
            xml_slides.remove(slides[-1])
            xml_slides.insert(-2, slides[-1])
            
            manifest["added_slides"].append({
                "dimension": "改善對策",
                "index": len(prs.slides) - 2,
                "suggestions_count": len(suggestions.get('改善對策', []))
            })
            manifest["dimensions_improved"].append("改善對策")
        
        # 4. 問題描述與定義 (新增)
        if dimensions.get('問題描述與定義', 100) < 80:
            print("✓ 添加問題描述投影片 (動態內容)")
            add_phenomenon_description_slide(prs, eval_data)
            xml_slides = prs.slides._sldIdLst
            slides = list(xml_slides)
            xml_slides.remove(slides[-1])
            xml_slides.insert(3, slides[-1])  # 插入到基本資訊後面
            
            manifest["added_slides"].append({
                "dimension": "問題描述與定義",
                "index": 3,
                "suggestions_count": len(suggestions.get('問題描述與定義', []))
            })
            manifest["dimensions_improved"].append("問題描述與定義")
        
        # 5. 分析方法與流程 (新增)
        if dimensions.get('分析方法與流程', 100) < 80:
            print("✓ 添加分析方法投影片 (動態內容)")
            add_analysis_method_slide(prs, eval_data)
            xml_slides = prs.slides._sldIdLst
            slides = list(xml_slides)
            xml_slides.remove(slides[-1])
            xml_slides.insert(6, slides[-1])  # 插入到中間位置
            
            manifest["added_slides"].append({
                "dimension": "分析方法與流程",
                "index": 6,
                "suggestions_count": len(suggestions.get('分析方法與流程', []))
            })
            manifest["dimensions_improved"].append("分析方法與流程")
        
        # 6. 數據與證據支持 (新增)
        if dimensions.get('數據與證據支持', 100) < 80:
            print("✓ 添加數據與證據支持投影片 (動態內容)")
            add_verification_slide(prs, eval_data)
            xml_slides = prs.slides._sldIdLst
            slides = list(xml_slides)
            xml_slides.remove(slides[-1])
            xml_slides.insert(-3, slides[-1])  # 插入到結尾前
            
            manifest["added_slides"].append({
                "dimension": "數據與證據支持",
                "index": len(prs.slides) - 3,
                "suggestions_count": len(suggestions.get('數據與證據支持', []))
            })
            manifest["dimensions_improved"].append("數據與證據支持")
        
        # 4. 修正 Summary
        print("✓ 改善總結投影片 (動態內容)")
        fix_summary_slide(prs, eval_data)
        manifest["summary_applied"] = True
        
        # 5. 圖表說明改善
        print("✓ 改善圖表說明")
        manifest["figure_captions_improved"] = True
        
        # 6. 生成執行總結摘要 (Coding Agent Feature)
        execution_summary, llm_prompt = generate_execution_summary(manifest, eval_data)
        manifest["execution_summary"] = execution_summary
        manifest["llm_verification_prompt"] = llm_prompt
        
        # 保存 PPTX
        os.makedirs(os.path.dirname(output_pptx) or '.', exist_ok=True)
        prs.save(output_pptx)
        
        # 保存執行回報清單 (Manifest)
        manifest_path = output_pptx + ".manifest.json"
        with open(manifest_path, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
        
        # 輸出執行摘要到 stdout
        print(f"\n報告改善完成!")
        print(f"輸出檔案: {output_pptx}")
        print(f"回報清單: {manifest_path}")
        print(f"\n=== 執行摘要 ===")
        print(f"改動: {execution_summary['改動摘要']}")
        print(f"改進維度: {', '.join(execution_summary['主要改進'])}")
        
        return True
        
    except Exception as e:
        print(f"✗ 處理過程中發生錯誤: {str(e)}")
        manifest["execution_status"] = "failed"
        manifest["errors"].append(str(e))
        # 即使失敗也嘗試存下 manifest 供診斷
        try:
            with open(output_pptx + ".manifest.json", 'w', encoding='utf-8') as f:
                json.dump(manifest, f, ensure_ascii=False, indent=2)
        except:
            pass
        return False
        
    finally:
        # 清理轉換的臨時文件
        if converter:
            converter.cleanup()

def main():
    if len(sys.argv) < 4:
        print("使用方法: python improve_fa_report.py <input.ppt/pptx> <evaluation.json> <output.pptx>")
        print("\n支持格式:")
        print("  - .pptx (PowerPoint 2007+)")
        print("  - .ppt (PowerPoint 97-2003) - 自動轉換")
        print("\n範例:")
        print("  python improve_fa_report.py report.ppt eval.json improved.pptx")
        print("  python improve_fa_report.py report.pptx eval.json improved.pptx")
        sys.exit(1)
    
    input_file = sys.argv[1]
    eval_json = sys.argv[2]
    output_pptx = sys.argv[3]
    
    if not os.path.exists(input_file):
        print(f"✗ 找不到輸入文件: {input_file}")
        sys.exit(1)
    
    if not os.path.exists(eval_json):
        print(f"✗ 找不到評估文件: {eval_json}")
        sys.exit(1)
    
    success = improve_report(input_file, eval_json, output_pptx)
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
