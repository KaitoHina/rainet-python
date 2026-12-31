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

# classic-recursion 專屬決策

以下只記本分支獨有嘅決定同遇過嘅問題。

## 1. 用公開資訊推測敵人身份（`ai/belief.py`）

**問題**：未 `checked` 嘅敵棋，舊 policy 只當「剩餘 Link 數 ÷ 未明棋數」
平均分。即係一隻由開局一路向出口推進嘅棋，同一隻從來冇郁過嘅棋，
機率完全一樣。呢個係最大嘅資訊浪費。

**決定**：`FormationBelief` 追蹤三樣公開資訊：

1. **位置對應表**（`_positions`）：identity 而家喺邊格。棋子由 A 行去
   B，identity 就跟住搬。
2. **累積證據**（`_evidence`）：每次敵方移動，按「離自己出口幾遠」嘅
   變化加減，每次上限 ±0.7（`0.25 * progress`）。向出口推進 → Link
   機會上升，但唔會變硬性確定（可以有欺騙）。
3. **精確約束**：已 `checked` 嘅棋身份確定；剩餘 Link 數 = 4 − 我方
   `link_eat` − 敵方 `link_enter`，所以未明棋之中一定要有咁多隻 Link。

**點解唔用「開局陣型先驗」**：我寫過 `opening_link_probability`（70 個
合法陣型每個位置嘅 Link 機率），之後證明佢恆等於 0.5 —— 70 個陣型
正好係 C(8,4) 嘅全部組合，所以每個位置邊際機率一樣。佢已經刪走。
真正嘅先驗就係「均勻分佈」，`_update_probabilities()` 用
`combinations(unknown, required_links)` 直接實現。

**404 嘅處理**：對方用 404 之後 swap 係秘密，舊位置線索全部失效，
所以清空所有 evidence。刻意保守，唔係漏做。

**ZA 嘅處理**：`gamelog` 只記技能名唔記目標，靠盤面 diff 補救：
「消失一格、出現一格」就當係一次移動。

**限制**：evidence 只有「推進方向」一個訊號。計分器變化（食到咩、
入門嘅係 Link 定 Virus）其實係公開資訊、可以直接反推身份，但
`_update_probabilities` 冇用到（只用剩餘 Link 數做約束）。

## 2. 葉節點評估加入戰術項（`ai/search_policy.py`）

**問題**：`score_board()` 只計子力同離出口距離，睇唔到「對方下回合就
入門」、「呢隻 Link 被兩隻棋夾住」呢類即時威脅。

**決定**：`_position_score()` 在 `score_board()` 之上加四項：
- **入門壓力**（權重 45，接近決勝時 300）：`server_entry_pressure` 兩手視野。
- **守門控制**（18）：`server_gate_control`，令 policy 留一隻棋守伺服器
  通道，而唔係全部推前。
- **機動性**（3.5）：LB/SB 帶來嘅額外落點數。
- **Link 受攻風險**（24）：估計每隻己方 Link 被幾多敵棋攻擊、有幾多己方棋支援。

**要點**：呢啲項全部屬於 policy，唔屬於核心規則。核心唔改。

## 3. 葉節點評估快取（效能）

**問題**：`_link_attack_risk` 喺「每個目標格 × 每個棋」嘅內層再叫
`board.legal_moves_from()`，所以每個節點係 O(格數²)。depth 3 一個決定
叫咗 150 萬次 `legal_moves_from`。

**決定**：`_legal_destinations(game)` 每個葉節點生成一次「有棋嘅格 →
落點 set」，`_mobility_value` 同 `_link_attack_risk` 共用。

**效果**：depth 3 由 6.97s → 2.72s（2.6 倍），節點數同決策完全一樣。
depth 4（UI 預設）由 10.5s → 3 秒級。

**注意**：快取 key 係 `(row, col)`，值係該格棋子嘅落點 set。如果將來
有人喺 `_position_score` 中途改盤面再呼叫呢兩個方法，快取就會過期。
而家冇咁嘅呼叫。

## 4. 防守致命入門（`_lethal_entry_defense`）

**問題**（重現步驟）：對手已入 3 個 Link，仲有一隻帶 LB 嘅 Link 離我方
出口一步。我方明明可以封 (8,3)，但 policy 揀咗唔防守嘅動作。

**根因**：`_opponent_has_lethal_entry()` 只喺 `_certain_link_capture()`
裡面被呼叫，即係只有「已經有已查明敵方 Link 可以食」嗰陣才檢查。其他
動作純粹比較葉節點分數，而靜態機動性項可以蓋過輸棋。

