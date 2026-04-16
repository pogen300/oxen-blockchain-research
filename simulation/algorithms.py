from utils import *
import random
import time
import copy
import itertools
from globals import *
from heapq import heappush, heappop


def iter_limited_n2_combinations(candidates, worker_indices, choose):
    if choose == 0:
        yield []
        return
    if choose > len(candidates):
        return
    # favour candidates closest to the target boundary
    ranked_candidates = sorted(candidates, key=lambda idx: worker_indices[idx], reverse=True)
    ranked_candidates = ranked_candidates[:SEARCH_ALGO_N2_POOL_SIZE]
    if choose > len(ranked_candidates):
        return
    greedy_choice = tuple(sorted(ranked_candidates[:choose]))
    seen = {greedy_choice}
    yield list(greedy_choice)
    shuffled_candidates = ranked_candidates.copy()
    random.shuffle(shuffled_candidates)
    tested = 1
    for combo in itertools.combinations(shuffled_candidates, choose):
        normalized_combo = tuple(sorted(combo))
        if normalized_combo in seen:
            continue
        yield list(normalized_combo)
        seen.add(normalized_combo)
        tested += 1
        if tested >= SEARCH_ALGO_MAX_COMBINATIONS:
            break

# snodes: predicted sorted active node list for the target pulse round
# I_honest_workers: indices of the honest obligation workers in snodes
# I_swap: the swap indices for the target pulse round
# k: number of nodes to be removed
def find_decom_combinatorial(snodes, I_honest_workers, I_swap, k):
    #snodes = snodes[1:] # ignore the block producer
    I_honest_workers = sorted(idx for idx in I_honest_workers if 0 <= idx < len(snodes))
    deadline = time.monotonic() + SINGLE_SEARCH_TIMEOUT
    timeout_reported = False

    def timed_out():
        nonlocal timeout_reported
        if time.monotonic() < deadline:
            return False
        if not timeout_reported:
            timeout_reported = True
        return True

    dist_index_to_dishonest, _, distance_not_too_large = get_distance(snodes,I_honest_workers,I_swap)
    result = []
    decom_cnt = 0
    success_threshold = PULSE_MIN_SIG
    
    # for each desired slot
    for idx in range(len(I_swap)):
        if timed_out():
            break
        dist_index_to_dishonest, _, distance_not_too_large = get_distance(snodes,I_honest_workers,I_swap)
        idx_in_active_snodes = I_swap[idx]    
        # if >= PULSE_MIN_SIG desired slots are already occupied by attackers, success
        if dist_index_to_dishonest.count(0)>=success_threshold:
            break
        # if impossible to get >= PULSE_MIN_SIG desired slots with attackers, fail
        if len(distance_not_too_large) < success_threshold:
            break
        # find the first possible C index = i
        if (not idx in set(distance_not_too_large)) or (not snodes[idx_in_active_snodes].isHonest):
            continue
        # the count of honest workers to remove to flip this slot to attacker.
        n = dist_index_to_dishonest[idx]
        if n+decom_cnt>k:
            continue
        # number of Bs between the last Dishonest C index and i = n1
        i_last_C = 0
        for i in range(idx,-1,-1):
            if not snodes[I_swap[i]].isHonest:
                i_last_C = I_swap[i]
                break
        n1 = [j for j in range(len(I_honest_workers)) if i_last_C <= I_honest_workers[j] <= idx_in_active_snodes and snodes[I_honest_workers[j]].isHonest]
        if len(n1) >= n:
            n1 = n1[:n]
            decom_indices = [I_honest_workers[j] for j in n1]
            decom_keys = [snodes[j].pubkey for j in decom_indices]
            remove_multiple_indices(snodes,decom_indices)
            remove_multiple_indices_and_update(I_honest_workers, n1)
            decom_cnt += n
            result += decom_keys
        else:
            len_n1 = len(n1)
            decom_indices = [I_honest_workers[j] for j in n1]
            decom_keys = [snodes[j].pubkey for j in decom_indices]
            remove_multiple_indices(snodes,decom_indices)
            remove_multiple_indices_and_update(I_honest_workers,n1)
            decom_cnt += len_n1
            result += decom_keys
            len_n2 = n-len_n1
            n2 = [j for j in range(len(I_honest_workers)-1,-1,-1) if 0 <= I_honest_workers[j] <= i_last_C and snodes[I_honest_workers[j]].isHonest]
            for selected in iter_limited_n2_combinations(n2, I_honest_workers, len_n2):
                if timed_out():
                    break 
                snodes_copy = copy.deepcopy(snodes)
                test_snodes_copy = copy.deepcopy(I_honest_workers)
                decom_indices = [test_snodes_copy[j] for j in selected]
                decom_keys = [snodes[j].pubkey for j in decom_indices]
                remove_multiple_indices(snodes_copy, decom_indices)
                remove_multiple_indices_and_update(test_snodes_copy, selected)
                dist_index_to_dishonest2, _, _ = get_distance(snodes_copy, test_snodes_copy, I_swap)
                if (dist_index_to_dishonest2).count(0)>(dist_index_to_dishonest).count(0):
                    remove_multiple_indices(snodes, decom_indices)
                    remove_multiple_indices_and_update(I_honest_workers, selected)
                    decom_cnt += len_n2
                    result += decom_keys
                    break
 
    if timed_out():
        dist_index_to_dishonest, _, _ = get_distance(snodes,I_honest_workers,I_swap)
        if dist_index_to_dishonest.count(0) >= success_threshold:
            return result
        return None

    if decom_cnt < k:
        decom_indices = []
        B_indices = []
        diff = k-decom_cnt
        for i in range(diff):
            idx_last = len(I_honest_workers)-1-i
            B_indices.append(idx_last)
            decom_cnt +=1
            decom_indices.append(I_honest_workers[idx_last])
        decom_keys = [snodes[j].pubkey for j in decom_indices]
        result += decom_keys
        remove_multiple_indices(snodes,decom_indices)
        remove_multiple_indices_and_update(I_honest_workers, B_indices)
    
    dist_index_to_dishonest, _, distance_not_too_large = get_distance(snodes,I_honest_workers,I_swap)
    if dist_index_to_dishonest.count(0)>=success_threshold:
        #print(dist_index_to_dishonest.count(0))
        #print(decom_cnt,k)
        return result
    return None
