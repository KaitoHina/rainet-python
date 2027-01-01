# Rai-Net 架構

## 分層與動作流程

`modules/ui/menu.py` 負責開局主選單和對手建立流程，`modules/ui/opening/` 放開局選擇與下拉元件，`modules/ui/main.py` 負責 pygame 對局迴圈，`modules/ui/battle/human_input.py` 將點擊轉成座標動作，`modules/ui/battle/` 也放對局控制元件，`modules/ui/render.py` 負責顯示與動畫。人類和 AI 都透過 `Game` 提交動作。

`Game` 是遊戲動作的唯一入口。呼叫端提交 `Move` 或技能目標，由 `Game` 驗證、套用、記錄、切換回合與復原；達成勝負條件或無棋可走後，核心會拒絕新的動作。`Board` 只提供棋盤查詢、合法步生成及底層棋盤轉換，讓 pygame、AI 和 RL 共用一份規則。
```text
                    +----------------------+
                    |  pygame Main loop    |
                    | Main / HumanInput    |
                    +----------+-----------+
                               |
                    +----------v-----------+
                    | RenderGame           |
                    | drawing + animation  |
                    +----------+-----------+
                               | inherits
+------------------+  +---------v----------+  +---------------------+
| RL training code |->| ModernDuelEnv      |->| Game rules core     |
| reset/step/mask  |  | headless numeric   |  | Board / Player /    |
+------------------+  +--------------------+  | Skills / undo       |
                                               +---------------------+
```

### 一般核心

- `modules/core/game.py`：持有棋盤、雙方玩家、目前回合、action log、undo 與勝負判定。公開動作入口是 `apply_move()` 和 `apply_skill()`；合法步由 `legal_moves()` / `legal_moves_from()` 查詢。
- `modules/core/board.py`：建立棋盤、純粹生成合法步，並套用與復原棋盤轉換。`squares` 仍是規則與 pygame 使用的 source of truth；Board 同時維護 `occupied_mask`、雙方 piece mask 與 firewall mask，讓 AI/RL 可以用 80-bit 整數快速做佔用查詢。
- `modules/core/move.py`：`Move` 是不可變的座標命令，不含 Square 或 Piece 引用；`MoveUndo` 保存套用動作所需的復原狀態。
- `modules/core/player.py`：保存玩家顏色、陣型、得分、server stack 和技能集合。
- `modules/skills/`：`Skill` base class 定義 `use()` / `undo()` 合約；`LineBoost`、`FirewallSkill`、`VirusCheck`、`Skill404` 各自實作技能規則與紀錄。
- `ai/`：集中 Random、Recursion 與 PPO 玩家及其 decision policy；`ai/catalog.py` 提供對手建立與 `ai/models/` 的本機模型發現。AI 最後都經由 Game 套用動作。

核心不 import pygame，因此可以在測試、AI 搜尋、伺服器或 RL 程式中 headless 執行。`Game.observe(color)` 會建立深拷貝並遮罩對手未 `checked` 的棋子；觀察副本會清除舊動作與 404 undo 紀錄，避免歷史快照洩漏已遮罩棋子的種類。

### Board masks

棋盤是 10×8，共 80 個位置；`Board.bit_at(row, col)` 將位置映射到對應的單一 bit。`Square.piece` 和 `Square.fw` 使用 property setter，所有現有的移動、技能與 undo 賦值都會同步更新 masks。這保留原本 square 物件介面，避免把技能和 pygame 改寫成 bitwise state machine；需要快速佔用查詢的 AI 或 RL code 可以讀取 `occupied_mask`、`yellow_mask`、`blue_mask`、`firewall_mask` 或 `piece_mask(color)`。

### pygame presentation

- `modules/ui/render.py` 的 `RenderGame(Game)` 只增加繪圖、動畫和點擊狀態。
- `modules/ui/battle/human_input.py` 把滑鼠選取轉為核心的座標 `Move` 或技能座標；選取中的合法步存在 Clicker，不寫回 Piece。
- `modules/ui/main.py` 建立 pygame 視窗、處理事件與 AI 回合，並呼叫 `RenderGame` 的繪圖方法。
- `Rai-Net.py` 呼叫 `run_menu()`；開局畫面選好棋子、技能與對手後才建立對局。`Main.Gback()` 在按 `Q` 時返回主選單。

因此 PvP 可以傳入兩個 `Player`，PvE 則把其中一方換成 `RandomMove` 或 `Recursion`；兩者都保留同一套視窗與輸入流程。


