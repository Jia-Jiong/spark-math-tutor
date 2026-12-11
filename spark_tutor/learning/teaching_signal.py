"""Reward evidence and credit assignment for groups of tutoring trajectories."""

from ..turns import visible_turn

TRAJECTORIES = 8
POST_ATTEMPTS = 8


def informative(history):
    return any(t["role"] == "teacher" and visible_turn(t["content"]).strip() for t in history)


def outcome(conversation):
    if len(conversation.rewards) != POST_ATTEMPTS or any(v not in (0., 1.) for v in conversation.rewards):
        raise ValueError("Expected eight binary post-class answers for each trajectory")
    return (sum(int(v) for v in conversation.rewards), bool(conversation.failed_judges),
            informative(conversation.conversation))


def normalize(centered, std):
    # Keep the strength of evidence across groups. A solitary 1/8 among seven
    # zeroes should not receive the same weight as a solitary 8/8.
    return centered / std.clamp_min(0.25)


def constrain_advantages(advantages, outcomes):
    """Keep eligible positive advantages and rescale negatives to balance each question."""
    import torch

    if advantages.numel() % TRAJECTORIES or len(outcomes) != advantages.numel():
        raise ValueError("Outcomes do not match the complete GRPO groups")
    observed = torch.as_tensor(outcomes, device=advantages.device)
    if observed.shape != (advantages.numel(), 3):
        raise ValueError("Expected success count, leakage flag and visible teacher content")
    eligible = (observed[:, 0] > 0) & (observed[:, 1] == 0) & (observed[:, 2] == 1)
    groups = advantages.view(-1, TRAJECTORIES)
    pos = groups.clamp_min(0) * eligible.view_as(groups)
    neg = groups.clamp_max(0)
    mass = -neg.sum(dim=1, keepdim=True)
    scale = pos.sum(dim=1, keepdim=True) / torch.where(mass > 0, mass, 1.0)
    return (pos + neg * scale).flatten()
