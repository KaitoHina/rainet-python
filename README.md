# RaiNet AccessBattlers

以 pygame 遊玩的雙人棋盤遊戲。`modules/core/` 與 `modules/skills/` 處理規則，`modules/ui/` 處理畫面與輸入，`ai/` 提供 PvE 對手。規則核心不依賴 pygame。本分支（`classic-rl`）另在 `modules/rl/` 提供通常版（`classic`）的 headless 強化學習環境與 PPO 訓練／評估工具，不改寫遊戲規則。

## 安裝與執行

需要 Python 3.13（本分支的 `requirements.txt` 同時包含 pygame 介面與 PPO 訓練套件）。在專案根目錄選一種方式安裝。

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

主選單可選規則（`classic`／`modern`）與對手（Human、Random、Recursion；有模型時也可選 Trained PPO）。Recursion 可設定搜尋深度，PPO 可選模型。`Rai-Net.py` 的 `GAME_MODE` 只決定首次顯示的規則版本。

主選單底部的「設定／Settings」頁可切換 English、繁體中文（CHT）或简体中文（CHS）。先在「Model config」選擇要設定的模型類型，再調整該類型的設定；這不會改變 Play 頁選定的對手。選擇 Recursion 時可設定搜尋深度和技能推演範圍：「每一層可使用技能」讓雙方在整棵搜尋樹使用技能；「僅對手下一手可使用技能」讓下一手回應可用技能，之後只推演走棋。前者較慢。Random 與 PPO 暫無其他設定。設定儲存在專案根目錄的 `user_data/user_settings.json`，下次啟動會讀取；指令列明確指定的深度或技能推演範圍優先。介面文字、訊息模板與 AI 對手中英文名稱都集中在 `assets/i18n/en.json`、`assets/i18n/cht.json`、`assets/i18n/chs.json`，修改 JSON 即可調整翻譯。

開局時點起始格設定棋子：第一次是 Link，第二次是 Virus，再點一次清空；每種棋各選四顆。點「Random Formation」可產生隨機陣型，點「NAME」可輸入對局名稱（所有文字輸入框皆支援方向鍵與 `Home`/`End` 移動游標、滑鼠或 `Shift`／`Ctrl`/`Cmd+A` 選取、複製／剪下／貼上與復原／重做）。名稱欄下方可選擇黃方、藍方或隨機顏色；換成藍方時，畫面上的起始格也會換成藍方位置。PvP 的第二位玩家使用另一個顏色。

主選單底部可切換「Play」、「Player Guide」、「Match Records」、「Profile」與「Settings」；玩家指南頁目前留空。切回 Play 時，已選的棋子、技能與對手設定會保留。在「玩家資料／Profile」頁可設定並儲存預設玩家名稱至 `user_data/user_profile.json`（下次啟動及開局預設套用），並依 `match_logs/` 統計對 Random 與 Recursion 的對戰勝率。

對局正式結束（含分出勝負或認輸）時，完整棋譜會自動儲存至專案根目錄的 `match_logs/`（已加入 `.gitignore`，不納入 Git）；未結束就按 `Q` 回主選單不會存檔。若在結算畫面按 `Z` 悔棋再重新打到結束，會另存為該場主紀錄的分支子紀錄。在「對局紀錄／Match Records」頁可依規則版本篩選、滾輪捲動、展開／收合悔棋分支與刪除紀錄（刪除主紀錄時會一併刪除其子紀錄），點擊任意紀錄即可進入重播；重播預設還原原人類玩家視角（不劇透未公開資訊），支援上／下一步（`←`／`→` 或按鈕，下一步附帶動畫）、切換視角（`V`）與透視（`C`）、展開技能列，以及返回紀錄頁（`Q`／`Esc`）。

新版七選五還要點選五張附圖示的技能卡，點已選卡可取消；選取順序會成為遊戲右側技能列順序。通常版固定使用 LB、FW、VC、404。選好對手後點「START GAME」或按 Enter。PvP 會先顯示交接畫面，再讓第二位玩家選自己的配置；對局中按 `Q` 可回主選單重新選擇。

