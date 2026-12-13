"""Public-information teacher policies for multi-teacher TarotRace training."""
from modes.tarot_race.agent.two_ply_greedy import TwoPlyGreedyRacePolicy


class ProgressGreedyRacePolicy(TwoPlyGreedyRacePolicy):
    """Choose actions by expected own score progress after the current round."""

    @classmethod
    def _round_utility(cls, state_after_first, first, first_value,
                       second, second_value, own_score, enemy_score,
                       n, fate, target, cache):
        points = 2 if first_value == fate else 1
        matched = first_value == second_value
        if matched:
            own_score += points
        return cls._score_potential(own_score, enemy_score, target)


class RobustTwoPlyRacePolicy(TwoPlyGreedyRacePolicy):
    """Maximize worst-case first-reveal value with an adaptive two-ply reply."""

    def choose_action(self, observation):
        legal = list(observation.get('legal_actions', ()))
        if not legal:
            raise ValueError('observation has no legal actions')
        if observation.get('first') is not None:
            return super().choose_action(observation)

        n = observation.get('n')
        state = self._snapshot(observation)
        turn = observation['turn']
        own_score, enemy_score = (observation['scores'][turn],
                                  observation['scores'][1 - turn])
        fate = observation.get('fate')
        target = observation['target_score']
        cache = {}
        group_values = []
        for group in self._action_groups(state, legal):
            first_position = group[0]
            second_legal = [position for position in legal
                            if position != first_position]
            outcomes = []
            for first_value, probability, state_after_first in self._reveal_distribution(
                    state, first_position, n):
                value = self._best_second_value(
                    state_after_first, first_position, first_value,
                    second_legal, own_score, enemy_score, n, fate,
                    target, cache)
                outcomes.append((value, probability))
            worst = min(value for value, _ in outcomes)
            expected = sum(value * probability for value, probability in outcomes)
            group_values.append(((worst, expected), group))

        best = max(value for value, _ in group_values)
        tied = [position for value, group in group_values
                if abs(value[0] - best[0]) <= 1e-12 and
                abs(value[1] - best[1]) <= 1e-12
                for position in group]
        return self.rng.choice(tied)
