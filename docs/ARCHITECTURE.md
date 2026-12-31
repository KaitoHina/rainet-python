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

### 隱藏資訊外洩檢查（`modules/anticheat.py`）

`Game.observe(color)` 是 AI 唯一可以使用的視角。若兩個局面經 `observe` 之後完全一樣，AI 的決策和搜尋節點數就必須一樣；不一樣就表示 AI 讀了隱藏狀態。

- `view_key(game, color)` — `observe(color)` 對外公開內容的正規化快照。**`observe()` 改動時要同步更新**，否則驗相等會有假陰性。
- `find_hidden_leak(builder, ai_factory)` / `assert_no_hidden_leak(test_case, builder, ai_factory)` — 傳入 `builder(game, index)` 設定隱藏狀態（兩個局面分別設定相反嘅隱藏資訊），再比較決策和節點數。任何隱藏位元都適用（棋子種類、技能選擇、陷阱位置、server 進入、技能狀態），不用逐個 case 寫。
- `find_hidden_read(ai_factory)` / `assert_no_hidden_read(test_case, ai_factory)` — tripwire：`observe()` 只會遮罩未 `checked` 的棋，不會讀它的 `name`，所以決策期間任何讀取都來自 AI。用來捕捉「讀了但不行動」的偷看者（單靠決策相等測不到）。

呢個 module 唔依賴 `unittest`，遊戲、UI、`tools/` 都 import 得。`tests/anticheat_helper.py` 只係 alias。

用法：

```python
from modules.anticheat import assert_no_hidden_leak, assert_no_hidden_read

def builder(game, index):          # index 0 / 1 → 相反嘅隱藏狀態
    game.board.squares[2][3].piece = (Link if index == 0 else Virus)(
        'blue', checked=False)

assert_no_hidden_leak(self, builder, lambda: Recursion(...))
assert_no_hidden_read(self, lambda: Recursion(...))
```

## 驗證

在專案根目錄執行 `python -m unittest discover -s tests -v`。測試涵蓋棋盤同步、動作合法性、技能與復原、隱藏資訊，以及 UI 輸入。
