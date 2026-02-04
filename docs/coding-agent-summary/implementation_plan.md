# 實作計畫：Coding Agent 式總結報告

## 文件資訊
| 項目 | 內容 |
|------|------|
| 版本 | 1.0 |
| 日期 | 2026-02-05 |
| 分支 | feat/coding-agent-summary |
| 狀態 | ✅ 已完成 |

---

## 1. 實作階段概覽

```mermaid
gantt
    title Coding Agent 實作時程
    dateFormat  YYYY-MM-DD
    section 階段 1
    技能腳本修改           :a1, 2026-02-06, 0.5d
    section 階段 2
    服務層修改             :a2, after a1, 0.5d
    API 層修改             :a3, after a2, 0.5d
    section 階段 3
    前端顯示 (選填)        :a4, after a3, 0.5d
    測試與驗證             :a5, after a4, 0.5d
```

---

## 2. 階段 1：技能腳本修改

### 2.1 目標
在 `improve_fa_report.py` 的 manifest 中加入 `execution_summary` 欄位。

### 2.2 修改檔案
- [improve_fa_report.py](file:///Users/kennykang/Desktop/VibeProj/Anti/agentskills/.agent/skills/fa-report-improvement/scripts/improve_fa_report.py)

### 2.3 具體改動

#### 2.3.1 新增 `generate_execution_summary` 函數
```python
def generate_execution_summary(manifest, eval_data):
    """生成執行總結摘要"""
    added_count = len(manifest.get('added_slides', []))
    dimensions = manifest.get('dimensions_improved', [])
    suggestions_count = sum(s.get('suggestions_count', 0) for s in manifest.get('added_slides', []))
    
    return {
        "改動摘要": f"共添加 {added_count} 張投影片，注入 {suggestions_count} 條改善建議",
        "主要改進": dimensions,
        "建議後續": "請審閱新增投影片的內容呈現方式",
        "改善前分數": eval_data.get('total_score', 0),
        "改善前等級": eval_data.get('grade', 'N/A')
    }
```

#### 2.3.2 修改 `save_manifest` 呼叫
在現有 manifest 結構中加入 `execution_summary` 與 `llm_verification_prompt`。

---

## 3. 階段 2：服務層修改

### 3.1 目標
讓 `Skill.run()` 讀取並回傳 manifest 內容。

### 3.2 修改檔案
- [skill_manager.py](file:///Users/kennykang/Desktop/VibeProj/Anti/agentskills/app/services/skill_manager.py)

### 3.3 具體改動

#### 3.3.1 修改 `Skill.run()` 方法
```python
def run(self, *args):
    """執行該技能的主程式並讀取 manifest"""
    script_full_path = os.path.join(self.path, self.entrypoint)
    try:
        # ... 現有執行邏輯 ...
        
        # 新增：讀取 manifest
        output_file = args[2] if len(args) > 2 else None
        manifest_path = f"{output_file}.manifest.json" if output_file else None
        manifest_data = None
        
        if manifest_path and os.path.exists(manifest_path):
            with open(manifest_path, 'r', encoding='utf-8') as f:
                manifest_data = json.load(f)
        
        return True, result.stdout, manifest_data
    except subprocess.CalledProcessError as e:
        return False, error_msg, None
```

---

## 4. 階段 3：API 層修改

### 4.1 目標
API 回應中包含 manifest 摘要資訊。

### 4.2 修改檔案
- [upload.py](file:///Users/kennykang/Desktop/VibeProj/Anti/agentskills/app/api/upload.py)

### 4.3 具體改動

#### 4.3.1 修改 `upload_report` 回應格式
```python
if success:
    return {
        "status": "completed",
        "output_file": output_filename,
        "manifest": manifest_data  # 新增
    }
```

---

## 5. 階段 4：前端顯示 (選填)

### 5.1 目標
在 Web UI 顯示改動摘要卡片。

### 5.2 修改檔案
- `static/index.html`

### 5.3 具體改動
新增摘要卡片組件，顯示：
- 改動摘要
- 主要改進維度
- 建議後續

---

## 6. 測試計畫

| 測試項目 | 驗證方式 |
|---------|---------|
| Manifest 包含 execution_summary | 執行腳本後檢查 JSON |
| API 回應包含 manifest | curl 測試 `/upload` |
| 向後相容性 | 確認無 manifest 時不報錯 |
| 前端顯示 | 瀏覽器手動測試 |

---

## 7. 相依文件
- [技術評估報告](coding_agent_evaluation.md)
- [軟體需求文檔](requirements.md)
