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
