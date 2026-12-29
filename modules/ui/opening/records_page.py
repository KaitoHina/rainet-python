"""Scrollable match records list with ruleset filters and undo sub-logs."""

from __future__ import annotations

import pygame as py

from ...core.match_log import (
  delete_match_record,
  group_match_records,
  load_match_records,
)
from ..i18n import game_message, format_template, tr
from ..text import name_font
from .dropdown import _fit_label


PANEL = (27, 44, 69)
SUB_PANEL = (21, 35, 57)
SELECTED = (42, 67, 96)
TEXT = (243, 246, 250)
MUTED = (157, 174, 196)
ACCENT = (244, 193, 72)
LINK = (99, 208, 236)
RED = (235, 53, 65)

FILTER_RECTS = {
  'all': py.Rect(135, 134, 148, 36),
  'classic': py.Rect(301, 134, 148, 36),
  'modern': py.Rect(467, 134, 148, 36),
}
FILTER_LABELS = {'all': 'All', 'classic': 'Classic', 'modern': 'Modern'}

LIST_TOP = 192
ROW_HEIGHT = 76
ROW_GAP = 10
ROW_STRIDE = ROW_HEIGHT + ROW_GAP
VISIBLE_ROWS = 7
MAIN_LEFT = 34
MAIN_WIDTH = 672
SUB_INDENT = 34


