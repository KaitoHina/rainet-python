# PvE 決策與問題紀錄（共用）

本檔記錄 `pve-dev` 及其四個 PvE 模型分支共用嘅決策、遇過嘅問題，同埋
當時點解咁揀。各模型分支另有自己嘅 `PVE_DECISIONS.md`（見該分支），
只記該分支獨有嘅嘢。

## 共用基建

### 伺服器戰術分析（`modules/tactics/server.py`）

**問題**：AI 同 RL 都要判斷「對方幾時可以入門」，但各自寫一套就會
分岔，而且容易不小心讀到隱藏身份。

**決定**：抽成一個只讀公開資訊嘅模組，提供三個函式：
`server_entry_pressure`（N 手內入門壓力）、`server_approach_urgency`
（幾何緊急度）、`server_gate_control`（守門控制）。

**要點**：
- 全部只接受一個 `link_probability(position)` callback，唔會自己讀
  `piece.name`。呼叫方負責用遮罩視角算機率。
- `server_entry_pressure` 嘅 `best_route()` 會暫時改 `square.piece` 做
  假設性移動，之後 `finally` 還原。呢個係為咗評估「如果呢隻棋真係
  Link」嘅情況，唔係改規則。
- 已知限制：`_covered()` 係 O(格數 × 合法步)，每次呼叫都重算。

### 防作弊基礎測試（`tests/test_pve_anticheat.py`）

**問題**：任何 PvE 對手（Random、Recursion、PPO）如果偷睇對手未
`checked` 嘅棋子、技能、陷阱或進門計數，對局就唔公平，而且呢類 bug
唔會自己浮出嚟。

**決定**：用「兩個公開狀態完全一樣、但隱藏資訊完全相反」嘅局面，
assert 每個 AI 嘅決策同內部計數（`ai.counter`）都一樣。呢個測法
唔需要知道 AI 內部實作，只要行為不變就過。

**要點**：新加一個 AI 類型就要加一個對應測試，否則呢個保證會靜靜
失效。

## 由 `game-core` 繼承嘅規則決定

### 悔棋要收回技能揭示（`modules/core/game.py`）

**問題**：`revealed_skills` 係一個只加不減嘅 set。悔棋之後
`action_history` 已經 pop 走，但 `revealed_skills` 冇還原，於是
對手（同 AI）會見到一張從來冇真正打出過嘅卡。更麻煩係 match log
由 `action_history` 重建，所以存檔／重播會同 live game 唔一致。

**決定**：`undo()` 由剩餘嘅 `_action_history` 重算 `revealed_skills`，
唔用 `discard`。

**點解唔用 `discard`**：LB 可以「裝上 → 拆下」，中間有一次移動。
悔棋拆下嗰手之後，之前裝上嗰次仍然在記錄中，所以仍然算已揭示；
要悔到最早嗰次才收返。用 `discard` 會錯。

**連帶改動**：
- `tests/test_modern_ui.py`：舊 assert 寫「悔棋後卡面仍然顯示」，
  改為「悔棋後變回卡背」。
- `README.md`：加「悔棋會一併收回該次揭示」。
- `modules/ui/battle/replay.py`：刪走 `step_backward()` 手動重建
  `revealed_skills` 嗰 4 行（core 而家會做），避免兩個 source of truth。

## 驗證方式

每個分支都跑：

```bash
python3 -m unittest discover -s tests
python3 -m compileall -q modules tests ai tools
git diff --check
```

需要 pygame 嘅測試要用有 pygame 嘅環境；`rainet-python` conda env 有齊。

---

# modern-recursion 專屬決策

以下只記本分支獨有嘅決定同遇過嘅問題。

## 1. 用公開資訊推測敵人身份（`ai/belief.py`）

**問題**：未 `checked` 嘅敵棋，舊 policy 只當「剩餘 Link 數 ÷ 未明棋數」
平均分。即係一隻由開局一路向出口推進嘅棋，同一隻從來冇郁過嘅棋，
機率完全一樣。

**決定**：`FormationBelief` 追蹤三樣公開資訊：

1. **位置對應表**（`_positions`）：identity 而家喺邊格。棋子由 A 行去
   B，identity 就跟住搬。
2. **累積證據**（`_evidence`）：每次敵方移動，按「離自己出口幾遠」嘅
   變化加減，每次上限 ±0.7（`0.25 * progress`）。向出口推進 → Link
   機會上升，但唔會變硬性確定（可以有欺騙）。
3. **精確約束**：已 `checked` 嘅棋身份確定；剩餘 Link 數 = 4 − 我方
   `link_eat` − 敵方 `link_enter`。

**點解唔用「開局陣型先驗」**：寫過 `opening_link_probability`，之後證明
佢恆等於 0.5 —— 70 個陣型正好係 C(8,4) 嘅全部組合。已刪走。

**404 嘅處理**：對方用 404 之後 swap 係秘密，舊位置線索全部失效，
所以清空所有 evidence。

**ZA 嘅處理**：`gamelog` 只記技能名唔記目標，靠盤面 diff 補救。

## 2. 新版技能在評估中嘅處理

**問題**：modern 有 RV、ZA、SB 三個 classic 冇嘅技能，評估要知佢哋
點影響移動。

**決定**：
- **SB**：`_piece_can_reach` 同 `_travel_cost` 都將
  `sb and not sb_captured` 當「仍然可以走兩格」；`sb_captured` 之後
  Virus 完全唔可以普通移動，所以 `_travel_cost` 直接回傳
  `_GOAL_STEP_BUDGET`（等於冇進度）。
- **ZA**：`_legal_actions` 加入 ZA 選項；`_certain_link_capture` 同
  `_action_score` 都會用 `za._destination()` 拎自動落點。
- **RV**：唔加入估算，因為佢係陷阱唔係移動。`rv_unlocked` 只係
  顯示狀態，唔影響規則評估。

**要點**：`_legal_destinations` 快取會反映 SB 嘅限制，所以
`_mobility_value` 同 `_link_attack_risk` 自動正確。

## 3. 葉節點評估加入戰術項（`ai/search_policy.py`）

**問題**：`score_board()` 只計子力同離出口距離，睇唔到即時威脅。

**決定**：`_position_score()` 在 `score_board()` 之上加四項：
- **入門壓力**（權重 45，接近決勝時 300）
- **守門控制**（18）
- **機動性**（3.5）
- **Link 受攻風險**（24）

