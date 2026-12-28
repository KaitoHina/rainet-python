# Rai-Net 遊戲架構

## 動作流程

`modules/ui/menu.py` 負責開局主選單和對手建立流程，`modules/ui/opening/` 放開局選擇與下拉元件，`modules/ui/main.py` 負責 pygame 對局迴圈，`modules/ui/battle/human_input.py` 將點擊轉成座標動作，`modules/ui/battle/` 也放對局控制元件，`modules/ui/render.py` 負責顯示與動畫。人類和 AI 都透過 `Game` 提交動作：

```text
HumanInput / AI policy
         ↓
Game.apply_move() / Game.apply_skill()
         ↓
Board / Skills → 勝負、回合與 undo 紀錄
         ↓
RenderGame → pygame 顯示
```

`Game` 是規則入口，驗證動作後更新棋盤、玩家狀態與回合。`Board` 生成合法移動並執行或復原棋盤轉換。`Move` 是不可變的座標值；`MoveUndo` 保存復原資料。每個技能在 `modules/skills/` 中實作 `Skill` 的合法性、套用與復原合約。

## 棋盤資料

棋盤有 10×8 格。`Square.piece` 和 `Square.fw` 是規則使用的狀態；它們的設定器會同步更新 `Board` 的 `occupied_mask`、雙方棋子 mask 與 firewall mask。這些 80-bit 整數用於快速佔用查詢，不另立一份可獨立修改的棋盤狀態。

## AI 與隱藏資訊

`ai/` 集中所有 AI 玩家；`ai/catalog.py` 提供對手建立與模型發現。`RandomPolicy` 和 `SearchPolicy` 處理決策，`RamdomMove` 和 `Recursion` 作為可傳入 UI 的玩家。搜尋透過遊戲核心套用與復原動作。`Game.observe(color)` 會深拷貝遊戲，並將未查明的敵方棋子轉為 `Unknown`，避免 AI 讀取隱藏種類。

## 驗證

在專案根目錄執行 `python -m unittest discover -s tests -v`。測試涵蓋棋盤同步、動作合法性、技能與復原、隱藏資訊，以及 UI 輸入。
