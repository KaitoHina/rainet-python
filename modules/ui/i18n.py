"""Presentation strings and the language chosen for the current session."""

from dataclasses import dataclass
import re


LANGUAGE_OPTIONS = (
  ('en', 'English'),
  ('cht', '繁體中文 (CHT)'),
  ('chs', '简体中文 (CHS)'),
)


@dataclass
class UISettings:
  language: str = 'en'
  skill_scope: str = 'all'
  recursion_depth: int = 4
  model_config_kind: str = 'recursion'


STRINGS = {
  'cht': {
    'Play': '開始遊戲', 'Player Guide': '玩家指南',
    'Match Records': '對局紀錄', 'Profile': '玩家資料',
    'Player Profile': '玩家資料', 'Player Name': '玩家名稱',
    'Enter your name': '輸入玩家名稱', 'Save': '儲存', 'Saved': '已儲存',
    'Default name used in new matches (max 10 chars)': '新對局預設名稱（最多 10 字元）',
    'Win Rate': '對戰勝率', 'No games yet': '尚無對局',
    'Settings': '設定',
    'All': '全部', 'Classic': '通常版', 'Modern': '新版',
    'No match records yet': '尚無對局紀錄',
    'Click a record to replay': '點擊紀錄進入重播 · 滾輪捲動',
    'turns': '手', 'Branch': '分支', 'Delete': '刪除',
    'Back to records': '返回對局紀錄', 'Replay': '重播',
    'Language': '語言', 'Click: Link  >  Virus  >  unknown': '點擊：Link → Virus → 未知',
    'Click a square: Link  >  Virus  >  unknown': '點擊格子：Link → Virus → 未知',
    'Random Formation': '隨機陣型', 'NAME': '名稱', 'Name': '名稱',
    'Color': '顏色',
    'SKILLS': '技能', 'LINK': '連結', 'VIRUS': '病毒',
    'Link': '連結', 'Virus': '病毒', 'God': '全視角',
    'Classic uses all four skills': '通常版使用全部四項技能',
    'Click to choose or remove; selection order sets the sidebar': '點擊選取或移除；順序決定技能欄排列',
    'GAME MODE': '遊戲模式', 'OPPONENT': '對手', 'SEARCH DEPTH': '搜尋深度',
    'SETTING': '設定', 'available': '可用', 'START GAME': '開始遊戲',
    'FINISH SETUP': '完成設定', 'INCOMPLETE SETUP': '設定未完成',
    'BACK': '返回',
    'Enter starts when ready  ·  Esc quits': '設定完成後按 Enter 開始 · Esc 離開',
    'Press Enter or click when ready': '準備好後按 Enter 或點擊',
    'PASS TO': '請交給', 'RANDOM': '隨機', 'Random': '隨機',
    'Yellow': '黃方', 'Blue': '藍方', 'Yellow cheat': '黃方透視',
    'Blue cheat': '藍方透視',
    'Classic (four fixed skills)': '通常版（固定四項技能）',
    'Modern (choose five of seven)': '新版（七選五）',
    'Human': '真人', 'Recursion': '遞迴搜尋', 'Trained PPO': '已訓練 PPO',
    'Depth': '深度', 'Move farther': '增加移動距離',
    'Place a wall': '放置防火牆', 'Check a piece': '查驗棋子',
    'Shuffle two': '洗牌兩子', 'Rabbit trap': '兔子陷阱',
    'Rush forward': '向前衝刺', 'Lock a piece': '鎖定棋子',
    'Options': '選項', 'Skills': '技能', 'Hide skills': '隱藏技能',
    'Main menu': '主選單', 'View': '視角', 'Cheat': '透視',
    'on': '開', 'off': '關', 'Undo last action': '撤銷上一步',
    'Redo last action': '重做上一步',
    'Restart game': '重新開始', 'Give up': '認輸',
    'Model config': '模型設定', 'Switch model': '切換模型',
    'No settings yet': '暫無設定', 'No AI opponent': '目前為雙人對戰',
    'Skill search': '技能推演', 'All plies': '每一層可使用技能',
    'Next reply only': '僅對手下一手可使用技能',
    'Turn': '回合', 'wins': '獲勝', 'gave up': '認輸', 'Thinking': '思考中',
    'AI is thinking': 'AI思考中', 'AI uses': 'AI 使用',
    'Moved': '移動', 'Used': '使用', 'Undo move': '撤銷移動',
    'undo': '撤銷', 'cancel to use': '取消使用',
    'Select a ally piece to use LineBoost': '選擇己方棋子使用 LB',
    'Click the red FireWall square to remove it': '點擊紅框防火牆格以撤回放置',
    'Select a square to use FireWall': '選擇格子放置 FW',
    'Select a enemy piece to check': '選擇敵方棋子查驗',
    'Select 2 ally pieces to swap': '選擇兩枚己方棋子洗牌',
    'Select an ally piece to place Rabbit Virus': '選擇己方棋子設置 RV',
    'Select a piece with LB to use Sand Box': '選擇有 LB 的棋子使用 SB',
    'Select your piece to rush forward up to 3 squares': '選擇己方棋子向前衝刺最多三格',
    'Swap?': '交換位置？', 'Yes': '是', 'No': '否', 'Cancel': '取消',
  },
  'chs': {
    'Play': '开始游戏', 'Player Guide': '玩家指南',
    'Match Records': '对局记录', 'Profile': '玩家资料',
    'Player Profile': '玩家资料', 'Player Name': '玩家名称',
    'Enter your name': '输入玩家名称', 'Save': '保存', 'Saved': '已保存',
    'Default name used in new matches (max 10 chars)': '新对局默认名称（最多 10 字符）',
    'Win Rate': '对战胜率', 'No games yet': '暂无对局',
    'Settings': '设置',
    'All': '全部', 'Classic': '通常版', 'Modern': '新版',
    'No match records yet': '暂无对局记录',
    'Click a record to replay': '点击记录进入回放 · 滚轮滚动',
    'turns': '手', 'Branch': '分支', 'Delete': '删除',
    'Back to records': '返回对局记录', 'Replay': '回放',
    'Language': '语言', 'Click: Link  >  Virus  >  unknown': '点击：Link → Virus → 未知',
    'Click a square: Link  >  Virus  >  unknown': '点击格子：Link → Virus → 未知',
    'Random Formation': '随机阵型', 'NAME': '名称', 'Name': '名称',
    'Color': '颜色',
    'SKILLS': '技能', 'LINK': '链接', 'VIRUS': '病毒',
    'Link': '链接', 'Virus': '病毒', 'God': '全视角',
    'Classic uses all four skills': '通常版使用全部四项技能',
    'Click to choose or remove; selection order sets the sidebar': '点击选取或移除；顺序决定技能栏排列',
    'GAME MODE': '游戏模式', 'OPPONENT': '对手', 'SEARCH DEPTH': '搜索深度',
    'SETTING': '设置', 'available': '可用', 'START GAME': '开始游戏',
    'FINISH SETUP': '完成设置', 'INCOMPLETE SETUP': '设置未完成',
    'BACK': '返回',
    'Enter starts when ready  ·  Esc quits': '设置完成后按 Enter 开始 · Esc 离开',
    'Press Enter or click when ready': '准备好后按 Enter 或点击',
    'PASS TO': '请交给', 'RANDOM': '随机', 'Random': '随机',
    'Yellow': '黄方', 'Blue': '蓝方', 'Yellow cheat': '黄方透视',
    'Blue cheat': '蓝方透视',
    'Classic (four fixed skills)': '通常版（固定四项技能）',
    'Modern (choose five of seven)': '新版（七选五）',
    'Human': '真人', 'Recursion': '递归搜索', 'Trained PPO': '已训练 PPO',
    'Depth': '深度', 'Move farther': '增加移动距离',
    'Place a wall': '放置防火墙', 'Check a piece': '查验棋子',
    'Shuffle two': '洗牌两子', 'Rabbit trap': '兔子陷阱',
    'Rush forward': '向前冲刺', 'Lock a piece': '锁定棋子',
    'Options': '选项', 'Skills': '技能', 'Hide skills': '隐藏技能',
    'Main menu': '主菜单', 'View': '视角', 'Cheat': '透视',
    'on': '开', 'off': '关', 'Undo last action': '撤销上一步',
    'Redo last action': '重做上一步',
    'Restart game': '重新开始', 'Give up': '认输',
    'Model config': '模型设置', 'Switch model': '切换模型',
    'No settings yet': '暂无设置', 'No AI opponent': '当前为双人对战',
    'Skill search': '技能推演', 'All plies': '每一层可使用技能',
    'Next reply only': '仅对手下一手可使用技能',
    'Turn': '回合', 'wins': '获胜', 'gave up': '认输', 'Thinking': '思考中',
    'AI is thinking': 'AI思考中', 'AI uses': 'AI 使用',
    'Moved': '移动', 'Used': '使用', 'Undo move': '撤销移动',
    'undo': '撤销', 'cancel to use': '取消使用',
    'Select a ally piece to use LineBoost': '选择己方棋子使用 LB',
    'Click the red FireWall square to remove it': '点击红框防火墙格以撤回放置',
    'Select a square to use FireWall': '选择格子放置 FW',
    'Select a enemy piece to check': '选择敌方棋子查验',
    'Select 2 ally pieces to swap': '选择两枚己方棋子洗牌',
    'Select an ally piece to place Rabbit Virus': '选择己方棋子设置 RV',
    'Select a piece with LB to use Sand Box': '选择有 LB 的棋子使用 SB',
    'Select your piece to rush forward up to 3 squares': '选择己方棋子向前冲刺最多三格',
    'Swap?': '交换位置？', 'Yes': '是', 'No': '否', 'Cancel': '取消',
  },
}


