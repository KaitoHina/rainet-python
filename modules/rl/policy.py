"""Masked PPO policy with action-type normalization for compact actions."""

from __future__ import annotations

import torch

from sb3_contrib.common.maskable.distributions import (
    MaskableCategorical,
    MaskableCategoricalDistribution,
)
from sb3_contrib.common.maskable.policies import MaskableActorCriticPolicy

from .action_codec import CompactActionCodec, ModernActionCodec
from .action_features import (
    ACTION_CONTEXT_SIZE,
    FEATURES_PER_404,
    FEATURES_PER_LB,
    FEATURES_PER_MOVE,
    FEATURES_PER_FW,
    FEATURES_PER_VC,
    LB_ACTION_CONTEXT_SIZE,
    MATERIAL_CONTEXT_SIZE,
    LEGACY_FEATURES_PER_MOVE,
    LEGACY_MOVE_ACTION_CONTEXT_SIZE,
    MOVE_ACTION_CONTEXT_SIZE,
    SKILL_ACTION_CONTEXT_SIZE,
)
from .environment import RaiNetEnv


class BalancedActionDistribution(MaskableCategoricalDistribution):
    """Compare action types without favoring groups with more legal slots.

    The policy still learns a logit for every legal action. Subtracting the
    logarithm of the group's current legal count gives equal group mass when
    those learned logits are equal. It does not forbid or assign fixed value
    to any skill.
    """

    _GROUPS = (
        (0, CompactActionCodec.lb_start),
        (CompactActionCodec.lb_start, CompactActionCodec.fw_start),
        (CompactActionCodec.fw_start, CompactActionCodec.vc_start),
        (CompactActionCodec.vc_start, CompactActionCodec.swap_start),
        (CompactActionCodec.swap_start, CompactActionCodec.size),
    )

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