## 4. 葉節點評估快取（效能）

**問題**：`_link_attack_risk` 喺內層再叫 `board.legal_moves_from()`，
每個節點 O(格數²)。depth 3 一個決定叫咗 150 萬次。

**決定**：`_legal_destinations(game)` 每個葉節點生成一次，兩個方法共用。

**效果**：depth 3 由 6.97s → 2.72s（2.6 倍），節點數同決策完全一樣。

## 5. 防守致命入門（`_lethal_entry_defense`）

**問題**（重現）：對手已入 3 個 Link，仲有一隻帶 LB 嘅 Link 離我方出口
一步。我方可以封 (8,3)，但 policy 揀咗 `sb (7,3)`。

**根因**：
- `sb` 落喺敵方 Link 上係合法（規則寫「任一方棋子」），但**未查明嘅
  SB 棋仍然可以走兩格**，所以完全冇防守作用。
- `_opponent_has_lethal_entry()` 只喺 `_certain_link_capture()` 裡面被
  呼叫，即係只有「已經有已查明敵方 Link 可以食」嗰陣才檢查。其他動作
  純粹比較葉節點分數，而靜態機動性項（sb +61 vs 封鎖 +29.9）蓋過咗輸棋。

**決定**：`decide()` 加 `_lethal_entry_defense()`：如果對手下一手就入門
贏，只喺「真正令 `entry_pressure` 回到 0」嘅動作之中揀分數最高嗰個。

**要點**：`_opponent_has_lethal_entry` 加咗 `('noop',)` sentinel，因為
佢原本假設「已經套用咗我方動作，所以 `game.player` 係對手」。

## 6. 已刪走嘅死 code

- `_action_score` 裡面「己方棋係 `Unknown` 而且行入自己 EXIT」嗰段：
  `observe()` 只遮罩敵人未 checked 嘅棋，己方棋永遠係 Link/Virus。
- `FormationBelief.opening_link_probability`：見上文第 1 節。

## 7. SB 的價值由規則推導（`_sandbox_credit`）

**問題**（重現）：turn 33，modern-recursion 用 `sb` 在自己一隻帶 LB 的
Link 上。葉節點分數 `after SB` 同最佳 move **完全相同**（都係 125.925），
只係搜索深度多 1 手才分出 39.8 vs 40.8。

**根因**：SB 套在自己 LB 棋上，實際係「免費第二張 LB」：

1. 未查明嘅 SB 棋 `sb_captured=False`，**仍然走兩格**
2. `sand_box._apply` 設 `lb.used = False` → **LB 解鎖，可以再裝第二隻棋**

結果可以同時有兩隻 boosted 棋，代價只係一張一次性 SB 卡。而真正代價
係**延遲生效**：隻棋要等吃子亮明身份之後才 `sb_captured = True`，之後
`legal_moves_from` 變 0，永久鎖死。

**第一版修法（已棄用）**：`SB_MOBILITY_DISCOUNT = 0.5`。問題係呢個係
魔術數字 —— 冇解釋點解係 0.5，而且唔區分 Virus 同 Link（兩者鎖定後果
完全唔同）。

**最終修法：由規則推導。** 關鍵規則差異：

| | 吃子後 | 機動性 |
|---|---|---|
| LB Virus | `lb` 保留 | 12 |
| **SB Virus** | `sb_captured=True` | **0** |
| LB Link | `lb` 保留 | 12 |
| **SB Link** | `sb_captured=True` | **4** |

即係 **LB 嘅 boost 捱得過吃子，SB 嘅 boost 會被第一次吃子消耗**。所以
一個 boost 值幾多，取決於「用完之後仲剩幾多」：

```python
@staticmethod
def _sandbox_credit(board, piece, position, boosted):
  current = len(list(board.legal_moves_from(position)))
  if not current:
    return 0.0
  saved = piece.sb_captured
  piece.sb_captured = True
  try:
    locked = len(list(board.legal_moves_from(position)))
  finally:
    piece.sb_captured = saved
  return (8.0 + 2.0 * boosted) * (locked / current)
```

直接問棋盤「鎖定之後仲有幾多步」，再按比例保留 LB 嘅分。冇 `0.5`、
冇 `if piece.name == 'virus'` —— 將來改規則（例如 SB 鎖定方式改咗）
呢個數會自動跟住變。

**量到嘅結果**：SB Virus credit 1.00、SB Link credit 6.33、LB credit
17.00。

**同一張卡，價值取決於鎖住誰**：
- SB 落**敵方已查明**嘅 Virus → 永久鎖死，係武器（SB gain +inf）
- SB 落**自己**嘅 Virus → 同樣永久鎖死，係自傷

**驗證**：
- depth 2/3/4 掃 4 局，**SB 落自己 Virus 全部消失**（之前 depth 4 仍有）
- **VC 揭明敵方 LB Virus 之後，下一手仍然會 SB 它**（`sb (5,4)`）—— 武器
  仍然保留
- 兩個新 test：
  - `test_sand_box_credit_follows_what_survives_a_capture`（credit 順序
    `sb_virus < sb_link < lb_link`）
  - `test_recursion_sand_boxes_a_revealed_enemy_virus_to_lock_it`
  - `test_recursion_does_not_sand_box_its_own_boosted_virus`

**注意**：`classic-recursion` 嘅 `search_policy.py` 同本分支完全相同，
所以改動亦同步過去（classic 冇 SB 技能，對 classic 玩家係 no-op）。

## 8. FormationBelief 嘅推論性質（結論）

呢節記錄對 `ai/belief.py` 行為嘅實際量測結果，唔係改動。

### 開局係均勻 0.5，因為對稱

規則只要求「4 Link + 4 Virus 任意排列」，冇規則偏袒任何陣型，所以最大熵
先驗就係喺 70 個陣型（= C(8,4) 全部組合，`formations.txt` 已核對相等）
上均勻分佈。

均勻分佈喺每個陣型上，數學上必然導致每個位置嘅邊際機率 = k/n：

    C(n-1, k-1) / C(n, k) = k / n

| 未明棋 n | 剩餘 Link k | 每個位置 |
|---|---|---|
| 8 | 4 | 4/8 = 0.5 |
| 7 | 3 | 3/7 = 0.4286 |
| 5 | 2 | 2/5 = 0.4 |

