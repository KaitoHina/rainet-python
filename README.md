# RaiNet AccessBattlers

以 pygame 遊玩的雙人棋盤遊戲。`modules/core/` 與 `modules/skills/` 處理規則，`modules/ui/` 處理畫面與輸入，`ai/` 提供 PvE 對手。規則核心不依賴 pygame。

## 安裝與執行

需要 Python 3.13。在專案根目錄選一種方式安裝。

使用 uv：

```bash
uv venv --python 3.13
source .venv/bin/activate
uv pip install -r requirements.txt
```

使用 Conda：

```bash
conda create -n rainet-python python=3.13 -y
conda activate rainet-python
python -m pip install -r requirements.txt
```

啟動預設新版 PvE：

```bash
python Rai-Net.py
```

直接執行 `Rai-Net.py` 時，主選單可用第一個下拉選單切換通常版 `classic` 與新版 `modern`；檔案開頭的 `GAME_MODE` 只決定首次顯示的版本。第二個下拉選單選 Human、Random 或 Recursion 對手；`rl` 分支有可用模型時也可選 Trained PPO。第三個下拉選單在 Recursion 時選搜尋深度（1–8），在 PPO 時選模型檔；模型較多時可用滑鼠滾輪捲動。Human 與 Random 的第三欄留空。遊戲開始前可在同一畫面選開局棋子與技能，AI 會自行選合法配置。切換版本時保留棋子排列，並記住各版本已選的技能。

主選單底部的「設定／Settings」頁可切換 English、繁體中文（CHT）或简体中文（CHS）。選擇 Recursion 對手時，此頁也能設定搜尋深度和技能推演範圍：「每一層可使用技能」讓雙方在整棵搜尋樹使用技能；「僅對手下一手可使用技能」讓下一手回應可用技能，之後只推演走棋。前者較慢。Random 與 PPO 暫無其他設定。設定在返回主選單後仍會保留。

對局中的 AI 顯示名稱為 Random「鳳凰院凶真」、Recursion「超級嗨客」及 Trained PPO「菲利斯喵喵」；下拉選單仍以對手類型標示。

點八個起始格設定棋子：第一次是 Link，第二次是 Virus，再點一次清空；某種棋已選滿四顆時會自動跳過該種類。也可點 b1 上方的「Random Formation」一次產生四 Link、四 Virus 的隨機陣型；藍方開局畫面在 b8 下方。點 g1 上方的「NAME」欄可輸入最多七字的對局顯示名稱，藍方則在 g8 下方輸入；點入欄位後可直接打字，Backspace 刪除，Enter 完成輸入。格下方顯示固定棋盤座標。

新版七選五還要點選五張附圖示的技能卡，點已選卡可取消；選取順序會成為遊戲右側技能列順序。通常版固定使用 LB、FW、VC、404。選好對手後點「START GAME」或按 Enter。PvP 會先顯示交接畫面，再讓第二位玩家選自己的配置；對局中按 `Q` 可回主選單重新選擇。

可拖曳視窗邊緣調整大小；改變寬度時高度會按 750:890 比例同步調整，改變高度時寬度也會跟著調整。最小視窗為 525×623，開局畫面、棋盤、文字和動畫會隨視窗等比例縮放。若系統暫時顯示不同的視窗比例，內容仍會完整顯示；空白處的點擊不會觸發棋盤操作。

使用指令列切換規則與對手，無須修改原始碼：

```bash
python -m tools.play --ruleset classic --opponent human
python -m tools.play --ruleset modern --opponent human
python -m tools.play --ruleset modern --opponent recursion --depth 2 --skill-scope all
python -m tools.play --ruleset modern --skills lb,fw,rv,za,sb --opponent random
```

`--opponent human` 是 PvP，`recursion` 或 `random` 是 PvE；`--ruleset`、`--opponent`、`--depth` 與 `--skill-scope all|reply` 會預選主選單選項，仍可在畫面切換。未指定時為 `classic`、`recursion` 與 `all`。`--skills` 可固定 AI 技能組，並在人類玩家的畫面預選這五張卡；若在選單切到不相容的規則版本，該預設技能組不會套用。

建立玩家時的參數依序為 `ruleset, name, color, pieceInit, selected_skills`；`selected_skills` 可省略，名稱不需要時傳入 `None`。例如：

