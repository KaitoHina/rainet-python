"""Player profile menu page storing player identity under user_data/."""

from __future__ import annotations

import pygame as py

from ...core.match_log import load_match_records, opponent_win_stats
from ..i18n import tr
from ..model_labels import opponent_label
from ..preferences import MAX_PROFILE_NAME_LENGTH, UserProfile, save_profile
from ..text import name_font
from .text_input import TextInputState


PANEL = (27, 44, 69)
CARD = (21, 35, 57)
TEXT = (243, 246, 250)
MUTED = (157, 174, 196)
LINK = (99, 208, 236)
ACCENT = (244, 193, 72)
SUCCESS = (126, 236, 204)
LOSS = (242, 130, 134)

PROFILE_AVATAR_CENTER = (375, 224)
PROFILE_AVATAR_RADIUS = 48
PROFILE_NAME_RECT = py.Rect(195, 344, 360, 48)
PROFILE_SAVE_RECT = py.Rect(285, 424, 180, 46)
PROFILE_STAT_OPPONENTS = ('random', 'recursion')
PROFILE_STAT_CARDS = (
  ('random', py.Rect(105, 616, 260, 144)),
  ('recursion', py.Rect(385, 616, 260, 144)),
)


def _format_win_rate(wins: int, total: int) -> str:
  if total <= 0:
    return '—'
  pct = round(wins * 100.0 / total, 1)
  return f'{int(pct)}%' if pct == int(pct) else f'{pct:.1f}%'


def _format_record_summary(language: str, wins: int, total: int) -> str:
  if total <= 0:
    return tr(language, 'No games yet')
  losses = total - wins
  if language == 'cht':
    return f'{wins} 勝 {losses} 敗（共 {total} 場）'
  if language == 'chs':
    return f'{wins} 胜 {losses} 败（共 {total} 场）'
  unit = 'game' if total == 1 else 'games'
  return f'{wins}W - {losses}L  ({total} {unit})'