所以「開局 0.5」唔係 bug，係誠實：開局嗰刻真係唔知邊隻係 Link。

### 確認身份會排除陣型

`_update_probabilities()` 用 `combinations(unknown, required_links)` 列出
所有可能分配：

| 情況 | 可能分配數 |
|---|---|
| 開局 | 70 = C(8,4) |
| VC 揭明一隻 Link | 35 = C(7,3) |
| 吃掉一隻 Link（`link_eat=1`） | 35 = C(7,3) |

即係**確實有陣型被排除**。但排除之後，如果冇位置證據，剩餘棋仍然
對稱 → 全部同一個值（3/7），唔係「每隻唔同」。

### 真正令機率唔均勻嘅係移動證據

`_evidence` 係按**身份（identity）**記錄，唔係按位置。`_positions` 令
identity 跟住棋走：

    (4,1) -> (1,1)   evidence=0.750   ← 棋搬到 (4,1)，identity 仍係 (1,1)

實測（藍方一路推進同一隻棋）：

| 步 | 位置 | evidence | Link 機率 |
|---|---|---|---|
| 開局 | — | 0 | 0.5000 |
| 1 | (2,1) | 0.250 | 0.6225 |
| 2 | (3,1) | 0.500 | 0.7311 |
| 3 | (4,1) | 0.750 | 0.8176 |

手算核對：權重 `weight = exp(Σ evidence × (±1))`，
「(4,1) 係 Link」嘅分配 `lw = +0.75` → `w = 2.117`；
唔係 Link 嘅 `lw = -0.75` → `w = 0.472`。
加總後 `74.10 / 90.63 = 0.8176`，同 belief 輸出一致。

### 404 會清空 evidence（刻意保守）

對方用 404 → swap 係秘密（唔知有冇換、換咗邊兩隻），舊嘅位置線索
全部失效 → `_evidence` 清空，機率回到 0.5。

如果保留舊 evidence，就會將「呢隻棋一路推進」嘅證據錯套落交換後嘅
另一隻棋。所以清空係正確嘅。

### 未用到嘅訊號（将来可改進）

- **吃子行為**：一隻棋吃咗子 → 佢更可能係 Virus（Virus 嘅工作係吃 Link）。
  而家只係用 `link_eat`／`link_enter` 做數量約束，冇用「呢隻棋剛吃子」
  做直接推論。
- **SB 標記**：`sb`／`sb_captured` 完全冇用於 belief。
- **`lb` 標記**：只有 0.15 嘅弱加成。

### 同其他部分嘅關係

`StepRaceEvaluator`（`modules/rl/strategy.py`）嘅 `_role_weights()` 接受
optional `belief`，所以入門壓力、移動路線評估、捕捉風險全部用 belief
嘅 Link 機率而唔係均勻分佈。`modern-rl` 嘅 `ModernDuelEnv` 每個 step
都 `update_belief()`。

## 9. 由步數理論導出嘅兩項改動，同仍留低嘅魔術數字

### 已套用（由文檔推導，唔係猜）

**A. 技能步數差（`_skill_cost`）**

原本所有技能一律罰 0.5，文檔明確列出每個技能嘅步數差：

| 技能 | 步數差 |
|---|---|
| LB 裝 | **0** |
| LB 卸 | **-2** |
| FW | -1 |
| VC | -1 |
| RV | -1 |
| ZA | 通常 **+1**（-1~+1） |
| SB | -1 |
| 404 | 位置相關，極限 ±12 |

改為讀取即時技能狀態（LB 裝／卸分開），並按文檔嘅步數差定價。404 係
位置相關，文檔只講「極限約 12」，所以仍然用通用值 1。

**B. 場風權重（`_field_wind_weight`）**

文檔第 5 章：`w:(1-w) = a(a+b) : x(8-a-b)`，其中
- `a` = 敵方剩餘 Link 數
- `x` = 我方剩餘 Link 數
- `a+b` = 敵方在場棋子數

三個數都由公開計分器同可見盤面得出，唔讀隱藏身份。`w` 係吃子權重，
`(1-w)` 係進門權重。開局 `w=1`（進門權重 0），敵方失 Link 同棋子後
`w` 下降（實測 1.0 → 0.667 → 0.625 → 0.333）。

`_position_score` 嘅入門壓力項改為乘以 `(1-w)`。

**驗證**：兩個新 test 覆蓋 cost 表、wind 權重、以及 wind 對隱藏身份
不變（Link 同 Virus 得出同一數）。防守致命入門嘅 test 仍然通過。

### 仍然留低嘅魔術數字（C）

以下數字**冇文檔依據**，係前人調出嚟嘅。除非有實測數據支持，唔建議動。

`ai/search_policy.py` 嘅 `_position_score`：

| 數字 | 用途 | 文檔依據 |
|---|---|---|
| 45 / 300 | 入門壓力權重（接近決勝時 300） | 無 |
| 18 | 守門控制權重 | 無 |
| 3.5 | mobility 權重 | 無 |
| 24 | Link 受攻風險權重 | 部分：文檔「勝勢判定 6*L比分 + ΔS > 24」係另一個 24，唔係呢個 |
| 8.0 | 每個 boosted 棋嘅 mobility 基礎分 | 無 |
| 2.0 | 每個額外落點嘅 mobility 分 | 無 |
| 0.25 | 非 boosted 棋嘅每落點分 | 無 |
| 0.5 | Link 受攻風險嘅支援折扣 | 無 |

`modules/rl/strategy.py`（`modern-rl` / `classic-rl`）：

| 數字 | 用途 | 文檔依據 |
|---|---|---|
| 6 | `link_score_weight` | ✅ 文檔「6*L比分」 |
| 24 | `winning_step_margin` | ✅ 文檔「24（20-26）」 |
| 4.0 | `capture_risk_weight` | 無 |
| 1.5 | `server_pressure_weight` | 無 |
| 3.0 | `server_gate_weight` | 無 |
| 3.5 | `mobility_weight` | 無 |
| 24.0 | `link_risk_weight` | 無（同上面 24 無關） |

### 文檔數字驗證結果

我用 BFS 重算過文檔嘅 SL / SV 表，全部吻合：

