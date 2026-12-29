"""Player profile menu page storing player identity under user_data/."""

from __future__ import annotations

import pygame as py

from ..i18n import tr
from ..preferences import MAX_PROFILE_NAME_LENGTH, UserProfile, save_profile
from ..text import name_font


PANEL = (27, 44, 69)
CARD = (21, 35, 57)
TEXT = (243, 246, 250)
MUTED = (157, 174, 196)
LINK = (99, 208, 236)
ACCENT = (244, 193, 72)
SUCCESS = (126, 236, 204)

PROFILE_AVATAR_CENTER = (375, 224)
PROFILE_AVATAR_RADIUS = 48
PROFILE_NAME_RECT = py.Rect(195, 344, 360, 48)
PROFILE_SAVE_RECT = py.Rect(285, 424, 180, 46)


class ProfilePage:
  """Manage editable player profile fields (starting with player name)."""

  def __init__(self, profile: UserProfile | None = None, path=None):
    self.profile = profile if profile is not None else UserProfile()
    self.path = path
    self.draft_name = self.profile.name
    self.focused = False
    self.selected_all = False
    self.saved_notice = False

  def focus(self, focused: bool):
    self.focused = bool(focused)
    self.selected_all = bool(focused)
    if focused:
      py.key.start_text_input()
    else:
      py.key.stop_text_input()

  def type_text(self, text: str):
    if not self.focused:
      return
    value = '' if self.selected_all else self.draft_name
    self.selected_all = False
    for char in text:
      candidate = value + char
      if char.isprintable() and len(candidate) <= MAX_PROFILE_NAME_LENGTH:
        value = candidate
    if value != self.draft_name:
      self.draft_name = value
      self.saved_notice = False

  def backspace(self):
    if not self.focused:
      return
    new_value = '' if self.selected_all else self.draft_name[:-1]
    self.selected_all = False
    if new_value != self.draft_name:
      self.draft_name = new_value
      self.saved_notice = False

  def save(self) -> str:
    cleaned = self.draft_name.strip()[:MAX_PROFILE_NAME_LENGTH]
    self.profile.name = cleaned
    self.draft_name = cleaned
    save_profile(self.profile, self.path)
    self.saved_notice = True
    return cleaned

  def handle_key(self, key):
    if self.focused:
      if key == py.K_BACKSPACE:
        self.backspace()
        return 'consumed'
      if key == py.K_RETURN:
        self.focus(False)
        return ('saved', self.save())
      if key == py.K_ESCAPE:
        self.focus(False)
        return 'consumed'
      return None
    if key == py.K_RETURN:
      return ('saved', self.save())
    return None

  def click(self, pos):
    if PROFILE_NAME_RECT.collidepoint(pos):
      self.focus(True)
      return 'focus'
    if self.focused:
      self.focus(False)
    if PROFILE_SAVE_RECT.collidepoint(pos):
      return ('saved', self.save())
    return None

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
    shown = self.draft_name or tr(language, 'Enter your name')
    cursor = '|' if self.focused else ''
    display_text = ((self.draft_name + cursor)
                    if self.draft_name or self.focused else shown)
    field_font = name_font(26)
    for size in range(26, 13, -1):
      field_font = name_font(size)
      if field_font.size(display_text)[0] <= PROFILE_NAME_RECT.width - 20:
        break
    field_img = field_font.render(
      display_text,
      True, TEXT if (self.draft_name or self.focused) else MUTED,
    )
    surface.blit(field_img, field_img.get_rect(center=PROFILE_NAME_RECT.center))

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