- `modules/ui/render.py` 的 `RenderGame(Game)` 只增加繪圖、動畫和點擊狀態。
- `modules/ui/battle/human_input.py` 把滑鼠選取轉為核心的座標 `Move` 或技能座標；選取中的合法步存在 Clicker，不寫回 Piece。
- `modules/ui/main.py` 建立 pygame 視窗、處理事件與 AI 回合，並呼叫 `RenderGame` 的繪圖方法。
- `Rai-Net.py` 呼叫 `run_menu()`；開局畫面選好棋子、技能與對手後才建立對局。`Main.Gback()` 在按 `Q` 時返回主選單。

因此 PvP 可以傳入兩個 `Player`，PvE 則把其中一方換成 `RandomMove` 或 `Recursion`；兩者都保留同一套視窗與輸入流程。

## RL adapter

`modules/rl/modern_env.py` 的 `ModernDuelEnv` 是建立在核心之上的 adapter，不是新的規則實作。它的責任只有：

1. 建立 `Player`，再建立一個新的 `Game`。
2. 將固定離散 action index 解碼成棋盤移動或技能目標。
3. 在送出 action 前使用 `action_masks()` 檢查合法性，並經由 `Game.apply_move()` / `Game.apply_skill()` 執行。
4. 將目前視角轉成固定長度浮點 observation。
5. 依勝負與 `max_steps` 回傳 reward、`terminated`、`truncated` 和 `info`。

這個 adapter 不修改遊戲核心；核心仍然是唯一規則來源。

### action table

`ModernActionCodec` 提供 296 個政策 action slot，索引順序固定：

1. 8 個己方棋子序號各有 12 種相對移動。
2. 8 個 LB 目標、80 個 FW 格子、8 個敵方 VC 目標。
3. 28 組己方棋子各兩種 404 選項（不交換／交換）。
4. 8 個 RV 目標、16 個 SB 目標（己方與敵方各 8）、24 個 ZA 位置（8 個棋子各 3 種距離）。

codec 以目前局面的可見位置排序，解碼後仍由核心合法性決定 mask；藍方以翻轉後座標解碼。新訓練使用 `ModernBalancedMaskablePolicy`：按每類目前合法 action 數調整 logits，讓候選較多的類別不會僅因數量而壓過候選較少的類別。不提供任何固定技能值或硬性遮罩。

對局重複局面偵測只在 duel adapter：再回到相同棋盤、技能狀態與行動方時以終局回報並扣分，不修改核心勝負規則。

### observation 與資訊遮罩

`ModernDuelEnv` 的 observation 是 612 維浮點向量，依序包含：

- 每個棋盤 square 的 piece kind、LB、checked、firewall、SB、SB captured 與 RV 標記，共 7 個特徵 × 80 格。
- 黃、藍雙方 server stack 的前八個位置。
- 雙方 link/virus eat 與 enter 計數。
- 雙方七個技能的「是否擁有」與「是否已用」狀態。

視角由 `agent_color` 決定；藍方會翻轉棋盤列與玩家順序。observation 只從 `Game.observe(color)` 的遮罩視角讀取，對手未 `checked` 的棋子和 server stack 種類以 unknown code 表示，避免 adapter 把核心規則資料直接洩漏給學習器。

`modules/rl/tactical_starts.py` 為訓練提供可選的中局起點：已被查明且受攻的 L、V 已靠近出口的下一個 L 分可決勝局面、吃子局面，以及可防守的伺服器通道。它只設定 `Game` 的初始盤面與公開計數，之後的合法動作仍全部交由核心決定。訓練工具預設 60% 使用這類起點；正式評估維持一般開局，以檢查政策能否把學到的技能時機帶回完整對局。

### 依步數理論計算策略潛力

`modules/rl/strategy.py` 與 `classic-rl` 共用同一份步數理論評估器，見該分支的說明；本分支不重複描述。

## 套件路徑

正式的套件邊界如下：

- `modules.core`：不依賴 pygame 的規則核心。
- `modules.skills`：由 `Skill` base class 延伸的技能實作。
- `ai`：玩家控制器與 decision policy。
- `modules.rl`：建立在核心之上的 headless adapter。
- `modules.ui`：可選的 pygame 顯示層；套件初始化不會自動載入 pygame。

核心實作集中在 `modules/core/`，pygame 顯示與輸入集中在 `modules/ui/`。專案程式碼、工具與測試都直接使用 `modules.core.*` 或 `modules.ui.*`；根目錄不保留轉送模組，避免兩套 import 路徑造成結構歧義。

## 隱藏資訊外洩檢查（`modules/anticheat.py`）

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

## 測試與驗證

從專案根目錄執行：

```bash
python3 -m unittest discover -s tests -v
PYTHONPYCACHEPREFIX=/private/tmp/rainet-pycache python3 -m compileall -q modules tests
git diff --check
```

測試涵蓋核心移動與技能、AI policy、觀察遮罩、pygame input contract，以及 `ModernDuelEnv` 的固定 observation、action mask、seed reset 和 headless import。
