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
| RL training code |->| RaiNetEnv adapter  |->| Game rules core     |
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

## RL adapter

`modules/rl/environment.py` 的 `RaiNetEnv` 是建立在核心之上的 adapter，不是新的規則實作。它的責任只有：

1. 建立或 deep copy `Player`，再建立一個新的 `Game`。
2. 將固定離散 action index 解碼成棋盤移動或技能目標。
3. 在送出 action 前使用 `action_mask()` 檢查合法性，並經由 `Game.apply_move()` / `Game.apply_skill()` 執行。
4. 將目前視角轉成固定長度整數 observation。
5. 依勝負與 `max_steps` 回傳 reward、`terminated`、`truncated` 和 `info`。

這個 adapter 不 import pygame、Gymnasium 或 NumPy；若訓練框架需要正式 `gymnasium.spaces`，可以在外層把 `action_space.n` 與 observation tuple 轉接，不需要修改遊戲核心。

### action table

`RaiNetEnv.actions` 是 immutable tuple，索引順序固定：

1. 所有不同起點與終點的棋盤移動。
2. `lb`、`fw`、`vc` 各自對每個棋盤座標的單格 target。
3. `404` 的每個無序座標 pair，各包含不交換與交換兩種選項。

`action_mask()` 的長度永遠等於 `action_space.n`。移動合法性直接取自 `Game.legal_moves()`，技能合法性取自核心 Skill 合約；RL adapter 不另行封鎖合法技能或移動。如果 action 越界、不是目前控制顏色的回合、或不在 mask 中，`step()` 會回傳負 reward 和 `valid_action=False`，不會修改核心的棋盤、回合或技能狀態；每次無效呼叫仍計入 `max_steps`，避免 episode 永不截斷。

`RaiNetDuelEnv` 訓練時可選用 `CompactActionCodec` 的 248 個政策 action slot：8 個己方棋子序號各有 12 種相對移動、8 個 LB 目標、80 個 FW 格子、8 個敵方 VC 目標，以及 28 組己方棋子各兩種 404 選項。codec 以目前局面的可見位置排序，解碼後仍由核心合法性決定 mask；藍方以翻轉後座標解碼。新訓練使用 `ContextGuideMaskablePolicy`：按每類目前合法 action 數調整 logits，以小型網路學習局面對五種行動類別的偏好，再共用可訓練評分器比較移動、LB 與 404 候選目標。移動候選特徵描述 L/V 路線進度、吃子機會、被吃目標為 L 的機率、吃子後被反吃風險、L 受攻風險與防守支援；策略不再靠移動 slot 的固定偏置，決定推哪枚棋子。LB 候選特徵按教程步數評估器比較切換各枚棋子 LB 前後的路線價值，供共用評分器選擇目標。404 不使用各棋子對的獨立權重，避免記住位置序號。404 特徵只描述己方棋子被查明、被查明棋子受攻、交換後 L 的出口步數與下一步能否進門、V 靠近預期敵方 L 的程度，以及 L 是否減少受攻；未查明的敵方身份不會輸入評分器。初始探索比例為移動、LB、FW 的 2:4:1，VC 與 404 各佔 1/16；較高的 LB 比例只作為可學習的開局探索先驗，不會強制使用技能。可用訓練參數調整。移動、LB 與 404 評分器以教程戰術訊號作為可訓練探索初值，PPO 會更新權重。訓練另預設以 `0.1` 的直接步數進度回饋，鼓勵 margin 變化優於浪費一回合；可設為 0 關閉。這些比例與初值不改核心合法性。`BalancedMaskablePolicy` 保留供既有模型載入。舊版 12,880 個 action 的模型也可透過原編碼在 PvE 載入。對局重複局面偵測只在 duel adapter：再回到相同棋盤、技能狀態與行動方時以終局和棋回報並扣分，不修改核心勝負規則。

確定性評估先比較各類總機率，再選該類中機率最高的合法動作。這避免技能因候選格子數不同而在確定性評估時產生偏差。

訓練可從 `entry`、`rescue`、`capture`、`known_capture` 戰術局面開始，讓 PPO 見到進門、保護 Link、未知身份吃子與已知 Link 吃子的決策。吃子局面會變換位置；`capture` 保持敵方身份隱藏，`known_capture` 則模擬已查明的目標。直接步數回饋使用完整的 margin 變化；花一回合卻沒有戰術收益的行動會承擔該回合的步數成本。連續反轉上一手移動或重複切換同一 LB／FW 另有可調整成本，對各類行動使用相同的撤銷判定，不改核心合法性。安全吃 Link、己方失子、少子局面與撤銷次數只作為診斷。評估分開輸出正常開局與戰術局面，亦可為評估指定較深的 Recursion 搜尋。

