"""Masked PPO policy with action-type normalization for modern Rai-Net."""

from __future__ import annotations

import torch

from sb3_contrib.common.maskable.distributions import (
    MaskableCategorical,
    MaskableCategoricalDistribution,
)
from sb3_contrib.common.maskable.policies import MaskableActorCriticPolicy

from .action_codec import ModernActionCodec


class BalancedActionDistribution(MaskableCategoricalDistribution):
    """Compare action types without favoring groups with more legal slots."""

    _GROUPS: tuple[tuple[int, int], ...] = ()

    def apply_masking(self, masks):
        if masks is None:
            return super().apply_masking(masks)
        original_logits = self.distribution._original_logits
        valid = torch.as_tensor(
            masks, dtype=torch.bool, device=original_logits.device
        ).reshape(original_logits.shape)
        offsets = torch.zeros_like(original_logits)
        for start, end in self._GROUPS:
            legal_count = valid[:, start:end].sum(dim=1).clamp(min=1)
            offsets[:, start:end] = legal_count.log().unsqueeze(1)
        self.distribution = MaskableCategorical(
            logits=original_logits - offsets, masks=valid
        )

    def mode(self):
        """Choose the most probable action type, then its best legal action."""
        probabilities = self.distribution.probs
        group_masses = torch.stack(
            [
                probabilities[:, start:end].sum(dim=1)
                for start, end in self._GROUPS
            ],
            dim=1,
        )
        selected_groups = group_masses.argmax(dim=1)
        actions = torch.zeros(
            probabilities.shape[0], dtype=torch.long,
            device=probabilities.device,
        )
        for group_index, (start, end) in enumerate(self._GROUPS):
            rows = selected_groups == group_index
            if rows.any():
                actions[rows] = (
                    start + probabilities[rows, start:end].argmax(dim=1)
                )
        return actions


class ModernBalancedActionDistribution(BalancedActionDistribution):
    _GROUPS = (
        (0, ModernActionCodec.lb_start),
        (ModernActionCodec.lb_start, ModernActionCodec.fw_start),
        (ModernActionCodec.fw_start, ModernActionCodec.vc_start),
        (ModernActionCodec.vc_start, ModernActionCodec.swap_start),
        (ModernActionCodec.swap_start, ModernActionCodec.rv_start),
        (ModernActionCodec.rv_start, ModernActionCodec.sb_start),
        (ModernActionCodec.sb_start, ModernActionCodec.za_start),
        (ModernActionCodec.za_start, ModernActionCodec.size),
    )


class ModernBalancedMaskablePolicy(MaskableActorCriticPolicy):
    """Learn all seven skill groups without penalizing small action groups."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.action_space.n != ModernActionCodec.size:
            raise ValueError('Modern policy requires modern compact actions')
        self.action_dist = ModernBalancedActionDistribution(
            ModernActionCodec.size)
