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

# classic-rl 專屬決策

以下只記本分支獨有嘅決定同遇過嘅問題。

## 1. RL adapter 只做 adapter，唔改規則

**決定**：`RaiNetEnv` 同 `RaiNetDuelEnv` 都係建立喺 `Game` 之上嘅薄層。
合法動作一律由核心決定（`legal_moves()`、`is_skill_legal()`），adapter
唔另外封鎖或放寬任何動作。

**點解**：規則只有一份，改咗核心就兩邊都對。adapter 自己判斷合法性會
分岔，而且會令「mask 話合法但核心拒絕」呢類 bug 難以追。

## 2. 動作表固定，用 mask 表示當前合法性

**決定**：`RaiNetEnv.actions` 係 immutable tuple，涵蓋所有可能動作
（12,880 個），每次 `step` 用 `action_mask()` 表示邊啲而家合法。

**之後加咗**：`CompactActionCodec`（248 個 slot）—— 用「己方棋子序號 ×
相對方向」代替「起點座標 × 終點座標」，令 policy 唔需要記住絕對位置。
舊模型仍然可以用 12,880 個動作嘅原編碼載入。

## 3. potential-based shaping，唔用 raw margin delta

**問題**：最初用 `0.05 * (after - before)` 直接加 margin 變化。margin
冇上下界，一局累積好多細微進展，shaping 總和可以超過 ±1 嘅勝負獎勵。
實測一個 cycle episode 總回報 +2.56，贏棋只有 +0.92 —— policy 學會
「唔好贏，繼續刷 margin」。

**決定**：改用 potential-based shaping：
`0.25 * (gamma * tanh(margin'/24) - tanh(margin/24))`，終局時為 0。

**點解**：potential-based shaping 唔會改變最優策略，而且有界
（[-0.5, 0.5]），無論局幾長都唔會蓋過勝負。

**教訓**：呢個 bug 令第一版模型 0 勝 22 負 18 和，而且所有和局都係
`cycle_detected`。修完之後自對弈變 20 勝 19 負 1 和。

## 4. 反轉上一手要扣分

**問題**：模型學會「一隻棋嚟回行」（`(2,0)→(2,1)→(2,0)`），因為每次
嚟回都賺 margin shaping，而全盤狀態重複偵測捉唔到 —— 對手一直郁，
盤面永遠唔同。

**決定**：加 `reversal_penalty`（預設 0.5），偵測「直接反轉上一手」，
有 streak 最多 ×4。同時 `cycle_penalty` 由 0.5 升到 1.0（cycle 等於輸）。

**點解要 streak**：連續反轉 4 次比反轉一次更明顯係無意義，所以成本遞增。

## 5. 訓練要揀對手

**問題**：`train_rl.py` 原本固定 self-play。兩邊係同一個 policy，冇人
學識防守伺服器通道。對上 Recursion depth 2 輸 19 局之中 16 局係
「敵人 4 隻 Link 進門」，而且**每次輸嗰刻我方兩個 gate 格都係空嘅**。

**決定**：加 `--opponent`（self-play / recursion / recursion-self-play /
random）同 `--recursion-depth`，預設 `recursion-self-play`。

**點解預設混合模式**：`recursion` 令模型見到真防守同真進攻；
`self-play` 令佢繼續對自己進步。兩樣都要。

## 6. 用公開資訊推測敵人身份（`ai/belief.py`）

**問題**：`_role_weights()` 只當「剩餘 Link 數 ÷ 未明棋數」平均分，
所以政策睇唔到「呢隻棋由開局一路向出口行」呢個訊號。

**決定**：加入同 `modern-recursion` 共用嘅 `FormationBelief`，令
`_role_weights` 接受 optional `belief`。`StepRaceEvaluator.update_belief()`
每個 step 餵可見盤面同 `gamelog`。

**效果**：連走三步向出口，Link 機率 0.5 → 0.622 → 0.731 → 0.818。

## 7. 機動性同 Link 風險唔入 `margin()`

**問題**：呢兩項同 `modern-recursion` 嘅 `_position_score` 一樣有用，
但放入 `margin()` 會破壞「裝 LB 係零步」呢個測試鎖住嘅 invariant
（`test_installing_lb_does_not_penalize_all_other_pieces`）。

**決定**：拆出嚟做 `tactical_bonus()`，由 env 用獨立 shaping 項加入。
之後同樣改成 potential-based（`tactical_potential()`），因為 raw delta
累積量可以到 0.86，接近 ±1 嘅勝負獎勵。

## 8. 戰術起點要支援所有合法技能組

**問題**：`prepare_tactical_start()` 直接寫 `skills['lb'].used = True`
同 `skills['vc'].used = True`。新版七選五可以唔揀 LB 或 VC，於是
`KeyError`。

**決定**：改用 `.get()`，`None` 就跳過；而且只在擁有者真有該技能時
才設 `piece.lb = True`（否則會造出真實對局唔可能出現嘅狀態）。

## 9. 已刪走嘅死 code

- `ModernBalancedActionDistribution` / `ModernBalancedMaskablePolicy`：
  classic-rl 用唔到（`TrainedPlayer.__init__` 會拒絕 modern 模型）。
- `TrainedPlayer.decision()` 嘅 modern 分支：永遠執行唔到。
- `ModernActionCodec` 保留 —— `ai/rl_player.py` 要用佢嘅 `size` 分辨
  「呢個係 modern 模型」再給出錯誤訊息。