- SL（一至八號位）：`7, 6, 6, 5, 5, 6, 6, 7` ✓
- SV（8×8）：全部吻合 ✓
- 陣型結論：`vvllllvv` SL=22 SV=24.75、`llvvvvll` SL=26 SV=21.75 ✓

**但有一處對唔上**：文檔講 `8/15 < w < 8/13` 區間最優係 `LVVLLVVL`，
我算到呢個陣型從來唔係最優（`vlvllvlv` 一直最優到 w=0.615，然後
直接跳去 `llvvvvll`）。文檔嘅交叉點 8/15 同 8/13 我算到，但中間嗰個
陣型實際唔會贏。可能係文檔作者漏咗某個約束，或者我漏咗「L 分散」嘅
額外好處。

## 10. ZA 的步數差由「實際到達咩格」推導

**問題**：文檔嘅技能步數差表寫「ZA 通常 +1 步」，我照抄做 `_skill_cost`
回傳 -1。但 ZA 會喺「第一個敵棋」同「三格」停下，所以佢嘅落點**好多時
就係普通移動都去到嘅格**。

**實測**：58 個合法 ZA 位置之中，**16 個（28%）**落點係普通移動可達。

**後果**：`-1` 令 AI 白白浪費一張一次性技能卡。重現：黃棋喺 (2,2) 帶 LB，
ZA 落 (1,2)，而 (1,2) 本來就係合法移動 —— AI 仍然揀 ZA。掃 58 個位置，
AI 揀咗 31 次 ZA，其中 **4 次**係咁浪費。

**決定**：`_skill_cost` 問棋盤「ZA 嘅落點係唔係普通移動都去到」：
- 去到新格 → -1（真係賺一步）
- 只去到普通移動都去到嘅格 → +1（浪費卡）

**驗證**：修正後掃同一批位置，**33 次 ZA 選擇，0 次浪費**。
新 test `test_za_cost_depends_on_what_it_reaches` 鎖住兩個方向。

## 11. 未用技能嘅「期權價值」（`_skill_option_value`）

**問題**（你提出）：ZA 係一次性技能。用咗就冇咗之後嘅「穿 FW 吃棋」同
「逃脫追兵」兩個專用戰術。但 `_position_score` **完全唔計「未用技能」嘅
價值**：

```
_position_score 有 ZA 未用 : 0.0
_position_score 有 ZA 已用 : 0.0

spend lb   -> delta +0.00
spend fw   -> delta +0.00
spend vc   -> delta +0.00
spend 404  -> delta +0.00
spend za   -> delta +0.00
spend sb   -> delta +0.00
```

所以搜索比較「用 ZA」同「留住 ZA」時，兩邊都係 0 -> **機會成本睇唔到**，
ZA 只要有少少收益就會被用（實測 turn 8 用 ZA 只贏最佳 move 0.4 分）。

**決定**：`_skill_option_value()` 計「未用 ZA 而家最多可以換到幾多分」：

- 只計**普通移動去唔到嘅格**（`destination in normal` 就跳過）
- 嗰格有敵棋 -> 3.0 分（可以吃到普通移動吃唔到嘅棋）
- 否則 -> 比最佳普通移動近 `k` 步 -> `k * 3` 分

3 分／步係 `score_board` 嘅尺度（一個 Link 行近一格 = +3）。冇新數字：
3 係量出嚟，唔係發明。

**冇遞迴、冇模擬**：只讀盤面（`is_legal` + `_destination` + 距離）。
成本 0.047ms，每次 depth-2 決策由 0.05s -> 0.06s。

**效果**：
- ZA 使用時機由 **turn 8/9 推遲到 turn 23/24**
- **FW 由 20 次 PLACE/REMOVE 循環變成 4 次正常操作**
- 239 tests 全 pass

**未處理**：`_skill_option_value` 目前只計 ZA。LB／FW／VC／404／SB 都係
`used = False` 時 `_position_score` 都係 0（複用型技能冇「一次性」問題，
但 404 同 VC 都係一次性，同上原理可以計，未做）。

## 12. ZA 四種戰術用途與安全路線

使用者指定四種用途：安全進門、受威脅後逃脫、普通移動到不了的已查明
Link（穿牆或三格外），以及全隊被 SB 鎖死而沒有普通走棋時的 forced ZA。
沒有增加技能獎勵分數；查明 Link 的條件及 forced ZA 例外繼續保留。

核對 `docs/` 六份原始資料：

- `原版雷net规则书.pdf`：兩頁圖片，已視覺核對；通常版只有四技能，
  不包含 ZA，不用它推定新版技能規則。
- `白话文版雷net规则（看三遍必会）.docx`：ZA 最多三格、首枚敵棋即停、
  可穿牆，SB 鎖死仍可突進；一次性使用。
- `雷NET完全教程.pdf`：ZA 章節（PDF 第 29–31 頁）列出破壁、冷箭、
  將軍、疾馳與威懾；不能只為一般推進而過早花掉。
- `雷net对战Ver1.39心得（更新中）.pdf`：ZA 章節（PDF 第 20–21 頁）
  強調趕在回防前進攻及穿牆，沒有提供固定使用回合。
- `步数理论-枫毓霜.docx`：理論步數刻意忽略阻擋，適合比較步數，
  不能當成實戰安全路線；技能收益要由後續行動判斷。
- `技能组相性测试Ver1.39-20210413结束.xlsx`：兩張技能組對戰統計表，
  沒有提供 ZA 落點、路線或安全規則，不把勝率硬編成技能權重。

修正：

- 先在 observation 上真正套用 ZA，再檢查落點；因此用到的是原棋子的
  LB／SB 狀態，不再讀空的目的格來猜移動速度。
- search depth 是雙方 ply。扣除 ZA 本身後，後續己方步數為
  `max(0, (depth - 1) // 2)`；例如 depth 5／7 分別容許再走 2／3 手。
- 進門路線透過 Board 的實際 apply／undo 驗證，處理佔格、牆、LB、
  SB 與已知 RV；不靠未知身份的吃子打開路線。
- 路線檢查交替考慮每一個普通敵方回應，敵人可追擊及回防；各個停點也
  檢查已知且未使用的敵方 ZA。其他已知技能回應仍由主搜尋依 skill scope
  納入。本檢查不是對隱藏技能或搜尋深度以外局面的安全保證。
