# Rai-Net Access Battlers

Rai-Net 是以 pygame 呈現的棋盤對戰遊戲。遊戲規則、AI 決策與視窗介面各有自己的模組。

## 執行

安裝 pygame 後，在專案根目錄執行：

```bash
python Rai-Net.py
```

`Rai-Net.py` 預設建立人類黃方與 Recursion 藍方。`Main` 接受兩個玩家物件；傳入兩個 `Player` 可進行 PvP，將其中一方換成 `RamdomMove` 或 `Recursion` 可進行 PvE：

```python
from modules.core.player import Player
from modules.AI.recursion import Recursion
from modules.ui.main import Main

yellow = Player('yellow', 'vvvvllll', name='Human')
blue = Recursion('blue', 'llllvvvv', name='CPU', depth=4)
Main(yellow, blue, view='yellow').Gback()
```

## 程式結構

- `modules/core/`：`Game` 管理回合、合法動作、勝負與復原；`Board` 管理棋盤與同步的佔用 bit masks；`Move` 只保存座標。
- `modules/skills/`：各技能繼承共同的 `Skill` 基底類別，分別處理 `lb`、`fw`、`vc` 與 `404`。
- `modules/AI/`：隨機與遞迴搜尋玩家，決策邏輯分別放在 policy 模組。
- `modules/ui/`：pygame 顯示、輸入與遊戲迴圈。規則核心不依賴 pygame。
- `tests/`：規則、AI、技能、棋盤與 UI 輸入測試。

所有移動與技能都透過 `Game.apply_move()` 或 `Game.apply_skill()` 執行。`Game.observe(color)` 提供隱藏對手未查明棋子種類的觀測副本。棋盤仍以 `Square` 為規則狀態來源，同時維護 80 格的 bit masks 供快速佔用查詢。

## 測試

```bash
python -m unittest discover -s tests -v
```

參見 [架構說明](docs/ARCHITECTURE.md)。