PvP 選邊設為「Random」時，第二位玩家的設定畫面也會顯示「Random」；兩人完成開局設定後才抽出黃方與藍方。

## 規則與操作

每方各有 4 個 Link 和 4 個 Virus。普通移動為上下左右一格，走到敵棋所在格可吃子。吃掉或送入對方伺服器的 Link 合計 4 個即勝；Virus 合計 4 個則敗。完整對照及新增技能說明見 [可切換規則版本](docs/RULESETS.md)，原文見 [白話文規則](docs/白话文版雷net规则（看三遍必会）.docx)。

| 版本 | 技能 | FW 放置 |
| --- | --- | --- |
| `classic` | LB、FW、VC、404，全部可用 | 空格 |
| `modern`（Ver 1.32） | 七選五，預設 LB、FW、SB、ZA、404 | 空格或己方棋子所在格 |

滑鼠先點己方棋子，再點目的地移動。右下角「Skills」可展開或收起技能列；展開後點技能格，再點目標使用技能。右上角「Options」可回主選單、開啟視角與透視子選單、悔棋、重做、重開及認輸；視角、透視與模型設定會向左展開子選單，選取後面板仍保持開啟，只有主選單會離開對局；對 AI 悔棋會盡量撤回雙方各一手。勝利或認輸後會留在棋盤，並自動切到 god 視角及展開雙方技能；仍可手動回主選單。ZA 只需選己方棋子，會自動向前突進最多三格，遇首個敵棋則吃子並停下。新版對手尚未使用的技能顯示卡背；使用過的技能在本局持續顯示卡面，悔棋會一併收回該次揭示。SB 棋子顯示閉鎖標記；被 RV 驅散 SB 後改為顯示開鎖標記，直到對局結束或被 404 清除。RV 對設置方可見，對敵方隱藏。

對局右上角「Options → Model config」會向左展開設定：Recursion 可即時調整深度與技能推演範圍；這些局內調整只影響目前對局，不會儲存到 `user_data/user_settings.json`。「Switch model」再展開清單，可在不重開對局的情況下切換 Random、Recursion 或現有的 PPO 模型。棋盤、分數、技能使用狀態與悔棋紀錄會保留；若 PPO 模型的規則或技能組不相容，畫面會顯示原因並維持原對手。此處暫不切換 PvP。Random 與 PPO 的其他設定目前留空。

選取 LB、VC、SB、RV 或 ZA 時，紅框標示目前可用的棋子；FW 已放置時，選取 FW 會標出牆格，點該格即可撤除。

### 按鍵操作

| 按鍵 | 功能 |
| --- | --- |
| `Q` | 結束當前對局，回到開局主選單重新選棋子、技能與對手。 |
| `Z` | 悔棋；對 AI 時會盡量撤回雙方各一手。 |
| `X` | 重做上一步（恢復剛撤銷的行動）。 |
| `R` | 重開目前對局，使用相同的玩家與開局設定。 |
| `V` | 切換可用視角。 |
| `C` | 開關 god 視角；展開技能列後可查看雙方技能。 |
| `B` | 在終端印出棋盤。 |
| `I` | 在終端印出行動紀錄；一般視角不列出對手未公開技能。 |
| `Backspace` | 清空終端輸出。 |
| `Enter` | 開局設定完成後開始對局。 |
| `Esc` | 在開局或交接畫面離開遊戲。 |

### 棋盤座標

對局訊息和終端行動紀錄使用固定棋盤座標 **`(row, col)`**。`row=0` 是棋盤最上方，往下增加到 `9`；`col=0` 是最左方，往右增加到 `7`。切換藍方視角只會翻轉畫面，訊息中的數字不變。例如黃方左下起始格是 `(8, 0)`，向前走一格會顯示 `(8, 0) → (7, 0)`。

下圖以黃方視角列出完整棋盤座標與預設開局位置。每列左側是 `row`，欄標題是 `col`；`?` 表示開局棋子位置（棋種依玩家選擇），`-` 是空格，`#` 是不可進入的邊界，`Y` 和 `B` 分別是黃方與藍方的 Exit。Exit 是棋盤上的可佔格。

