# 軟體需求文檔：Coding Agent 式總結報告

## 文件資訊
| 項目 | 內容 |
|------|------|
| 版本 | 1.0 |
| 日期 | 2026-02-05 |
| 分支 | feat/coding-agent-summary |
| 狀態 | ✅ 已完成 |

---

## 1. 功能概述

### 1.1 目標
技能執行完成後，自動生成結構化的**執行總結報告**，供 LLM 進行驗證或向用戶呈現改動摘要。

### 1.2 使用情境
- **情境 A**：用戶透過 Web UI 上傳報告，系統改善後顯示改動摘要
- **情境 B**：LLM Agent 調用 API，讀取總結報告進行下一步決策
- **情境 C**：CLI 執行後，輸出結構化 JSON 供自動化流程使用

---

## 2. 功能需求

### 2.1 核心需求 (Must Have)

| ID | 需求描述 | 優先級 |
|----|---------|--------|
| REQ-01 | Manifest 需包含 `execution_summary` 欄位 | P0 |
| REQ-02 | Summary 需包含：改動摘要、主要改進維度、建議後續 | P0 |
| REQ-03 | API 回應需包含執行總結資訊 | P0 |
| REQ-04 | 向後相容：現有 API 格式不可破壞 | P0 |

### 2.2 進階需求 (Nice to Have)

| ID | 需求描述 | 優先級 |
|----|---------|--------|
| REQ-05 | 前端顯示改動摘要卡片 | P1 |
| REQ-06 | 提供 LLM 驗證提示詞 (`llm_verification_prompt`) | P1 |
| REQ-07 | 支援多語言摘要 (中/英) | P2 |

---

## 3. 資料規格

### 3.1 執行總結結構
```json
{
  "execution_summary": {
    "改動摘要": "共添加 3 張投影片，注入 8 條改善建議",
    "主要改進": ["基本資訊完整性", "根因分析", "改善對策"],
    "建議後續": "請審閱統計驗證頁面的數據呈現方式",
    "改善前分數": 60.8,
    "改善後預估": "C → B 級"
  }
}
```

### 3.2 完整 Manifest 結構
```json
{
  "execution_status": "success",
  "timestamp": "2026-02-05T01:30:00",
  "input_file": "report.pptx",
  "output_file": "report_improved.pptx",
  "execution_summary": {...},
  "added_slides": [...],
  "dimensions_improved": [...],
  "llm_verification_prompt": "請確認..."
}
```

---

## 4. API 規格

### 4.1 現有回應格式 (保持相容)
```json
{"status": "completed", "output_file": "xxx.pptx"}
```

### 4.2 擴充回應格式
```json
{
  "status": "completed",
  "output_file": "xxx.pptx",
  "manifest": {
    "execution_summary": {...},
    "added_slides": [...]
  }
}
```

---

## 5. 驗收標準

| ID | 驗收條件 |
|----|---------|
| AC-01 | 執行腳本後，manifest 包含 `execution_summary` |
| AC-02 | API `/upload` 回應包含 manifest 資訊 |
| AC-03 | 現有 API 消費者不受影響 |
| AC-04 | 前端可顯示改動摘要 (P1) |

---

## 6. 相依文件
- [評估報告](coding_agent_evaluation.md)
- [實作計畫](implementation_plan.md)
- [實作紀錄](walkthrough.md)