```python
yellow = Player('modern', 'Okabe', 'yellow', 'llllvvvv')
blue = Recursion('modern', 'Daru', 'blue', 'vvvvllll', depth=2)
```

測試（含無視窗的 pygame 操作）：

```bash
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m unittest discover -s tests -q
```

## 規則與操作

每方各有 4 個 Link 和 4 個 Virus。普通移動為上下左右一格，走到敵棋所在格可吃子。吃掉或送入對方伺服器的 Link 合計 4 個即勝；Virus 合計 4 個則敗。完整對照及新增技能說明見 [可切換規則版本](docs/RULESETS.md)，原文見 [白話文規則](docs/白话文版雷net规则（看三遍必会）.docx)。

| 版本 | 技能 | FW 放置 |
| --- | --- | --- |
| `classic` | LB、FW、VC、404，全部可用 | 空格 |
| `modern`（Ver 1.32） | 七選五，預設 LB、FW、SB、ZA、404 | 空格或己方棋子所在格 |

滑鼠先點己方棋子，再點目的地移動；點右側技能格，再點目標使用技能。ZA 只需選己方棋子，會自動向前突進最多三格，遇首個敵棋則吃子並停下。RV 對設置方可見，對敵方隱藏。

對局右上角「Options → Model config」會向左展開設定：Recursion 可即時調整深度與技能推演範圍；「Switch model」再展開清單，可在不重開對局的情況下切換 Random、Recursion 或現有的 PPO 模型。棋盤、分數、技能使用狀態與悔棋紀錄會保留；若 PPO 模型的規則或技能組不相容，畫面會顯示原因並維持原對手。此處暫不切換 PvP。Random 與 PPO 的其他設定目前留空。

### 按鍵操作

| 按鍵 | 功能 |
| --- | --- |
| `Q` | 結束當前對局，回到開局主選單重新選棋子、技能與對手。 |
| `Z` | 悔棋；對 AI 時會盡量撤回雙方各一手。 |
| `R` | 重開目前對局，使用相同的玩家與開局設定。 |
| `V` | 切換可用視角。 |
| `C` | 開關 god 視角；god 視角會顯示雙方技能。 |
| `B` | 在終端印出棋盤。 |
| `I` | 在終端印出行動紀錄；一般視角不列出對手未公開技能。 |
| `Space` | 清空終端輸出。 |
| `Enter` | 開局設定完成後開始對局。 |
| `Esc` | 在開局或交接畫面離開遊戲。 |

### 棋盤座標

公開座標固定以**黃方視角**標示，與目前顯示的視角無關。由左至右為 `a` 至 `h`；由下至上為 `0` 至 `9`。藍方視角只把畫面上下翻轉，座標名稱不變。例如黃方左下的起始棋子在 `a1`，它往前一格是 `a2`；畫面訊息 `e7 → e5` 表示同一顆棋子從 `e7` 走到 `e5`。

程式內部使用 `(row, col)`：`row=0` 是最上方，`row=9` 是最下方；`col=0` 是左方，`col=7` 是右方。因此 `(8, 0)` 對應 `a1`，`(2, 4)` 對應 `e7`。`Move((2, 4), (4, 4)).notation` 是 `e7e5`，畫面顯示為 `e7 → e5`。內部數字 `move_id` 僅供相容舊程式使用。

## 程式結構

- `modules/core/`：`Game` 管理回合、動作驗證、勝負與 undo；`Board` 管理棋盤、移動、吃子、伺服器及同步的 bit masks；`Move` 保存不可變的座標動作。
- `modules/skills/`：各技能繼承 `Skill`，各自判斷合法性、套用及 undo。
- `ai/`：隨機與遞迴搜尋對手、統一的對手建立入口；`ai/models/` 存放本機訓練模型，不納入 Git。
- `modules/ui/`：pygame 顯示與遊戲迴圈；`opening/` 放開局選單與下拉元件，`battle/` 放對局輸入與控制元件。
- `tests/`：核心、規則、AI 及介面測試。

人類與 AI 都透過 `Game.apply_move()` 或 `Game.apply_skill()` 提交動作。`Game.observe(color)` 提供隱藏敵方未查明棋子的觀測副本。棋盤以 `Square` 為規則狀態來源，80 格 bit masks 供快速佔用查詢。資料流見 [架構說明](docs/ARCHITECTURE.md)。