```text
黃方視角
          col →  0 1 2 3 4 5 6 7
               ┌─────────────────┐
row  0         │ # # # Y Y # # # │
     1         │ ? ? ? - - ? ? ? │
     2         │ - - - ? ? - - - │
     3         │ - - - - - - - - │
     4         │ - - - - - - - - │
     5         │ - - - - - - - - │
     6         │ - - - - - - - - │
     7         │ - - - ? ? - - - │
     8         │ ? ? ? - - ? ? ? │
     9         │ # # # B B # # # │
               └─────────────────┘
黃方伺服器：[]
藍方伺服器：[]
```

開局格下方的 `a1` 等字母數字名稱也固定以黃方視角標示：由左至右是 `a` 至 `h`，由下至上是 `0` 至 `9`。因此 `a1` 對應 `(8, 0)`，`e7` 對應 `(2, 4)`；遊戲內棋步一律顯示 `(row, col)`。

### 指令列、程式呼叫與測試

使用指令列切換規則與對手，無須修改原始碼：

```bash
python -m tools.play --ruleset classic --opponent human
python -m tools.play --ruleset modern --opponent human
python -m tools.play --ruleset modern --opponent recursion --depth 2 --skill-scope all
python -m tools.play --ruleset modern --skills lb,fw,rv,za,sb --opponent random
python -m tools.play --ruleset classic --opponent model \
  --blue-model ai/models/rainet_material_selfplay_100k.zip
```

`--opponent human` 是 PvP，`recursion`、`random` 或 `model` 是 PvE；`--ruleset`、`--opponent`、`--depth` 與 `--skill-scope all|reply` 會預選主選單選項，仍可在畫面切換。未指定規則與對手時為 `classic`、`recursion`；未指定深度或技能推演範圍時讀取 `user_data/user_settings.json`，沒有設定檔則使用深度 4 與 `all`。`--skills` 可固定 AI 技能組，並在人類玩家的畫面預選這五張卡；若在選單切到不相容的規則版本，該預設技能組不會套用。

建立玩家時的參數依序為 `ruleset, name, color, pieceInit, selected_skills`；`selected_skills` 可省略，名稱不需要時傳入 `None`。例如：

```python
from modules.core.player import Player
from ai.recursion import Recursion

yellow = Player('modern', 'Okabe', 'yellow', 'llllvvvv',
                ('lb', 'fw', 'vc', 'rv', 'za'))
blue = Recursion('modern', 'Daru', 'blue', 'vvvvllll',
                 ('lb', 'fw', 'sb', 'za', '404'), depth=2)
```

測試（含無視窗的 pygame 操作）：

```bash
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m unittest discover -s tests -q
```

## 強化學習環境（通常版）

`RaiNetEnv` 是建立在 `Game` 之上的獨立 adapter，不會 import pygame，也不要求安裝 Gymnasium 或 NumPy。介面接近 Gymnasium：

```python
from modules.rl import RaiNetEnv

env = RaiNetEnv(control_color=None, max_steps=512)
observation, info = env.reset(seed=7)

while True:
    mask = env.action_mask()
    legal_actions = [i for i, allowed in enumerate(mask) if allowed]
    if not legal_actions:
        break
    action = legal_actions[0]
    observation, reward, terminated, truncated, info = env.step(action)
    if terminated or truncated:
        break

env.close()
```

### 訓練與評估通常版 PPO 模型

```bash
# 純 PPO 自我對弈（從零開始訓練）
python tools/train_rl.py --ruleset classic --opponent self-play \
  --eval-opponent self-play --timesteps 200000 --tactical-starts 0.6 \
  --exposure-cost 0.15 --device gpu \
  --output ai/models/rainet_classic_gate_200k --eval-episodes 60

# 續訓既有模型
python tools/train_rl.py --timesteps 50000 --opponent self-play \
  --eval-opponent self-play --device gpu \
  --resume-model ai/models/rainet_classic_gate_200k.zip \
  --output ai/models/rainet_classic_gate_continued --eval-episodes 60

# 評估既有模型
python tools/evaluate_rl.py ai/models/rainet_classic_gate_200k.zip \
  --opponent self-play --episodes 60 --tactical-episodes 24
```

