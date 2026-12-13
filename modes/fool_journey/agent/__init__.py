"""Small deterministic baseline policy for headless Fool Journey runs."""


# 作用：持续射击，并在清房后向上推进。
# 输入：无。
# 输出：ForwardAgent 实例。
class ForwardAgent:
    """Fire continuously; advance to the next room after clearing it."""

    # 作用：持续射击，清房阶段附加向上移动。
    # 输入：observation、dt 时间步（秒）。
    # 输出：包含 dt 和持续按键的 tick Command。
    def choose(self, observation, dt=1 / 60):
        from modes.protocol import Command
        held = ["fire"]
        if observation["phase"] == "clear":
            held.append("up")
        return Command("tick", {"dt": dt, "held": held})


__all__ = ["ForwardAgent"]