- 用途只是保留候選；最後仍與普通走棋比較。逃脫與吃已查明 Link 不會
  被進門路線的深度限制排除。

備註：第 11 節的 ZA option value 仍在程式中；這次沒有假稱已移除或
 重新調整其定價。FW、VC、404 的其他評估問題亦不是這次改動範圍。

## Recursion 各技能的出手條件

`SkillTactics` 只用當前搜尋節點可見的盤面篩選候選。每一層允許技能的搜尋
都先篩選，再用同一深度的 negamax 與普通走棋比較。遊戲的合法操作不受影響。
這是保守的戰術剪枝，會略過沒有可驗證收益的心理戰，也可能錯過更長的組合。

- **LB** 比較安裝前後的實際落點，計入斜走。Link 正被攻擊時先求安全。
- **FW** 試放後重算敵方合法落點，要能阻止吃子、截斷敵棋所有兩手內的
  空格進站路線，或保護己方 Link 進站前必經的受攻格。舊牆失去作用且有
  其他目標才考慮撤牆。這是局部步數比較，沒有假設每次放牆都能淨賺一步。
- **404** 清除查明只在對手下一手能利用該身份時列入候選。未曝光的
  Link 和 Virus 對調，需要 Link 受攻且沒有安全的普通逃生步，或換位後
  可以在搜尋範圍內安全進站、且其他 Link 沒有同樣的安全進站路線，而原位置做不到。
  LB 留在原格，進站路線按換位後的棋盤算。
- **VC** 查驗會影響末枚 L 或 V 的當下吃子決策，或可接 SB 的敵方 LB 棋。
  沒有 SB 時，只在吃下該棋會達成第四 L 或可能造成第四 V 判負時查驗。
  若已有安全的明 L 可直接吃，先保留 VC。按公開資訊分別推演 L 和 V，分支中的查驗
  會更新其餘棋子的條件機率。移動和查驗後的推測只屬該分支，不回寫實戰。
- **SB** 明 LBV 能立即鎖住。未明棋仍可走兩格，須威脅我方 Link、
  不可直接進站，且估計鎖住 Virus 可減少的走法多於對方取回 LB 後
  可新增的走法。明 L 只有失去加速能阻止進站才考慮。己方 L 轉 SB
  限於差一分且可釋放 LB 給另一枚能藉此直接進站的 L。
- **ZA** 見前述四種用途。全隊有普通走法可吃同一明 L 就保留 ZA。
  深度以雙方合計的手數計算，5 和 7 分別容許出牌後再走 2 和 3 手。
- **RV** 不作一般棋子保護。只把可驗證的 SB 反制或末枚 Virus 守敵方 Exit
  視為技能用途；RV 在吃子後才觸發，詳見下方修訂。

## Recursion 一次性技能時機修正

### ZA：逃脫必須保留安全進站延續

只因 ZA 能把受攻棋子移離原格，並不足以花掉一次性技能。ZA 後落點必須
安全，而且該 Link 在剩餘搜尋深度內有安全進站路線；普通步能否逃到另一個
安全格不再單獨決定 ZA 是否入候選，因為暗棋身份未公開，不能把一般逃步
當成對手必然追吃的依據。深度仍按雙方 ply 計，ZA 後可用的己方回合為
`max(0, (depth - 1) // 2)`。立即吃已查明 Link 與全隊被 SB 鎖死的例外照舊。

### VC：SB 組合採用後驗勝算門檻

VC 用來準備 SB 時，目標必須是敵方 LB 棋、SB 尚未用過，而且根據公開資訊
推算為 Virus 的後驗機率至少 75%（Link 機率不高於 25%，即 Virus 對 Link
至少 3:1）。目標也要正在威脅己方 Link，或位於兩回合內的進站範圍。
一般多數票不足以花 VC。末枚 Link／Virus 的直接吃子風險仍按既有條件處理。

FormationBelief 保留 404 後的身份不確定性，並繼續用公開吃子、進站數及
後續行動更新機率。若我方已吃三顆 Virus，敵方把未知棋走進我方可吃格，
這是有限的「誘餌 Virus」證據，按 2:1 的似然比略提高 Virus 機率；Link
仍可能假裝不怕被吃，因此在尚未吃子前不做確定判定。若真的吃下誘餌，
棋子身份會公開，模型應以實際揭露身份和公開吃子數重新約束其餘未知棋；
誘餌不再能維持偽裝。這項行為證據只在新的敵方普通移動把未知棋送進可吃格
時加入，不會讀取隱藏棋子身份。

### 404：清查明與換位都要改變當前戰術

- **只清查明**：已查明己方棋正受攻，且普通移動沒有安全逃路，對手下一手
  能利用其身份時才入候選。沒有即時利用窗口時保留 404。
- **交換 Link／Virus**：目的格必須不受攻，並且交換後該 Link 能在搜尋深度內
  安全進站，而交換前做不到。若另一枚己方 Link 已有相同安全進站路線，
  不為了換位花 404。受攻 Link 沒有普通安全逃路時，換位可作為救援候選。
- 同種類交換不改變身份配置，僅在交換動作同時清除符合條件的查明狀態時
  才保留。404 的換位不讓 LB 跟棋子移動；RV 仍附在格子上。
- 404 對手動作只提供「有使用過 404」這項公開資訊。FormationBelief 會
  清除既有位置身份證據，再按公開分數及後續行動更新，不會假設知道對手
  交換了哪兩枚棋。

### Virus 吃子風險要按勝負方向計算

第四個 Virus 失敗計數是**吃子方**的敗局條件，包含吃入 Virus 和把己方
Virus 送入自己的 Server。己方 Virus 被對手吃，通常會帶來
分數損失並揭露身份；但若對手已累積三個 Virus 失敗計數，再吃一顆就會輸，
所以把己方 Virus 留在可吃格會形成勝利威懾。評分在對手已吃三顆時反轉，
不再懲罰己方 Virus 受攻；同理，己方已吃三顆對手 Virus 時，攻擊對方
Virus 會受終局級懲罰。少於三顆時，己方 Link 與 Virus 被直接吃的風險
都會扣分。若己方其他棋子能在對手吃子後立即回吃，該格視為有保護，
風險不按免費失子計。這涵蓋 `(1,7) → (2,7)` 移走旁邊棋子，讓 `(1,6)`
Link 暴露給 `(1,5)` LB 棋的局面。