**決定**：`decide()` 加一步 `_lethal_entry_defense()`：如果對手下一手就
入門贏，只喺「真正令 `entry_pressure` 回到 0」嘅動作之中揀分數最高嗰個。

**要點**：`_opponent_has_lethal_entry` 加咗 `('noop',)` sentinel，因為佢
原本假設「已經套用咗我方動作，所以 `game.player` 係對手」；問「而家呢個
局面」時輪到嘅係我方，直接用會問錯邊。

## 5. 已刪走嘅死 code

- `_action_score` 裡面「己方棋係 `Unknown` 而且行入自己 EXIT」嗰段：
  `observe()` 只遮罩敵人未 checked 嘅棋，己方棋永遠係 Link/Virus，所以
  永遠行唔到。120 個決策驗證命中 0 次。
- `FormationBelief.opening_link_probability`：見上文第 1 節。

## 6. SB 的價值由規則推導（與 modern-recursion 共用）

`ai/search_policy.py` 同 `modern-recursion` 完全相同，所以 SB credit
嘅改動（`_sandbox_credit()` 取代原本嘅常數）亦同步到本分支。classic 冇
SB 技能，所以對 classic 玩家係 no-op；保留同步係為咗兩個檔案唔會分岔。

詳細原因見 `modern-recursion` 嘅 `PVE_DECISIONS.md` 第 7 節。

## 7. FormationBelief 嘅推論性質（結論）

呢節記錄對 `ai/belief.py` 行為嘅實際量測結果，唔係改動。`ai/belief.py`
同 `modern-recursion` 共用，所以兩邊結論一樣。

（詳細版見 `modern-recursion` 嘅 `PVE_DECISIONS.md` 第 8 節。）

**要點**：
- 開局每個位置 Link 機率 = **0.5**，因為 70 個陣型（C(8,4) 全部組合）
  均勻分佈，而 `C(n-1,k-1)/C(n,k) = k/n`。
- 確認身份（VC 揭明、吃子計分器）**會排除陣型**：70 → 35。
  但冇位置證據時剩餘棋仍然對稱，全部同一個值（3/7）。
- 真正令機率唔均勻係**移動證據**：`_evidence` 按 identity 記錄，
  `_positions` 令 identity 跟住棋走。實測連推三步 → 0.5 → 0.818。
- **404 清空 evidence** → 回到 0.5（swap 係秘密，舊線索全部失效）。
- 未用到：吃子行為、SB 標記、`lb` 只有 0.15 弱加成。

## 8. 由步數理論導出嘅兩項改動（與 modern-recursion 共用）

`ai/search_policy.py` 同 `modern-recursion` 完全相同，所以技能步數差
（`_skill_cost`）同場風權重（`_field_wind_weight`）亦同步到本分支。

classic 冇 ZA / SB / RV，所以嗰幾個 entry 唔會觸發；LB / FW / VC / 404
用文檔嘅步數差。詳細原因同仍留低嘅魔術數字見 `modern-recursion` 嘅
`PVE_DECISIONS.md` 第 9 節。

## 9. ZA 步數差由「實際到達咩格」推導（與 modern-recursion 共用）

`ai/search_policy.py` 同 `modern-recursion` 相同，所以 ZA 成本嘅修正
亦同步到本分支。文檔講「ZA 通常 +1 步」，但實測 28% 嘅 ZA 落點係普通
移動都去到嘅格，flat -1 會令 AI 浪費一次性技能卡。詳細見
`modern-recursion` 嘅 `PVE_DECISIONS.md` 第 10 節。

## 10. 未用技能嘅「期權價值」（與 modern-recursion 共用）

`ai/search_policy.py` 同 `modern-recursion` 相同，所以
`_skill_option_value()` 亦同步到本分支。classic 冇 ZA，所以呢個 helper
喺 classic 會回傳 0，但檔案保持同步。詳細見 `modern-recursion` 嘅
`PVE_DECISIONS.md` 第 11 節。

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
- **ZA** 支援安全進站、逃脫、強吃明 L 和全隊無普通步時突進。全隊有普通走法可吃同一明 L 就保留 ZA。
  深度以雙方合計的手數計算，5 和 7 分別容許出牌後再走 2 和 3 手。
- **RV** 放在可能被吃或截住加速路線的己方 V 下，用於亮明對手或解除 LB。
  避免讓敵方 SB 棋碰到陷阱解鎖。RV 在吃子後才觸發，不能保護被吃的 Link。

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