404 候選共用評分器的最高分也回饋給行動類別比較；因此只有一組優秀目標時，其訊號不會被數十組普通 404 候選平均稀釋。這仍是可訓練的 logits，並非額外的合法性條件。

`modules/rl/tactical_starts.py` 為訓練提供可選的中局起點：已被查明且受攻的 L，或 V 已靠近出口、下一個 L 分可決勝的局面。它只設定 `Game` 的初始盤面與公開計數，之後的合法動作仍全部交由核心決定。訓練預設 40% 使用這類起點；正式評估維持一般開局，以檢查政策能否把學到的技能時機帶回完整對局。

### 依步數理論計算策略潛力

`modules/rl/strategy.py` 將教程的步數理論轉成訓練 shaping。它用不考慮其他棋子與 FW 阻擋的抽象最短路徑，估算每個己方 L 進入對方伺服器及每個己方 V 追擊敵方 L 的步數；V 的目標取目前可見 L 與未知棋子中預期 L 的加權平均。未知身份只從 `Game.observe(color)` 的遮罩視角估計。各棋子的假設路徑獨立計算 LB 安裝；實際使用的回合數另行扣除，避免把同一個已安裝 LB 的轉移成本重複計到所有其他棋子。每枚在場棋子保留固定的進度參照，因此被吃時會失去已累積的進度；己方 L 進門則保留完成的進度與 L 得分。

雙方相對步數差與得分差合成策略 margin；吃／送入 Virus 按核心勝負規則為對手計分。子力差使用公開的在場棋子數，連續少子會加大戰力劣勢，並計入即時根數訊號。第 5 章場風權重以公開的場上子數及已得分推算吃 L 與進 L 的取捨，另加在移動路線偏好；裝 LB 的基本步數差仍維持第 6 章的零步。L 得分尚未到 2 時，子力差權重較高；進入後期後降低子力權重。對每個棋子，評估器估計對方能否一步攻到，以及己方有多少棋子能支援該格；攻擊火力超過根數時增加受攻風險。這仍是一步威脅的近似值，沒有解完整的交換序列。未知身份透過可觀察的 Link 機率加權，不讀取隱藏的真實身份。訓練工具預設按本次行動的 margin 變化給予即時回饋，可設 `--step-reward 0` 關閉。技能選擇由局面回饋學習，不按技能名稱硬性獎懲或遮罩。教程中的 SB、ZA、RV 不加入估算，因為目前核心只實作四項技能。

### observation 與資訊遮罩

observation 是固定長度 integer tuple，依序包含：

- 每個棋盤 square 的 piece kind、Line Boost、checked 與 firewall code。
- 黃、藍雙方 server stack 的前八個位置。
- 雙方 link/virus eat 與 enter 計數。
- 雙方四個技能的 used 狀態。
- 目前視角回合、turn parity 與終局旗標。

`control_color` 決定 observation 的固定視角；未指定時使用目前回合玩家，適合 self-play。設定固定顏色時，另一方回合的 action mask 會全為 0，必須由外部程式或另一個 agent 先推進回合。對手未 `checked` 的棋子和 server stack 種類會以 unknown code 表示，避免 adapter 把核心規則資料直接洩漏給學習器。

`RaiNetDuelEnv` 的浮點 observation 可選擇附上最近 N 個公開行動；訓練工具預設 N=16。每個行動包含行動方、類別，以及移動的起終點。404 只記公開的技能名稱，不記秘密交換選項。新緊湊動作模型的訓練觀察另附每個移動、LB、FW、VC 與 404 候選的己方可見局面特徵，供共用評分器比較；FW 特徵估計對 Link 受攻和敵方行動力的變化，VC 特徵估計查明目標的不確定性及戰術關聯。另提供雙方公開的在場子數與子數差，讓政策感知少子造成的作戰能力變化。是否採用行動仍由政策與對局回報學習。舊模型維持原 observation layout，`TrainedPlayer` 會按模型 observation 長度還原歷史與候選特徵，PvE 可繼續載入舊模型。新觀察尺寸需要從零訓練，無法直接續訓舊檢查點。這提供有限的行為歷史，尚未實作完整的隱藏身份信念追蹤。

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

測試涵蓋核心移動與技能、AI policy、觀察遮罩、pygame input contract，以及 `RaiNetEnv` 的固定 observation、action mask、seed reset、無效 action 不變狀態和 headless import。
