# 2026-11-24 AI 測試版 APK 靜態對照

來源：使用者提供的 `雷net·ai测试版20261124b.apk.1`。這是 Unity IL2CPP Android 封包；以下根據封包內規則文案、程式 metadata 名稱、專案測試及程式碼比對。未在 Android 執行 APK，因此「相符」表示與可讀規則一致，不代表已逐手驗證原生程式。

| 範圍 | APK 文字／metadata | Python 核心 | 結果 |
| --- | --- | --- | --- |
| 棋盤與勝負 | 8×8 主戰場、每方 4 Link + 4 Virus；取得 4 Link 勝、取得 4 Virus 敗 | `modules/core/const.py`、`game.py`、`board.py` | 相符；己方棋子進對方伺服器或吃敵棋分別計數 |
| 模式與回合 | 通常模式固定四卡；新模式七選五；每回合移動或用一張卡 | `modules/core/rules.py`、`game.py` | 相符 |
| LB／FW／404 | LB 可收回再裝；新版 FW 可放在己方棋子格；404 可換或不換且裝備留原位 | `modules/skills/` | 與 APK 操作提示及專案規則文件相符 |
| VC | 只能指定未亮明的敵棋 | `virus_check.py` | 已修正並加入回歸測試 |
| RV | 設在己棋腳下、對敵隱藏；踩入時消耗陷阱、翻面並解除裝備，經過陷阱會改變落點 | `rabbit_virus.py`、`board.py` | 已修正「踩入即消耗」與撤銷還原，加入回歸測試 |
| ZA／SB | ZA 向前最多三格、遇敵停下並可穿敵牆；SB 取代裝備，吃子後亮身份並限制移動 | `zero_day_attack.py`、`sand_box.py` | 已按玩家指定，讓套在已查明棋子上的 SB 立即限制移動；此細節仍未逐步執行 APK 比對 |

APK 規則字串索引：一般規則 `6629`、RV／VC／404／ZA／SB／FW／LB `6715`–`6721`、模式 `6953`–`6954`、新版 FW 操作提示 `7105`。索引只適用這個 APK。

## 尚不能斷言一致的地方

- APK 的 SB 卡面寫「已裝有 SB 以外的終端卡」，專案採用白話文規則的「必須已有 LB」。若原生程式把放在棋子格的 FW 也算成可替換裝備，兩者會有差異；單憑文案無法確認。
- APK 的 FW 卡面寫可放在無棋子格，遊戲內新版操作提示與白話文規則卻明寫可放己方棋子格。專案依後者實作。
- APK 的勝負說明提到「八子全部離場／被 SB 鎖定」；專案還會在當前方沒有普通合法步時判負（ZA 仍可用時除外）。需要原生逐手測試或反編譯 `RainetRules.CheckWinner` 才能確認這是否超出實際規則。

## APK 的 AI 與訓練資訊

封包檔名與 Unity 資源清單中未找到 ONNX、TFLite、PyTorch 權重或訓練記錄；`ScriptingAssemblies.json` 也未見 ML-Agents、Barracuda、Sentis。IL2CPP metadata 有 `RainetAi`、`AiProfile`、`SetDifficulty`、`HardProfile`、`NormalProfile`、`EasyProfile`、`SearchPvs`、`QSearch`、`TTEntry`、`Eval`、`BeliefSamples`，以及 `WMaterial`、`WGate`、`WShownLink` 等評估權重名稱。這些證據較符合「編譯在程式內的搜尋與評估式 AI」。

因此目前沒有可直接取出的已訓練模型，也無法由 APK 還原其訓練流程；不能證明作者完全沒有在開發時調參或使用訓練。APK 也含線上服務網址，線上對局的伺服器端 AI 無法從本機封包判定。