搜尋模擬對手吃 Recursion 棋子的回應時，按該枚棋子的實際身份計分，
因此 Link 和 Virus 都會進入同一個下一手吃子判斷，且第四顆 Virus 的勝負
條件由遊戲核心精確裁定。此判斷隨搜尋遞迴保留，回歸測試覆蓋剩餘深度
0 至 3。

現代版的最後一顆己方 Virus 若帶 LB，且對手的 Virus 失敗計數已達三，只有
己方 404 尚未使用時才把它當成可安全保留的誘餌，讓 VC 後可以用 404
清除查明狀態、避免 VC→SB 立即鎖定。若沒有可用 404，搜尋會允許先用
LB 技能卸下該 Virus 的 LB，避免它成為可被 VC→SB 鎖住的目標；卸下後
仍保有第四顆 Virus 的勝利威懾。

## 三場對戰紀錄揭露的搜尋問題

檢查 `match_logs/20261231_135946_f76c7f.json`、
`match_logs/20261231_140333_c39366.json` 和
`match_logs/20261231_141803_6aba19.json`。三局都是 Yellow 勝出。

- **13:59 對局**：Blue 已吃三顆 Virus，最後仍吃了 `(6,5)` 的未知棋，
  實際是 Virus，直接讓 Blue 輸。FormationBelief 只把棋盤未知棋加入陣型，
  漏掉已進入 Blue Server、仍未查明的 Yellow 棋，於是把三枚棋盤未知棋
  錯算成必定都是 Link。現在機率分配會包括棋盤與隱藏 Server 棋，回放到
  該步時 Recursion 選擇 `VC (6,5)`，不再把可能的第四顆 Virus 當成確定 Link。
- **14:03 對局**：Yellow 在第 85 回合把最後一枚 Link 由 `(1,5)` 送入
  Server，完成第四 Link 勝利。原搜尋將未知棋移入 Server 視為不計 Link
  分數的 `Unknown`，所以深度內沒有正確辨認這條勝利線。現在搜尋會按
  FormationBelief 的 Link 機率分別模擬未知棋進站，並把隱藏 Server Link
  數的勝利機率計入葉節點。用新策略回放第 80 回合後，Blue 保留 `(1,3)`
  的守棋，第 82 回合以 `(1,3) → (1,4)` 阻止 Yellow 進站。
- **14:18 對局**：Yellow 第 67 回合吃掉 Blue 的 Link，和先前隱藏 Server
  的 Link 進站合計完成第四 Link。新模型在第 64 回合改走防守位置，遇到
  Yellow 第 65 回合推進後，第 66 回合撤走 `(3,7)` 的 Blue Link，回放中
  Yellow 已沒有該手的直接吃子。

隱藏 Server 的身份仍然以 FormationBelief 機率處理。已查明入站棋和當前
未結束的勝負由遊戲核心精確處理；未知棋在 Server 的 Link 數會作為分布
參與搜尋，避免將未知入站一律當成 Virus 或忽略它。

## 15:31 對局：機率效用與 Link 防守

檢查 `match_logs/20261231_153119_ca5a57.json`。這局 Blue 曾在第 14、30、40
及 66 回合交換吃子，沒有普遍避免交換。第 56 回合避開 `(6,2) → (7,1)`
也合理，因 Yellow 可由 `(7,0)` 立即回吃，並把 Yellow 的 Link 吃子數從 2
推到 3。

第 88 回合 Blue 有一個合法 SB 目標 `(8,3)`。Yellow 的 Virus 已查明且
剛裝上 LB，下一手可由 `(8,3) → (6,3)` 吃掉 Blue 的 Link，完成第四 Link
勝利。Blue 同時估計 `(2,2)` 的未知棋有 95.3% 是 Link。搜尋確實分開模擬
兩種身份：Link 分支令 Blue 立即獲勝，Virus 分支讓 Blue 送出第三顆 Virus，
Yellow 下一手吃掉 `(6,3)` 的 Link 並獲勝。舊版把兩個終局分支用百萬分數
加權，再和 SB 的原始局面分數比較，單位不一致。

這局不能證明模型害怕交換。整局 Blue 在第 14、30、40 和 66 回合都交換
吃子；第 56 回合避開 `(6,2) → (7,1)` 也合理，Yellow 可由 `(7,0)` 立即
回吃，並把 Yellow 的 Link 吃子數從 2 推到 3。真正的風險是前進行為證據
將 Virus 偽裝成 Link 的可能性估得太低。

用 14 份已完成現代規則對局與 30 場完成的 Recursion 對 Random 自我對弈，校準
局面分數到勝、和、敗機率。另有 10 場因重複局面或行動上限而截斷，已排除。
整場分組留出 9 場驗證，Brier score 為 0.427，log loss 為 0.636；未校準
基準分別為 0.500 與 0.693。這是第一版校準，對手分布仍以 Random 和本機
玩家紀錄為主。
程式以 `P(win) - P(loss)` 作為搜尋效用；未知棋的 Link／Virus 分支先按
FormationBelief 分開推演，再加權合併。當己方已有三顆 Virus，未知棋可能是
第四顆 Virus 的捕捉也會經過這個機率分支，不再直接把整個行動判成必敗。

第 88 回合使用設定的 depth 4 搜尋結果。SB `(8,3)` 估計勝 69.4%、和 0%、敗 30.6%，
效用 `+0.388`；吃 `(2,2)` 估計勝 64.6%、和 0%、敗 35.4%，效用 `+0.291`。
因而模型會優先使用 SB 鎖住已查明 Virus，避免把 Blue Link 留在 Yellow
下一手可吃的位置。這沒有加入針對該座標的例外規則。

當己方已有三顆 Virus 時，未知棋的捕捉使用較高的風險門檻。Link 機率 `p`
的效用是 `(n+1)p - n`，其中 `n` 是目前已吃或進站的己方 Virus 數。
在第四顆 Virus 的局面 `n=3`，只有高於約 75% 才能抵銷立即敗局的代價。
已查明 Link 不受此門檻影響。VC 與 SB 候選仍由 `SkillTactics` 的局面用途
篩選，若它們能改變第四 Virus 或 SB 鎖定的具體延續，就會優先於一般移動。

