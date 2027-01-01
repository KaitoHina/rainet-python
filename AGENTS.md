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

# 版本標籤與發行

- 版本號採 `vMAJOR.MINOR.PATCH`（例如 `v2.2.0`），只標在 `main` 上已驗證的發行提交（通常是合併 `game-core` 後的 merge commit）；不要把標籤打在 feature 分支、PvE 模型分支或未驗證的提交上。
- 幾時打新版本標籤：
  - `MAJOR`：規則核心、存檔格式或遊戲流程有不相容的大改（例如新增 `modern` 規則版本）。
  - `MINOR`：主線新增可用功能、介面或 AI 對手（例如對局紀錄、玩家檔案、PvE 共用基礎）。
  - `PATCH`：只含錯誤修正、翻譯或文件調整，沒有新功能。
  - 一個版本完成、合入 `main` 並通過測試後才打標籤；未完成的改動留在分支，不預先打標籤。
- 打標籤前必須完成：
  1. `git fetch origin`，確認 `main` 與 `origin/main` 一致；有分歧時先完成分支鏈同步。
  2. 在 `README.md` 的 Version History 寫明該版本內容（合併 `game-core` 前更新）。
  3. 以該版本提交為準跑完整測試：`SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m unittest discover -s tests`；若重用舊提交作發行點，也要在該提交上跑一次。
  4. 使用 annotated tag：`git tag -a vX.Y.Z <commit> -m "RaiNet AccessBattlers X.Y.Z: <摘要>"`，訊息要同 README 版本說明一致。
  5. 只推送該版本的標籤：`git push origin vX.Y.Z`（不要用 `--tags` 一次推未準備好的標籤）。
  6. 在 GitHub 建立對應 Release，描述沿用 README 的版本說明。
- 已推送的標籤不要移動或刪除；如指向錯誤，先確認原因再修正，並重新推送。避免改寫已推送的歷史。
- PvE 模型分支的改進先經 `pve-dev` → `main` 合併，再隨下一次 `main` 發行一齊標版本。