class BalancedMaskablePolicy(MaskableActorCriticPolicy):
    """Train compact actions with a balanced choice of action types."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.action_space.n != CompactActionCodec.size:
            raise ValueError(
                'BalancedMaskablePolicy requires compact Rai-Net actions'
            )
        self.action_dist = BalancedActionDistribution(
            CompactActionCodec.size
        )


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


class GuideMaskablePolicy(BalancedMaskablePolicy):
    """Learn a state-dependent action-type preference shared by all targets.

    The per-action head still chooses a square or piece. A separate small head
    learns whether a move, LB, FW, VC, or 404 is worthwhile in this position.
    The initial type distribution is balanced. An optional one-use prior can
    change exploration, but the head remains trainable and no action is masked.
    """

    def __init__(self, *args, one_shot_prior: float = 1 / 16,
                 repeatable_prior_weights=(3, 2, 1), **kwargs):
        if not 0 < one_shot_prior < 0.5:
            raise ValueError('one_shot_prior must be between zero and 0.5')
        if (len(repeatable_prior_weights) != 3 or
                any(weight <= 0 for weight in repeatable_prior_weights)):
            raise ValueError('repeatable_prior_weights must have 3 positives')
        super().__init__(*args, **kwargs)
        self.action_type_net = torch.nn.Linear(
            self.mlp_extractor.latent_dim_pi,
            len(BalancedActionDistribution._GROUPS),
        )
        torch.nn.init.zeros_(self.action_type_net.weight)
        repeatable_mass = 1 - 2 * one_shot_prior
        repeatable_total = sum(repeatable_prior_weights)
        repeatable_priors = [
            repeatable_mass * weight / repeatable_total
            for weight in repeatable_prior_weights
        ]
        with torch.no_grad():
            self.action_type_net.bias.copy_(torch.tensor([
                *repeatable_priors,
                one_shot_prior, one_shot_prior,
            ], device=self.action_type_net.bias.device).log())
        self.optimizer.add_param_group({
            'params': self.action_type_net.parameters(),
        })

    def _action_logits(self, latent_pi):
        action_logits = self.action_net(latent_pi)
        type_logits = self.action_type_net(latent_pi)
        group_logits = torch.cat([
            type_logits[:, index:index + 1].expand(-1, end - start)
            for index, (start, end) in enumerate(
                BalancedActionDistribution._GROUPS
            )
        ], dim=1)
        return action_logits + group_logits

    def _get_action_dist_from_latent(self, latent_pi):
        return self.action_dist.proba_distribution(
            action_logits=self._action_logits(latent_pi)
        )


class ContextGuideMaskablePolicy(GuideMaskablePolicy):
    """Share a learned 404 target scorer across every piece pair.

    The scorer combines public candidate features with weights predicted from
    the current state. A fixed slot head would memorize pair indices instead
    of learning why a target is useful, so 404 targets use only this shared
    scorer. All actions remain legal under the core mask.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        extra = (
            self.observation_space.shape[0]
            - RaiNetEnv._OBSERVATION_SIZE - ACTION_CONTEXT_SIZE
        )
        self.skill_context = (
            extra >= SKILL_ACTION_CONTEXT_SIZE + LB_ACTION_CONTEXT_SIZE
            + MOVE_ACTION_CONTEXT_SIZE
            and (extra - SKILL_ACTION_CONTEXT_SIZE - LB_ACTION_CONTEXT_SIZE
                 - MOVE_ACTION_CONTEXT_SIZE) % 10 == 0
        )
        if self.skill_context:
            extra -= SKILL_ACTION_CONTEXT_SIZE
        self.lb_context = (
            extra >= LB_ACTION_CONTEXT_SIZE + MOVE_ACTION_CONTEXT_SIZE
            and (extra - LB_ACTION_CONTEXT_SIZE - MOVE_ACTION_CONTEXT_SIZE)
            % 10 == 0
        )
        current_move_context = (
            extra >= MOVE_ACTION_CONTEXT_SIZE
            and (extra - MOVE_ACTION_CONTEXT_SIZE) % 10 == 0
        )
        legacy_move_context = (
            extra >= LEGACY_MOVE_ACTION_CONTEXT_SIZE
            and (extra - LEGACY_MOVE_ACTION_CONTEXT_SIZE) % 10 == 0
        )
        self.move_context = (
            self.lb_context or current_move_context or legacy_move_context
        )
        self.move_context_size = (
            MOVE_ACTION_CONTEXT_SIZE if current_move_context or self.lb_context
            else LEGACY_MOVE_ACTION_CONTEXT_SIZE if legacy_move_context else 0
        )
        self.move_feature_count = (
            FEATURES_PER_MOVE if current_move_context or self.lb_context
            else LEGACY_FEATURES_PER_MOVE
        )
        history_extra = (
            extra
            - (LB_ACTION_CONTEXT_SIZE if self.lb_context else 0)
            - (MOVE_ACTION_CONTEXT_SIZE if current_move_context
               or self.lb_context else
               LEGACY_MOVE_ACTION_CONTEXT_SIZE if legacy_move_context else 0)
            if self.move_context else extra
        )
        if history_extra < 0 or history_extra % 10:
            raise ValueError('ContextGuideMaskablePolicy needs action features')
        self.move_feature_net = None
        if self.move_context:
            self.move_feature_net = torch.nn.Linear(
                self.mlp_extractor.latent_dim_pi, self.move_feature_count
            )
            torch.nn.init.zeros_(self.move_feature_net.weight)
            move_bias = (
                (1.5, 1.5, 1.25, 1.0, 1.25, 1.25, 2.0, 1.0)
                if self.move_feature_count == FEATURES_PER_MOVE else
                (1.5, 1.5, 0.75, 1.0, 1.25, 1.25)
            )
            with torch.no_grad():
                self.move_feature_net.bias.copy_(torch.tensor(
                    move_bias,
                    device=self.move_feature_net.bias.device,
                ))
            self.optimizer.add_param_group({
                'params': self.move_feature_net.parameters(),
            })
        self.lb_feature_net = None
        if self.lb_context:
            self.lb_feature_net = torch.nn.Linear(
                self.mlp_extractor.latent_dim_pi, FEATURES_PER_LB
            )
            torch.nn.init.zeros_(self.lb_feature_net.weight)
            with torch.no_grad():
                self.lb_feature_net.bias.copy_(torch.tensor(
                    (2.0, 0.0, -1.5),
                    device=self.lb_feature_net.bias.device,
                ))
            self.optimizer.add_param_group({
                'params': self.lb_feature_net.parameters(),
            })
        self.fw_feature_net = None
        self.vc_feature_net = None
        if self.skill_context:
            self.fw_feature_net = torch.nn.Linear(
                self.mlp_extractor.latent_dim_pi, FEATURES_PER_FW
            )
            self.vc_feature_net = torch.nn.Linear(
                self.mlp_extractor.latent_dim_pi, FEATURES_PER_VC
            )
            torch.nn.init.zeros_(self.fw_feature_net.weight)
            torch.nn.init.zeros_(self.vc_feature_net.weight)
            with torch.no_grad():
                self.fw_feature_net.bias.copy_(torch.tensor(
                    (2.0, 0.75, 1.0), device=self.fw_feature_net.bias.device
                ))
                self.vc_feature_net.bias.copy_(torch.tensor(
                    (0.5, 1.0, 1.0, -1.0),
                    device=self.vc_feature_net.bias.device,
                ))
            self.optimizer.add_param_group({
                'params': list(self.fw_feature_net.parameters())
                + list(self.vc_feature_net.parameters()),
            })
        self.target_feature_net = torch.nn.Linear(
            self.mlp_extractor.latent_dim_pi, FEATURES_PER_404
        )
        torch.nn.init.zeros_(self.target_feature_net.weight)
        # A rare, useful 404 target has to be sampled before PPO can learn
        # from it. These are exploration logits, not fixed skill rewards or
        # legal-action filters; gradients update all of them during training.
        with torch.no_grad():
            self.target_feature_net.bias.copy_(torch.tensor(
                (0.0, 1.0, 0.0, 2.5, 0.0, 1.5),
                device=self.target_feature_net.bias.device,
            ))
        self.optimizer.add_param_group({
            'params': self.target_feature_net.parameters(),
        })
        self._candidate_features = None
        self._move_features = None
        self._lb_features = None
        self._fw_features = None
        self._vc_features = None

    def _action_logits(self, latent_pi):
        logits = super()._action_logits(latent_pi)
        if self._candidate_features is None:
            raise RuntimeError('Candidate features are missing from observation')
        weights = self.target_feature_net(latent_pi)
        context_bonus = (
            self._candidate_features * weights.unsqueeze(1)
        ).sum(dim=2)
        # A single strong tactical target should also raise the chance of
        # choosing the 404 action type. Group-count normalization otherwise
        # dilutes one valuable swap among dozens of ordinary pairs.
        best_opportunity = context_bonus.max(dim=1, keepdim=True).values
        context_logits = (
            self.action_type_net(latent_pi)[:, 4:5]
            + context_bonus + best_opportunity
        )
        if self.move_context:
            if self._move_features is None:
                raise RuntimeError('Move features are missing from observation')
            move_weights = self.move_feature_net(latent_pi)
            move_bonus = (
                self._move_features * move_weights.unsqueeze(1)
            ).sum(dim=2)
            best_move_opportunity = move_bonus.max(
                dim=1, keepdim=True
            ).values
            move_logits = (
                self.action_type_net(latent_pi)[:, 0:1]
                + move_bonus + best_move_opportunity
            )
            if self.lb_context:
                if self._lb_features is None:
                    raise RuntimeError('LB features are missing from observation')
                lb_weights = self.lb_feature_net(latent_pi)
                lb_bonus = (
                    self._lb_features * lb_weights.unsqueeze(1)
                ).sum(dim=2)
                best_lb_opportunity = lb_bonus.max(
                    dim=1, keepdim=True
                ).values
                lb_logits = (
                    self.action_type_net(latent_pi)[:, 1:2]
                    + lb_bonus + best_lb_opportunity
                )
                middle_logits = logits[:, CompactActionCodec.fw_start:
                                       CompactActionCodec.swap_start]
                if self.skill_context:
                    if self._fw_features is None or self._vc_features is None:
                        raise RuntimeError('Skill features are missing from observation')
                    fw_bonus = (
                        self._fw_features
                        * self.fw_feature_net(latent_pi).unsqueeze(1)
                    ).sum(dim=2)
                    vc_bonus = (
                        self._vc_features
                        * self.vc_feature_net(latent_pi).unsqueeze(1)
                    ).sum(dim=2)
                    middle_logits = torch.cat((
                        self.action_type_net(latent_pi)[:, 2:3] + fw_bonus
                        + fw_bonus.max(dim=1, keepdim=True).values,
                        self.action_type_net(latent_pi)[:, 3:4] + vc_bonus
                        + vc_bonus.max(dim=1, keepdim=True).values,
                    ), dim=1)
                return torch.cat((
                    move_logits, lb_logits, middle_logits, context_logits,
                ), dim=1)
            return torch.cat((
                move_logits,
                logits[:, CompactActionCodec.lb_start:
                       CompactActionCodec.swap_start],
                context_logits,
            ), dim=1)
        return torch.cat((
            logits[:, :CompactActionCodec.swap_start],
            context_logits,
        ), dim=1)

    def _with_features(self, obs, operation, *args, **kwargs):
        slot_count = 2 * len(CompactActionCodec.pairs)
        self._candidate_features = obs[
            ..., -ACTION_CONTEXT_SIZE:-1
        ].reshape(-1, slot_count, FEATURES_PER_404)
        feature_end = -ACTION_CONTEXT_SIZE
        if self.skill_context:
            feature_start = feature_end - SKILL_ACTION_CONTEXT_SIZE
            skill_features = obs[..., feature_start:feature_end - 1]
            fw_end = CompactActionCodec.square_count * FEATURES_PER_FW
            self._fw_features = skill_features[..., :fw_end].reshape(
                -1, CompactActionCodec.square_count, FEATURES_PER_FW
            )
            self._vc_features = skill_features[
                ..., fw_end:-MATERIAL_CONTEXT_SIZE
            ].reshape(
                -1, CompactActionCodec.piece_slots, FEATURES_PER_VC
            )
            feature_end = feature_start
        if self.lb_context:
            feature_start = feature_end - LB_ACTION_CONTEXT_SIZE
            self._lb_features = obs[..., feature_start:feature_end - 1].reshape(
                -1, CompactActionCodec.piece_slots, FEATURES_PER_LB
            )
            feature_end = feature_start
        if self.move_context:
            self._move_features = obs[
                ..., feature_end-self.move_context_size:feature_end
            ].reshape(
                -1, CompactActionCodec.lb_start, self.move_feature_count
            )
        try:
            return operation(*args, **kwargs)
        finally:
            self._candidate_features = None
            self._move_features = None
            self._lb_features = None
            self._fw_features = None
            self._vc_features = None

    def forward(self, obs, deterministic=False, action_masks=None):
        return self._with_features(
            obs, super().forward, obs,
            deterministic=deterministic, action_masks=action_masks,
        )

    def evaluate_actions(self, obs, actions, action_masks=None):
        return self._with_features(
            obs, super().evaluate_actions, obs, actions,
            action_masks=action_masks,
        )

    def get_distribution(self, obs, action_masks=None):
        return self._with_features(
            obs, super().get_distribution, obs,
            action_masks=action_masks,
        )