`tests/test_search_outcome_diagnostics.py` 會重播該局第 88 回合，列印每個候選
行動的估計勝、和、敗機率，並驗證一般 `decision()` 入口選出 `SB (8,3)`。
該測試依賴 `.gitignore` 排除的本機對局紀錄，因此在沒有該紀錄的環境會略過。

重新校準可執行：
```bash
python -m tools.train_outcome_calibration --games 40 --depth 1 \
  --seed 20261231 --max-actions 180 --holdout-fraction 0.2
```
程式會排除重複局面或達到行動上限的未完成對局，並把結果寫入
`ai/outcome_calibration.json`。

### RV：解除 SB 與末枚 Virus 出口陷阱

RV 觸發於敵棋落到陷阱格之後，所以不能保護被吃的棋子。一般敵棋能吃到
己方 Virus，不再足以讓 RV 入候選。保留兩種具體用途：

- 可達陷阱格的敵方 SB 棋會觸發 RV 並清除 SB，RV 可作為針對 SB 的反制。
  是否值得承受該次吃子仍由同深度搜尋比較，不預設每次解除 SB 都有利。
- 當己方只剩最後一顆 Virus，該 Virus 佔據敵方 Exit，且可能的敵方 Link
  能直接走到該格時，可把 RV 放在該 Virus 下作為出口陷阱。敵方若吃掉
  最後一顆 Virus 會達到四顆 Virus 的失敗條件；否則可避開該格。這不是
  一般保護棋子的理由，候選仍須經搜尋比較。

驗證：新增 ZA 安全進站、VC 3:1 門檻、404 後末局誘餌證據、RV 反制 SB、
末枚 Virus 出口陷阱、Virus 吃子方向、Link 回吃保護、缺少 404 時卸下
末枚 Virus LB、對手吃子回應按實際棋子身份計分，以及 h8→h7 會把棋子
送到相鄰 Virus 可吃格的 depth-4 回歸測試。
`rainet-python` 環境下全套 292 項測試通過。

### 12/31 18:24 與 20:44 對局：反走成本與 SB 機制

檢查 `match_logs/20261231_182404_a8f82a.json`（Yellow 勝）與
`match_logs/20261231_204428_c2ae1d.json`（Blue 勝）。

**SB 只鎖已查明的 Virus**：`modules/skills/sand_box.py` 設
`sb_captured = piece.checked`，`board._legal_targets` 只在
`piece.sb and piece.sb_captured and piece.name == 'virus'` 時封鎖走法。
未查明的棋被 SB 後仍有兩格移動，只有已查明的 Virus 才被永久鎖死。
因此 18:24 第 74 回合用 SB 打未查明的 `(1,4)` 擋不住入站，候選篩選拒絕它
是正確的；`_sandbox` 拒絕一步可入站的目標亦正確。
第二局第 26 回合的 404 是救出受 Yellow LB Virus 威脅的 `(3,2)`（無法逃脫），
屬合理防守；第 60 回合的 `lb (1,4)` 在現行程式已不再被選。
反之，己方未查明的 SB 棋可用 RV 解除（`SkillTactics._trap` 會模擬走一步再
走回原地觸發陷阱，已新增測試）。

**反走成本**：《步数理论》以「走出又回到原地」為 Slose = -2（浪費兩步），
並以 ΔS ≈ 24 為勝勢界線；把 [0, 24] 映射到效用 [0, 1] 得一步 = 1/24，
反走 = 2/24。舊版以 `game.gamelog.get(game.turn - 2)` 找上一手，中間有技能
就會漏掉；現在 `_last_own_move` 由 live gamelog 向前找同色上一手 `Move`。
根節點篩選 `_root_screen` 在 `ACTION_LIMITS['move'] = 4` 之前把反走降到最後，
避免它先佔走深度搜尋名額；18:24 第 82 回合因此改走 `(8,5)→(8,7)`，
20:44 第 62–74 回合的來回移動消失。

**fw 放／拆**：18:24 局 fw 在 62 放 `(6,6)`、74 拆、80 放 `(7,6)`、86 拆。
`_wall` 在 `used` 時要求舊牆不再在 `wall_targets` 而另有目標（例如保護
`(8,5)` 的 Virus），所以拆牆合法且分數略高。各次都為當時的威脅而動，未加入
額外限制；第 86 回合拆完後，第 88 回合原本會走回 `(7,6)` 反走，修正後改走
`(6,3)→(6,4)`。第 90 回合 Yellow 已能立即入站，所有候選都無法阻止，屬真實
敗勢，不強改。

測試：`tests/test_ai_policy.py` 新增跨技能反走偵測、根節點篩選降權、反走懲罰
與無其他走法時仍接受反走的測試；`tests/test_skill_tactics.py` 新增 RV 解除
己方未查明 SB 棋的測試。

### 資料依據與限制

- 《雷NET完全教程》第 20–33 頁的技能用法，尤其第 24–25 頁的查毒、
  轉移和換位進門，以及第 32 頁對敵方 LBV 的判斷。
- 《雷net对战 Ver1.39 心得》第 18–22 頁的 404、RV、ZA、SB 及反制。
  《步数理论》提醒要計入後續繞路與使用技能的回合成本。
- 《原版雷net规则书》與《白话文版雷net规则》確認版本差異和時序。
  《技能组相性测试》記錄技能組對戰，沒有逐手決策資料，沒有用勝率當權重。
- 新版未公開的敵技能與 RV 位置仍然未知。VC 後只有當前局面仍符合條件
  才會考慮 SB，對方可拆 LB 或以 404 消除查明。鎖住一顆 V 仍可能吃到
  第四顆 V，SB 不改變勝負條件，鎖住的棋也可能用 ZA。

## 敵方未揭示技能嘅公開後驗（`ai/skill_belief.py`）

**問題**：`game.observe()` 對敵方只保留已揭示／已用過嘅技能
（`modules/core/game.py` 的 `observe()`），所以未揭示技能一律等同「對方
冇帶」。例如：
- 敵方 SB 未揭示 -> `_virus_side_pressure` 當作冇 404 保護；
- 敵方 ZA 未揭示 -> `_skill_option_value` 完全 0，`_threatened` 唔當係威脅；
- 敵方未知技能 -> 搜尋根本唔會考慮敵方用佢作為應手；
- `SkillTactics._remove_last_virus_boost` 只要己方冇 404 就當對面一定有 SB。