完整特徵與回饋設計見 [架構說明](docs/ARCHITECTURE.md)。

## 程式結構

- `modules/core/`：`Game` 管理回合、動作驗證、勝負與 undo／redo；`Board` 管理棋盤、移動、吃子、伺服器及同步的 bit masks；`Move` 保存不可變的座標動作。
- `modules/skills/`：各技能繼承 `Skill`，各自判斷合法性、套用及 undo。
- `ai/`：隨機與遞迴搜尋對手、PPO 模型玩家（`rl_player.py`）與統一的對手建立入口；`ai/models/` 存放本機訓練模型，不納入 Git。
- `modules/ui/`：pygame 顯示與遊戲迴圈；`opening/` 放開局選單、文字輸入與下拉元件，`battle/` 放對局輸入、控制選單與重播介面。
- `modules/tactics/`：伺服器進站威脅與守門戰術分析（供各 PvE 模型共用）。
- `modules/rl/`：通常版 headless RL adapter（`environment.py`、`gym_env.py`）、特徵編碼、策略回饋、戰術開局與政策網路。
- `tools/`：`play.py` 啟動對局，`train_rl.py` 與 `evaluate_rl.py` 提供通常版 PPO 訓練與評估。
- `tests/`：核心、規則、AI、介面及通常版 RL 測試。

人類與 AI 都透過 `Game.apply_move()` 或 `Game.apply_skill()` 提交動作。`Game.observe(color)` 提供隱藏敵方未查明棋子的觀測副本。棋盤以 `Square` 為規則狀態來源，80 格 bit masks 供快速佔用查詢。資料流見 [架構說明](docs/ARCHITECTURE.md)。

## Authors

^_*

## Version History

- v2.2.0：加入共用 PvE 戰術分析與反作弊基礎、AI 背景執行緒搜尋與取消、介面翻譯拆分為 JSON、對局紀錄記錄 AI 設定變更，以及 404 遮罩與悔棋揭示修正。
- v2.1.0：新增對局紀錄與逐步重播、玩家檔案（含對 Random／Recursion 勝率）、重做（X）、文字輸入框編輯，以及視角／模型子選單與模型設定保存。
- v2.0.0：重整遊戲核心與介面，加入 `classic`／`modern` 規則、PvE／PvP 開局選單、Recursion 對手及 English／CHT／CHS 介面。
- 1.3：新增 `animateMove` 動畫。
- 1.1：加入不使用技能的 Random AI（Okabe）。
- 1.0：早期正式版本。
- 0.1–0.9：初版、錯誤修正與效能改善；詳見[原專案提交紀錄](https://github.com/GodLightdesu/Rai-Net/commits/main/)。

## To do

- [x] 列出一般棋子與 LB 棋子的合法移動。
- [x] 實作 LB、FW、VC、404 與悔棋。
- [x] 實作新版 RV、ZA、SB 與悔棋。
- [x] 加入 Random 與 Recursion AI 對手。
- [ ] 撰寫主選單的玩家指南頁面。
- [ ] 規劃並建立共用程式碼的跨平台版本，將現有 Python／pygame 遊戲規則、AI 與介面移植至適合的框架，支援網站、Android APK／AAB、Windows EXE，後續支援 macOS 與 iOS；逐平台驗證操作與發行流程。

## Acknowledgments

Inspiration, code snippets, images source, etc.

[雷net联机对战群](https://tieba.baidu.com/p/7218028207)

[Coding Spot](https://www.youtube.com/watch?v=OpL0Gcfn4B4&t=15084P)

[Creating a Chess Engine in Python](https://youtube.com/playlist?list=PLBwF487qi8MGU81nDGaeNE1EnNEPYWKY_&si=L7rxLYA93rwiaS)

[Images source](https://github.com/FourProbiotics/RainetByCCC/blob/mybranch/assets/resources/Texture/Tex1.png)
