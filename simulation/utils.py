from globals import *
import hashlib
import os
import numpy as np
import random

def get_shuffled_indices(Y,Z,N, seed):
    random.seed(seed)
    # shuffle index [0,Y)
    partial_0Y = list(range(Y))
    random.shuffle(partial_0Y)
    # shuffle [N,Z)
    partial_NZ = partial_0Y[N:] + list(range(Y,Z))
    random.shuffle(partial_NZ)
    shuffled_indices =  partial_0Y[:N] + partial_NZ
    return shuffled_indices

def quorum_rng(seed_entropy : str, quorum_type : str) -> np.random.Generator:
    seed = int(seed_entropy, 16) + int(hash(quorum_type),16)
    seed %= INT_MAX
    return np.random.default_rng(seed)


def uniform_distribution_portable(rng : np.random.Generator, n) -> int:
    assert n > 0, "n must be positive"
    secure_max = INT_MAX - (INT_MAX % n)
    x = secure_max
    while x >= secure_max:
        x = rng.integers(0, INT_MAX, dtype='uint64')
    return int(x // (secure_max // n))


def test_uniform_distribution_portable():
    for partition_index in range(1,300):
        rng = quorum_rng("8a6e13b2f066bf6c92f825f338bbcafe934eb5e7c12ee2ac2dff8391612333ae", 'pulse')
        val = uniform_distribution_portable(rng, partition_index)
        print(val)


def generate_random_hash(rng) -> str:
    random_bytes = bytes(rng.getrandbits(8) for _ in range(32))
    #random_bytes = os.urandom(32)
    hash_obj = hashlib.sha256()
    hash_obj.update(random_bytes)
    return hash_obj.hexdigest()


def hash(s : str) -> str:
    hash_obj = hashlib.sha256()
    hash_obj.update(s.encode('utf-8'))
    return hash_obj.hexdigest()


def find_index_for_key(key,snode_list):
    return next((i for i, snode in enumerate(snode_list) if snode.pubkey == key),None)


def remove_multiple_indices(lst, indices):
    sorted_indices = sorted(indices, reverse=True)    
    for index in sorted_indices:
        if index < len(lst):
            lst.pop(index)


def remove_multiple_indices_and_update(lst, indices):
    sorted_indices = sorted(indices, reverse=True)    
    for index in sorted_indices:
        if index < len(lst):
            for i in range(index,len(lst)):
                lst[i] -= 1
            lst.pop(index)


def get_distance(snodes, test_snodes_idxs_after_pulse, quorum) -> bool:
    dist_index_to_dishonest = []
    num_B_H_le_i = []
    i_B_cur = 0
    distance_not_too_large = []
    for quorum_idx in range(len(quorum)):
        i_cur = quorum[quorum_idx]
        sum_B = 0
        i_next = -1
        for i in range(i_cur, len(snodes)):
            if not snodes[i].isHonest:
                i_next = i
                break
        if i_next < 0:
            break
        for i_B in test_snodes_idxs_after_pulse:
            if i_B > i_cur:
                break
            if snodes[i_B].isHonest: # honest
                sum_B+=1
            i_B_cur+=1
        d = i_next - i_cur
        dist_index_to_dishonest.append(d)
        n = sum_B
        num_B_H_le_i.append(n)
        if n-d>=0:
            distance_not_too_large.append(quorum_idx)
    return dist_index_to_dishonest, num_B_H_le_i, distance_not_too_large