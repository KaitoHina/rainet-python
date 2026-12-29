# 分支開發流程

- `game-core`：先修改遊戲規則、棋盤、棋子、技能、共用遊戲流程與開局畫面，連同相關測試提交；確認可運行並通過測試。
- `main`：只合入已驗證的 `game-core` 更新，再處理發行文件等整合工作。遊戲基礎功能有問題時，先回到 `game-core` 修正。
- `pve-dev`：先合入最新 `main`，維護各 PvE 模型共用的基礎設施（例如伺服器戰術分析與防作弊基礎測試）；核心或共用 UI 有問題時，先回到 `game-core` 修正並依序合入 `main` → `pve-dev`。
- 各 PvE 模型分支皆基於 `pve-dev` 開發，共用 PvE 基礎更新時由 `pve-dev` 合入：
  - `classic-recursion`：開發通常版（`classic`）遞迴搜尋策略、身份機率推測與測試。
  - `modern-recursion`：開發新版（`modern`）遞迴搜尋策略、七選五技能評估與測試。
  - `classic-rl`：開發通常版（`classic`）強化學習環境、策略回饋、PPO 訓練／評估與模型玩家。
  - `modern-rl`：開發新版（`modern`）強化學習環境、動作編碼、PPO 訓練／評估與模型玩家。
- 四個 PvE 模型分支的完整改進都可以合回 `main`。合併前先同步最新的 `pve-dev` 並完成測試；合併後依序將最新 `main` 合入 `pve-dev`，再將最新 `pve-dev` 合入四個 PvE 模型分支，恢復共同祖先鏈。
- 較大型或跨分支的新功能／改動先開新 feature 分支（例如 `feature/<名稱>`）開發，測試通過後再依分支鏈合入 `game-core` → `main` → `pve-dev`（及對應 PvE 模型分支）；不要把多項未完成功能直接堆在共用分支上。
- 每筆提交涵蓋一項完整改進，且提交後程式可運行。保持 `game-core` 為 `main` 的祖先、`main` 為 `pve-dev` 的祖先、`pve-dev` 為四個 PvE 模型分支的祖先；推送前確認分支關係、測試與入口內容。
