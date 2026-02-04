# 技術評估報告：Coding Agent 式修改總結報告

## 1. 目標說明
實作類似 Coding Agent 的行為：技能執行完成後，自動生成一份**結構化的修改總結報告**，讓 LLM 可讀取並進行最終驗證或向用戶呈現改動摘要。

## 2. 現有架構分析

### 2.1 核心元件
| 元件 | 檔案路徑 | 職責 |
|------|---------|------|
| **SkillManager** | `app/services/skill_manager.py` | 透過 subprocess 調用技能腳本 |
| **Upload API** | `app/api/upload.py` | 處理上傳請求、調用技能、回傳結果 |
| **Skill Script** | `scripts/improve_fa_report.py` | 執行改善邏輯並產生 PPTX |

### 2.2 目前資料流
```
用戶上傳 → API 接收 → Skill 執行 → 產出 PPTX + Manifest.json → API 回傳 PPTX
```

### 2.3 已具備的能力
- ✅ **Success Manifest**：腳本已產生 `_manifest.json`，記錄添加的投影片與建議數量
- ✅ **stdout 輸出**：腳本執行時會輸出進度訊息

### 2.4 缺口分析 (已解決)
- ✅ API 層未讀取 Manifest 內容 → **已實作** (v2.4.0)
- ✅ 無結構化的「改動總結報告」格式 → **已新增 `execution_summary`**
- ✅ 前端/LLM 無法直接取得改動摘要 → **已新增前端摘要卡片**

---

## 3. 改動幅度評估

| 改動層級 | 涉及檔案 | 預估改動量 | 複雜度 |
|----------|---------|-----------|--------|
| 技能腳本 | `improve_fa_report.py` | 小 (~20 行) | 低 |
| 服務層 | `skill_manager.py` | 中 (~30 行) | 中 |
| API 層 | `upload.py` | 中 (~40 行) | 中 |
| 前端 (選) | `static/index.html` | 小 (~20 行) | 低 |

**總改動規模**：約 100-120 行程式碼，屬於**中等偏低**的改動幅度。

---

## 4. 建議實作方案

### 方案 A：擴展 Manifest 為完整報告 (推薦)
**概念**：在現有 `_manifest.json` 基礎上，擴充為包含「執行總結」的結構化報告。

**Manifest 擴充結構**：
```json
{
  "execution_status": "success",
  "execution_summary": {
    "改動摘要": "共添加 3 張投影片，注入 8 條改善建議",
    "主要改進": ["基本資訊完整性", "根因分析", "改善對策"],
    "建議後續": "請審閱統計驗證頁面的數據呈現方式"
  },
  "added_slides": [...],
  "llm_verification_prompt": "請確認報告是否已涵蓋所有高優先級建議..."
}
```

**改動點**：
1. `improve_fa_report.py`：在 manifest 中加入 `execution_summary`
2. `skill_manager.py`：`Skill.run()` 方法讀取 manifest 並回傳
3. `upload.py`：API 回應中包含摘要資訊

---

### 方案 B：獨立 Agent 報告服務
**概念**：新增獨立的 Agent 服務，專門讀取 Manifest 並調用 LLM 生成自然語言報告。

**優點**：解耦、可獨立演進
**缺點**：架構複雜度增加、需額外 API 調用

---

## 5. 推薦方案：A (擴展 Manifest)

### 5.1 實作步驟
1. **Step 1**：在 `improve_fa_report.py` 中 manifest 新增 `execution_summary` 欄位
2. **Step 2**：修改 `Skill.run()` 使其讀取並回傳 manifest 內容
3. **Step 3**：修改 `upload.py` API 回應格式
4. **Step 4**：(選) 前端顯示改動摘要

### 5.2 預估時程
| 階段 | 時間 |
|------|------|
| 設計與規劃 | 0.5 天 |
| 技能腳本修改 | 0.5 天 |
| 服務/API 層修改 | 1 天 |
| 測試與驗證 | 0.5 天 |
| **總計** | **2.5 天** |

---

## 6. 風險與考量
- **向後相容**：現有 API 回應格式需保持相容
- **Manifest 讀取時機**：需確保腳本完成後才讀取
- **錯誤處理**：manifest 缺失時的 fallback 機制

---

## 7. 結論
**改動幅度**：中等偏低，主要集中在三個檔案。
**技術可行性**：高，不需引入新依賴或架構變動。
**推薦方案**：擴展 Manifest 為完整報告，逐步演進為 Agent 式互動。
