"""Selectable rule versions shared by the game, UI, and training adapters."""

from dataclasses import dataclass


CLASSIC_SKILLS = ('lb', 'fw', 'vc', '404')
MODERN_SKILLS = (*CLASSIC_SKILLS, 'rv', 'za', 'sb')
MODERN_DEFAULT_SKILLS = ('lb', 'fw', 'sb', 'za', '404')


@dataclass(frozen=True)
class Ruleset:
    name: str
    available_skills: tuple[str, ...]
    selected_count: int
    firewall_on_piece: bool

    def select_skills(self, selected=None) -> tuple[str, ...]:
        if selected is None:
            selected = (CLASSIC_SKILLS if self.name == 'classic'
                        else MODERN_DEFAULT_SKILLS)
        selected = tuple(selected)
        if (len(selected) != self.selected_count
                or len(set(selected)) != len(selected)
                or any(skill not in self.available_skills for skill in selected)):
            raise ValueError(
                f'{self.name} requires {self.selected_count} distinct skills '
                f'from {self.available_skills}'
            )
        return selected


CLASSIC = Ruleset('classic', CLASSIC_SKILLS, 4, False)
MODERN = Ruleset('modern', MODERN_SKILLS, 5, True)
RULESETS = {ruleset.name: ruleset for ruleset in (CLASSIC, MODERN)}


def resolve_ruleset(value='classic') -> Ruleset:
    if isinstance(value, Ruleset):
        return value
    try:
        return RULESETS[value]
    except (KeyError, TypeError) as error:
        raise ValueError('Ruleset must be classic or modern') from error