class RecordsPage:
  """Manage display, filtering, folding, and deletion of saved match logs."""

  def __init__(self, directory=None):
    self.directory = directory
    self.ruleset_filter = 'all'
    self.expanded_parents: set[str] = set()
    self.scroll_offset = 0
    self.records = []
    self.reload()

  def reload(self):
    self.records = load_match_records(self.directory)
    self._clamp_scroll()

  def visible_rows(self):
    """Return flattened ``(kind, record, sub_count)`` rows under current filter."""
    ruleset = None if self.ruleset_filter == 'all' else self.ruleset_filter
    rows = []
    for root, children in group_match_records(self.records, ruleset=ruleset):
      rows.append(('main', root, len(children)))
      if root.id in self.expanded_parents:
        for child in children:
          rows.append(('sub', child, 0))
    return rows

  def _clamp_scroll(self):
    total = len(self.visible_rows())
    max_offset = max(0, total - VISIBLE_ROWS)
    self.scroll_offset = max(0, min(self.scroll_offset, max_offset))

  @staticmethod
  def _card_rect(index, kind):
    top = LIST_TOP + index * ROW_STRIDE
    if kind == 'sub':
      return py.Rect(MAIN_LEFT + SUB_INDENT, top + 2,
                     MAIN_WIDTH - SUB_INDENT, ROW_HEIGHT - 4)
    return py.Rect(MAIN_LEFT, top, MAIN_WIDTH, ROW_HEIGHT)

  @staticmethod
  def _delete_rect(card):
    return py.Rect(card.right - 40, card.top + (card.height - 34) // 2, 32, 34)

  @staticmethod
  def _toggle_rect(card):
    return py.Rect(card.right - 116, card.top + (card.height - 34) // 2, 68, 34)

  def wheel(self, direction):
    total = len(self.visible_rows())
    if total <= VISIBLE_ROWS:
      return False
    self.scroll_offset = max(
      0, min(self.scroll_offset - direction, total - VISIBLE_ROWS))
    return True

  def click(self, pos):
    """Handle filter, expand/collapse, delete, or replay selection clicks."""
    for key, rect in FILTER_RECTS.items():
      if rect.collidepoint(pos):
        if self.ruleset_filter != key:
          self.ruleset_filter = key
          self.scroll_offset = 0
        return 'filter'

    rows = self.visible_rows()
    shown = rows[self.scroll_offset:self.scroll_offset + VISIBLE_ROWS]
    for index, (kind, record, sub_count) in enumerate(shown):
      card = self._card_rect(index, kind)
      if not card.collidepoint(pos):
        continue
      if self._delete_rect(card).collidepoint(pos):
        delete_match_record(record.id, self.directory)
        self.expanded_parents.discard(record.id)
        self.reload()
        return ('deleted', record.id)
      if kind == 'main' and sub_count > 0 and self._toggle_rect(card).collidepoint(pos):
        if record.id in self.expanded_parents:
          self.expanded_parents.remove(record.id)
        else:
          self.expanded_parents.add(record.id)
        self._clamp_scroll()
        return ('toggle', record.id)
      return ('replay', record)
    return None

  def draw(self, surface, language='en'):
    title_font = name_font(33) if language != 'en' else py.font.Font(None, 36)
    title = title_font.render(tr(language, 'Match Records'), True, TEXT)
    surface.blit(title, title.get_rect(center=(375, 92)))

    hint_font = name_font(17) if language != 'en' else py.font.Font(None, 21)
    hint = hint_font.render(tr(language, 'Click a record to replay'), True, MUTED)
    surface.blit(hint, hint.get_rect(center=(375, 118)))

    for key, rect in FILTER_RECTS.items():
      active = self.ruleset_filter == key
      py.draw.rect(surface, SELECTED if active else PANEL, rect, border_radius=8)
      py.draw.rect(surface, LINK if active else MUTED, rect,
                   2 if active else 1, border_radius=8)
      font = name_font(20) if language != 'en' else py.font.Font(None, 24)
      img = font.render(tr(language, FILTER_LABELS[key]), True,
                        TEXT if active else MUTED)
      surface.blit(img, img.get_rect(center=rect.center))

    rows = self.visible_rows()
    if not rows:
      empty_font = name_font(24) if language != 'en' else py.font.Font(None, 28)
      empty = empty_font.render(tr(language, 'No match records yet'), True, MUTED)
      surface.blit(empty, empty.get_rect(center=(375, 450)))
      return

    shown = rows[self.scroll_offset:self.scroll_offset + VISIBLE_ROWS]
    for index, (kind, record, sub_count) in enumerate(shown):
      self._draw_card(surface, index, kind, record, sub_count, language)

    if len(rows) > VISIBLE_ROWS:
      track = py.Rect(MAIN_LEFT + MAIN_WIDTH + 10, LIST_TOP,
                      6, VISIBLE_ROWS * ROW_STRIDE - ROW_GAP)
      py.draw.rect(surface, PANEL, track, border_radius=3)
      thumb_h = max(24, track.height * VISIBLE_ROWS // len(rows))
      travel = track.height - thumb_h
      offset = travel * self.scroll_offset // (len(rows) - VISIBLE_ROWS)
      py.draw.rect(surface, MUTED, (track.x, track.y + offset, track.width, thumb_h),
                   border_radius=3)

  def _draw_card(self, surface, index, kind, record, sub_count, language):
    card = self._card_rect(index, kind)
    is_sub = kind == 'sub'
    py.draw.rect(surface, SUB_PANEL if is_sub else PANEL, card, border_radius=10)
    border_color = LINK if record.ruleset == 'classic' else ACCENT
    py.draw.rect(surface, MUTED if is_sub else border_color, card, 1,
                 border_radius=10)

    if is_sub:
      cx = MAIN_LEFT + 14
      py.draw.line(surface, MUTED, (cx, card.top - 8), (cx, card.centery), 2)
      py.draw.line(surface, MUTED, (cx, card.centery), (card.left - 4, card.centery), 2)
    else:
      accent_bar = py.Rect(card.left + 2, card.top + 8, 4, card.height - 16)
      py.draw.rect(surface, border_color, accent_bar, border_radius=2)

    delete_rect = self._delete_rect(card)
    toggle_rect = self._toggle_rect(card) if (not is_sub and sub_count > 0) else None
    right_limit = (toggle_rect.left - 10 if toggle_rect is not None
                   else delete_rect.left - 10)
    text_left = card.left + 16
    available = max(60, right_limit - text_left)

    top_font = name_font(19)
    sub_font = name_font(16)
    stamp_font = py.font.Font(None, 20)

    if is_sub:
      turn_label = format_template(language, 'branch_turn',
                                   branch=tr(language, 'Branch'),
                                   turn=tr(language, 'Turn'),
                                   number=record.branch_from_turn)
      headline = turn_label
    else:
      tag = 'MODERN' if record.ruleset == 'modern' else 'CLASSIC'
      headline = format_template(language, 'record_title', tag=tag,
                                 yellow=record.yellow['name'],
                                 blue=record.blue['name'])

    stamp_text = record.created_at[5:16] if len(record.created_at) >= 16 else record.created_at
    stamp_img = stamp_font.render(stamp_text, True, MUTED)
    stamp_x = right_limit - stamp_img.get_width()
    surface.blit(stamp_img, (stamp_x, card.top + 13))

    head_width = max(40, stamp_x - text_left - 8)
    head_img = top_font.render(_fit_label(headline, top_font, head_width),
                               True, TEXT)
    surface.blit(head_img, (text_left, card.top + 10))

    result_text = (game_message(language, record.message) or
                   format_template(language, 'wins',
                                   winner=record.winner_name,
                                   wins=tr(language, 'wins')))
    turns_unit = tr(language, 'turns')
    detail = format_template(language, 'result_line', result=result_text,
                             turns=record.total_actions, unit=turns_unit)
    detail_img = sub_font.render(_fit_label(detail, sub_font, available),
                                 True, MUTED)
    surface.blit(detail_img, (text_left, card.top + 42))

    if toggle_rect is not None:
      expanded = record.id in self.expanded_parents
      py.draw.rect(surface, SELECTED if expanded else SUB_PANEL,
                   toggle_rect, border_radius=7)
      py.draw.rect(surface, LINK if expanded else MUTED,
                   toggle_rect, 1, border_radius=7)
      # Draw triangle + branch count without relying on special Unicode glyphs.
      tx, ty = toggle_rect.left + 15, toggle_rect.centery
      if expanded:
        pts = ((tx - 5, ty - 3), (tx + 5, ty - 3), (tx, ty + 4))
      else:
        pts = ((tx - 3, ty - 5), (tx - 3, ty + 5), (tx + 4, ty))
      py.draw.polygon(surface, TEXT, pts)
      count_img = py.font.Font(None, 24).render(str(sub_count), True, TEXT)
      surface.blit(count_img, count_img.get_rect(
        midleft=(toggle_rect.left + 28, toggle_rect.centery)))

    py.draw.rect(surface, (58, 30, 42), delete_rect, border_radius=7)
    py.draw.rect(surface, RED, delete_rect, 1, border_radius=7)
    cx, cy = delete_rect.center
    py.draw.line(surface, TEXT, (cx - 5, cy - 5), (cx + 5, cy + 5), 2)
    py.draw.line(surface, TEXT, (cx + 5, cy - 5), (cx - 5, cy + 5), 2)