class ProfilePage:
  """Manage editable player profile fields (starting with player name)."""

  def __init__(self, profile: UserProfile | None = None, path=None,
               records_dir=None):
    self.profile = profile if profile is not None else UserProfile()
    self.path = path
    self.records_dir = records_dir
    self.name_input = TextInputState(
      self.profile.name, max_length=MAX_PROFILE_NAME_LENGTH,
    )
    self.saved_notice = False
    self.stats: dict[str, tuple[int, int]] = {}
    self.reload_stats()

  def reload_stats(self) -> dict[str, tuple[int, int]]:
    records = load_match_records(self.records_dir)
    self.stats = opponent_win_stats(records, PROFILE_STAT_OPPONENTS)
    return self.stats

  @property
  def draft_name(self) -> str:
    return self.name_input.text

  @draft_name.setter
  def draft_name(self, value: str) -> None:
    self.name_input.set_text(value)

  @property
  def focused(self) -> bool:
    return self.name_input.focused

  def focus(self, focused: bool):
    self.name_input.focus(focused)

  def type_text(self, text: str):
    if self.name_input.insert_text(text):
      self.saved_notice = False

  def backspace(self):
    if self.name_input.backspace():
      self.saved_notice = False

  def save(self) -> str:
    cleaned = self.draft_name.strip()[:MAX_PROFILE_NAME_LENGTH]
    self.profile.name = cleaned
    self.name_input.set_text(cleaned)
    save_profile(self.profile, self.path)
    self.saved_notice = True
    return cleaned

  def handle_key(self, key, mod: int = 0):
    if self.focused:
      action = self.name_input.handle_keydown(key, mod)
      if action == 'edited':
        self.saved_notice = False
        return 'consumed'
      if action == 'consumed':
        return 'consumed'
      if action == 'submit':
        self.focus(False)
        return ('saved', self.save())
      if action == 'cancel':
        self.focus(False)
        return 'consumed'
      return None
    if key == py.K_RETURN:
      return ('saved', self.save())
    return None

  def click(self, pos, *, select: bool = False):
    if PROFILE_NAME_RECT.collidepoint(pos):
      self.name_input.click_in_rect(
        pos, PROFILE_NAME_RECT, max_font_size=26, min_font_size=14,
        padding=20, select=select,
      )
      return 'focus'
    if self.focused:
      self.focus(False)
    if PROFILE_SAVE_RECT.collidepoint(pos):
      return ('saved', self.save())
    return None

  def drag(self, pos):
    self.name_input.drag_in_rect(
      pos, PROFILE_NAME_RECT, max_font_size=26, min_font_size=14, padding=20,
    )

  def draw(self, surface, language='en'):
    title_font = name_font(33) if language != 'en' else py.font.Font(None, 36)
    title = title_font.render(tr(language, 'Player Profile'), True, TEXT)
    surface.blit(title, title.get_rect(center=(375, 100)))

    # Placeholder avatar badge (extensible for future player icons).
    py.draw.circle(surface, CARD, PROFILE_AVATAR_CENTER, PROFILE_AVATAR_RADIUS)
    py.draw.circle(surface, ACCENT, PROFILE_AVATAR_CENTER,
                   PROFILE_AVATAR_RADIUS, 2)
    initial = (self.draft_name.strip()[:1] or '?').upper()
    avatar_font = name_font(38)
    avatar_img = avatar_font.render(initial, True, TEXT)
    surface.blit(avatar_img, avatar_img.get_rect(center=PROFILE_AVATAR_CENTER))

    label_font = name_font(22) if language != 'en' else py.font.Font(None, 26)
    name_label = label_font.render(tr(language, 'Player Name'), True, MUTED)
    surface.blit(name_label, name_label.get_rect(center=(375, 316)))

    py.draw.rect(surface, PANEL, PROFILE_NAME_RECT, border_radius=10)
    py.draw.rect(surface, LINK if self.focused else MUTED,
                 PROFILE_NAME_RECT, 2 if self.focused else 1,
                 border_radius=10)
    self.name_input.draw(
      surface, PROFILE_NAME_RECT, tr(language, 'Enter your name'),
      max_font_size=26, min_font_size=14, padding=20,
      text_color=TEXT, muted_color=MUTED, caret_color=LINK,
    )

    py.draw.rect(surface, PANEL, PROFILE_SAVE_RECT, border_radius=10)
    py.draw.rect(surface, LINK, PROFILE_SAVE_RECT, 2, border_radius=10)
    save_font = name_font(23) if language != 'en' else py.font.Font(None, 28)
    save_img = save_font.render(tr(language, 'Save'), True, TEXT)
    surface.blit(save_img, save_img.get_rect(center=PROFILE_SAVE_RECT.center))

    hint_font = name_font(18) if language != 'en' else py.font.Font(None, 22)
    hint = hint_font.render(
      tr(language, 'Default name used in new matches (max 10 chars)'),
      True, MUTED,
    )
    surface.blit(hint, hint.get_rect(center=(375, 502)))

    if self.saved_notice:
      status_font = name_font(20) if language != 'en' else py.font.Font(None, 24)
      status = status_font.render(tr(language, 'Saved'), True, SUCCESS)
      surface.blit(status, status.get_rect(center=(375, 540)))

    self._draw_win_rate_cards(surface, language)

  def _draw_win_rate_cards(self, surface, language: str):
    heading_font = name_font(22) if language != 'en' else py.font.Font(None, 26)
    heading = heading_font.render(tr(language, 'Win Rate'), True, MUTED)
    surface.blit(heading, heading.get_rect(center=(375, 586)))

    for kind, rect in PROFILE_STAT_CARDS:
      wins, total = self.stats.get(kind, (0, 0))
      accent = LINK if kind == 'random' else ACCENT
      py.draw.rect(surface, CARD, rect, border_radius=12)
      py.draw.rect(surface, MUTED, rect, 1, border_radius=12)
      py.draw.line(surface, accent,
                   (rect.left + 16, rect.top + 2),
                   (rect.right - 16, rect.top + 2), 3)

      title_text = opponent_label(language, kind)
      title_font = name_font(20)
      for size in range(20, 13, -1):
        title_font = name_font(size)
        if title_font.size(title_text)[0] <= rect.width - 20:
          break
      title_img = title_font.render(title_text, True, TEXT)
      surface.blit(title_img,
                   title_img.get_rect(center=(rect.centerx, rect.top + 32)))

      rate_text = _format_win_rate(wins, total)
      if total <= 0:
        rate_color = MUTED
      elif wins * 2 >= total:
        rate_color = SUCCESS
      else:
        rate_color = LOSS
      rate_font = name_font(36) if total <= 0 else py.font.Font(None, 48)
      rate_img = rate_font.render(rate_text, True, rate_color)
      surface.blit(rate_img,
                   rate_img.get_rect(center=(rect.centerx, rect.top + 80)))

      summary_text = _format_record_summary(language, wins, total)
      summary_font = name_font(17) if language != 'en' else py.font.Font(None, 21)
      summary_img = summary_font.render(summary_text, True, MUTED)
      surface.blit(summary_img,
                   summary_img.get_rect(center=(rect.centerx, rect.top + 120)))
