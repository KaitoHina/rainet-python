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

# modern-rl 專屬決策

以下只記本分支獨有嘅決定同遇過嘅問題。呢個分支嘅大部分問題都係
訓練過程中實測發現，唔係事先設計。

## 1. 296 個緊湊動作位置

**決定**：`ModernActionCodec` 提供 296 個 policy slot：8 個己方棋子序號
各有 12 種相對移動、8 個 LB、80 個 FW、8 個敵方 VC、28 組 × 2 個 404、
8 個 RV、16 個 SB（己方／敵方各 8）、24 個 ZA（8 個棋子 × 3 種距離）。

**點解**：新版七選五有 7 個技能，用絕對座標會令 policy 要記住位置。
用「棋子序號 × 相對方向」令同一種戰術在任何位置都係同一個 slot。
藍方以翻轉後座標解碼。

## 2. 動作類別正規化（`ModernBalancedMaskablePolicy`）

**問題**：移動有 96 個 slot、FW 有 80 個、LB 只有 8 個。logits 直接比
就會令候選多嘅類別自動佔優。

**決定**：`apply_masking` 時對每組減去 `log(合法數)`，令各組「總機率」
在 logits 相同時相等。`mode()` 先揀最大總機率嘅類別，再揀該類最佳動作。

**要點**：呢個係純 logits 調整，唔係遮罩，冇任何動作被禁止。

## 3. potential-based shaping（最關鍵嘅一次修正）

**問題**：最初用 `0.05 * (after - before)` 直接加 margin 變化。實測
一個 cycle episode 總回報 +2.56，而贏棋只有 +0.92 —— policy 學會
「唔好贏，繼續刷 margin」。

**證據**：第一版模型（m1，100k timesteps）對 modern-recursion depth 2
係 **0 勝 22 負 18 和**，而 18 個和局全部係 `cycle_detected`。

**決定**：改用 `0.25 * (gamma * tanh(margin'/24) - tanh(margin/24))`，
終局為 0。之後 tactical bonus 都同樣改成 potential-based
（`tactical_potential()`），因為佢 raw delta 累積量可到 0.86。

**效果**：m4 對 self-play 由 13 勝 25 負 2 和（m3）變 20 勝 19 負 1 和。

**教訓**：shaping 一定要 potential-based，否則「累積」會蓋過「終局」。

## 4. 反轉上一手要扣分

**問題**：模型學會一隻棋嚟回行，因為每次嚟回都賺 shaping，而全盤狀態
重複偵測捉唔到（對手一直郁，盤面永遠唔同）。

**決定**：加 `reversal_penalty`（0.5，streak 最多 ×4），偵測「直接反轉
上一手」：移動反向、同一格嘅 LB/FW/SB/RV/VC/ZA、同兩格嘅 404。
同時 `cycle_penalty` 由 0.5 升到 1.0（cycle 等於輸）。

## 5. 訓練要揀對手

**問題**：原本固定 self-play。對上 Recursion depth 2 輸 19 局之中 16 局
係「敵人 4 隻 Link 進門」，而且**每次輸嗰刻我方兩個 gate 格都係空嘅**。
self-play 兩邊都唔防守，所以學唔到。

**決定**：加 `--opponent`（self-play / recursion / recursion-self-play /
random）同 `--recursion-depth`，預設 `recursion-self-play`。

## 6. 用公開資訊推測敵人身份（`ai/belief.py`）

**問題**：`_role_weights()` 只當「剩餘 Link 數 ÷ 未明棋數」平均分，
所以政策睇唔到「呢隻棋由開局一路向出口行」呢個訊號。呢個係
`modern-recursion` 有、`modern-rl` 冇嘅最大差距。

**決定**：加入同 `modern-recursion` 共用嘅 `FormationBelief`，令
`_role_weights` 接受 optional `belief`。`StepRaceEvaluator.update_belief()`
每個 step 餵可見盤面同 `gamelog`。

**效果**：連走三步向出口，Link 機率 0.5 → 0.622 → 0.731 → 0.818。

## 7. 機動性同 Link 風險唔入 `margin()`

**問題**：放入 `margin()` 會破壞「裝 LB 係零步」呢個測試鎖住嘅
invariant。

**決定**：拆出嚟做 `tactical_bonus()`，由 env 用獨立 shaping 項加入。
`tactical_shaping` 由 0.009 調到 0.08 —— 因為改成 potential-based 之後
佢比 margin 項弱 9 倍，要調到兩者 per-step std 相同（0.031）。

## 8. 戰術起點要支援所有合法技能組

**問題**：`prepare_tactical_start()` 直接寫 `skills['lb']` 同 `skills['vc']`，
新版七選五可以唔揀，於是 `KeyError`。而且 `defense` 場景無條件設
`piece.lb = True`，會造出「玩家冇 LB 技能但棋子有 lb」呢種唔可能狀態。

**決定**：改用 `.get()`；只在擁有者真有該技能時才設 `piece.lb = True`。

## 9. 已修正嘅文件錯誤

`docs/ARCHITECTURE.md` 原本係 `classic-rl` 嘅原文照抄，講
`RaiNetEnv`、`RaiNetDuelEnv`、`action_features`、
`ContextGuideMaskablePolicy` —— 呢啲喺本分支全部唔存在，仲有 248 個
action slot（實際 296）同「訓練預設 40% 戰術起點」（實際 60%）。
已按實際實作重寫。

## 訓練結果對照（對 modern-recursion depth 2，40 局）

| 模型 | timesteps | 勝 | 負 | 和 |
|------|-----------|----|----|----|
| m1 | 100k | 0 | 22 | 18 |
| m2 | 200k | 6 | 20 | 14 |
| m3 | 300k | 7 | 15 | 18 |
| m4 | 300k | 8 | 23 | 9 |

**觀察**：`ep_rew_mean` 由 -5.11 升到 -0.64 大約用 50k timesteps，
之後 250k 都在 -0.5 ~ -1.4 之間震盪。即係**延長訓練冇明顯幫助**，
要改嘅係 reward 設計或者對手設定，唔係 timesteps。