但現代規則係 7 選 5。只憑公開資訊（`ruleset.available_skills`、
`selected_count`、`revealed_skills`／已用技能）可以做後驗：
每個與已知技能一致嘅 5 技能組等可能。

**後驗模型**（`SkillBelief(ruleset, present)`）：
- `present` = 已揭示或已用嘅技能名（對己方就係全部已選技能）。
- 未揭示技能數 `missing = selected_count - |present|`，由剩餘池
  `available - present` 均勻抽 `missing` 個，每個組合權重
  `1 / C(|pool|, missing)`。
- modern：0 個揭示 -> C(7,5)=21 個假設，P(每技能)=5/7≈0.7143；
  1 個（例如 `fw`）-> 15 個假設，P(每個未揭示技能)=4/6≈0.667；
  2 個 -> 10 個假設（P=0.6）；5 個 -> 1 個確定假設。
- classic：`selected_count == available`，池抽空 -> 單一確定集合（4 技能），
  `unknown()` 為空，所有機會率 0/1。
- `SkillBelief.probability(skill)` 邊際、`probability_all(skills)` 聯合、
  `unknown()`（0<p<1）、`expected_max(base, per_skill)` 期望最佳值。
- `skill_posterior(ruleset_name, present)` 以 `lru_cache` 快取；
  `create_skill(name)` 造一個暫時嘅新鮮未用技能物件。

**接入位置**（全部只用公開證據 `owner.skills`，作弊測試不變）：
1. `SearchPolicy._search_actions`：先搜已知動作得 `best`；如果仍有
   `skill_plies` 同未到尾，對 `game.player` 嘅每個未知技能（己方冇未知，
   所以只作用於敵方節點）用 `create_skill` 暫時裝入、只取該技能嘅候選，
   用 `_search_action_list` 求該技能下嘅最佳值 `per_skill[s]`，再以
   `posterior.expected_max(best, per_skill)` 加權。只係「逐個未知技能
   搜一次」，唔係 21 次全搜。模擬完會 `pop` 返技能並還原
   `selected_skills`。
2. `SearchPolicy._skill_option_value`：敵方 ZA 未揭示時用
   `P(za 有帶且未用)` 乘 `_za_option`；己方或已揭示 = 權重 1。
3. `SearchPolicy._virus_side_pressure`：敵方未揭示 404 用
   `P(404 可用)`；已揭示用 `used` 判定；classic 當 1。保護值 =
   `1.0 if not piece.lb else can_clear_probability`，分數
   `(300*protected - 24*(1-protected)) * attackers`（即 404 機率令
   「300 保護」同「-24 風險」線性混合）。
4. `SearchPolicy._threatened`：敵方 ZA 未揭示時若後驗仍容許（P>0）就當
   可能威脅；已揭示且 `used` 就唔算；classic 冇 ZA。
5. `SkillTactics._remove_last_virus_boost`：只有當敵方 SB 仍可能有
   （`_skill_available_probability(game, them, 'sb') > 0`）才考慮拆 LB；
   若已揭示 5 個技能而唔包 SB，就保留 LB。
6. `_skill_available_probability(game, owner, skill)`：已有技能物件就
   用 `used`（1/0），否則用後驗 `probability`。

**效能**（開局 Blue depth-2/3/4 決策，counter 係節點數）：

| depth | 接入前 | 接入後 | counter 前→後 |
|---|---|---|---|
| 2 | 0.04s | 0.08s | 148 → 204 |
| 3 | 0.19s | 0.37s | 670 → 1068 |
| 4 | 0.37s | 1.23s | 1344 → 3219 |

倍數約 2–3 倍，主要來自 unknown 技能假設（開局有 7 個未知技能）。
Decision 結果在該局面相同（`lb` 位置相同）。之前 turn 44 實測 depth
2/4/6 = 0.09s/1.36s/16.84s，可接受。

**反事實（VC→SB）**：Blue 啱啱用 VC 查明自己嘅 LB Virus
`(6,3)`，Yellow 已食 3 粒 Virus：
- Yellow 只揭示 `vc`（SB 仍可能，P(SB)=2/3）：Blue 揀 `(8,6)→(8,5)`
  （utility -0.0039）而唔係 `lb (6,3)`（-0.0900）。
- Yellow 揭示 `vc`+`sb`（SB 確定）：Blue 揀 `lb (6,3)`（-0.0624）。
- Yellow 已揭示 5 個技能但冇 SB（SB 排除）：Blue 揀 move（+0.1515）。
即係「未知 SB」唔係當 0，而係當「可能」，足以令 Blue 唔將已查明
Virus 送入 SB 範圍。

**測試**：
- `tests/test_skill_belief.py`：modern 21/15/10/1 假設數、classic 單一
  確定集合、`probability`/`probability_all`/`unknown`/`expected_max`、
  cache identity、`create_skill` 新鮮物件。
- `tests/test_ai_policy.py`：`_skill_option_value` 乘後驗（5/7、0、1）、
  `_virus_side_pressure` 404 機率（5/7 混合、揭示 404=300、排除=-24）、
  `_threatened` 對未揭示 ZA 為可能、揭示 5 技能排除 ZA、ZA 已用、classic；
  `_skill_posterior` 只讀公開技能（兩個隱藏技能組產生同一後驗）；
  VC→SB 未揭示 SB 時 Blue 避開、已揭示 SB 時揀 `lb (6,3)`。
- `tests/test_skill_tactics.py`：末枚 Virus 在 SB 被排除時保留 LB，
  在 SB 可能時拆 LB。
- `tests/test_pve_anticheat.py`：隱藏敵方技能組唔影響後驗、節點數、
  決策同 counter。

**限制**：
- 假設每個一致技能組等可能（冇用對手習慣或對局紀錄加權）。
- 只計「是否帶咗」；冇計對手在該局面用該技能嘅意願（戰術篩選仍由
  `SkillTactics`／`_candidates` 做）。
- `_threatened` 係布林值：未知 ZA 當「可能」唔係機率加權，會偏保守；
  只在影響候選篩選與安全到站判斷時使用。
- `_search_hypothetical_skills` 對每個未知技能分開搜尋，唔會模擬
  「對手同時帶兩個未知技能」嘅組合效應（`expected_max` 以逐技能最佳值
  近似聯合分佈），換取效能。
