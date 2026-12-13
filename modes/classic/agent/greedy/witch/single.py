"""单次配对魔女的评估权重与状态特征。"""
from collections import Counter

from modes.classic.judge.info_state import unknown_values


# 单次配对的打分权重（n=2..6 精确 V 的最小二乘拟合）。
# [常数, 确定, 组, 未知, 成对确定, 确定值在组里, 值在多组, 两组都确定,
#  未定位的值, 只差一张的值, 相同组对, 共享一组对, 未定位全有确定]
WEIGHTS_SINGLE = (2.016, -0.111, -0.150,
                  -0.001, -0.321, 0.001,
                  0.069, -0.221, 0.045,
                  0.091, -0.008, 0.086,
                  -0.204)


# 同值确定牌、确定值与组重合及组间共享值会加速配对。
def features_single(state):
    alive, dets, edges = state
    leftover = unknown_values(alive, dets, edges)
    det_values = set(dets)
    det_count = Counter(dets)
    degree = Counter()
    for first, second in edges:
        degree[first] += 1
        degree[second] += 1
    edge_sets = [frozenset(edge) for edge in edges]
    same_pairs = 0
    shared_pairs = 0
    for index in range(len(edge_sets)):
        for other in range(index + 1, len(edge_sets)):
            shared = len(edge_sets[index] & edge_sets[other])
            if shared == 2:
                same_pairs += 1
            elif shared == 1:
                shared_pairs += 1
    return (1.0,
            float(len(dets)),
            float(len(edges)),
            float(sum(leftover.values())),
            float(sum(1 for count in det_count.values() if count >= 2)),
            float(sum(1 for value in det_values if degree[value] > 0)),
            float(sum(1 for count in degree.values() if count >= 2)),
            float(sum(1 for first, second in edges
                      if first in det_values and second in det_values)),
            float(len(leftover)),
            float(sum(1 for count in leftover.values() if count == 1)),
            float(same_pairs),
            float(shared_pairs),
            float(bool(leftover) and all(value in det_values
                                        for value in leftover)))