def tr(language, text):
  """Translate a fixed UI label; preserve identifiers and player names."""
  return STRINGS.get(language, {}).get(text, text)


def game_message(language, message):
  """Translate legacy core action notices only at the UI boundary."""
  if language == 'en' or not message:
    return message
  match = re.fullmatch(r'(.+?) Removed: fw at (\(\d+, \d+\))', message)
  if match:
    place = '於' if language == 'cht' else '于'
    return f'{match[1]} 撤回放置{place} {match[2]} 的 fw'
  match = re.fullmatch(r'(.+?) (Moved|Used): (.+)', message)
  if match:
    name, verb, detail = match.groups()
    if verb == 'Used':
      detail = detail.replace(' in ', ' 於 ' if language == 'cht' else ' 于 ', 1)
    return f'{name} {tr(language, verb)}：{detail}'
  match = re.fullmatch(r'(.+?) wins(?: \((.+?) gave up\))?', message)
  if match:
    winner, resigned = match.groups()
    return (f'{winner} {tr(language, "wins")}' +
            (f'（{resigned} {tr(language, "gave up")}）' if resigned else ''))
  for suffix in (' Undo move', ' undo LB', ' undo FW', ' undo VC',
                 ' undo 404', ' undo RV', ' undo SB', ' undo ZA'):
    if message.endswith(suffix):
      return f'{message[:-len(suffix)]} {tr(language, "undo")} {suffix.split()[-1]}'
  match = re.fullmatch(r'(.+?) cancel to use (.+)', message)
  if match:
    return f'{match[1]} {tr(language, "cancel to use")} {match[2]}'
  match = re.fullmatch(r'(.+?) is thinking', message)
  if match:
    return f'{match[1]} {tr(language, "Thinking")}'
  return tr(language, message)
