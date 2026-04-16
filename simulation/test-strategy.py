import random
import hashlib
import os
import numpy as np
import time
import binascii
import copy
import itertools

class DecomData(object):
    index : int
    pubkey : int
    def __init__(self, index,pubkey):
        self.index = index
        self.pubkey = pubkey

class Block(object):
    hash : str
    pulse_rand : str
    def __init__(self, hash : str, pulse_rand : str):
        self.hash = hash
        self.pulse_rand = pulse_rand


class SNode(object):
    pubkey : int
    isHonest : bool
    blocksSinceLastValidate : int # start with 0, increment after each round, reset after it is chosen as a validator
    def __init__(self, pubkey, isHonest, blocksSinceLastValidate):
        self.pubkey = pubkey
        self.isHonest = isHonest
        self.blocksSinceLastValidate = blocksSinceLastValidate

PULSE_QUORUM_SIZE = 12
VOTING_QUORUM_SIZE = 10
PULSE_TIME_OUT = 30
NUM_EXISTING_BLOCKS = 100
ADVERSARY_CONFIG = 0.2
MAX_ITERATION = 150000
TOTAL_NODES = 2000

blocks : list[Block] = []
active_snodes : list[SNode] = []
decom_snodes : list[SNode] = []
removed_snodes : list[SNode] = []
service_node_voting_validators : list[int] =[]
service_node_voting_test_snodes_active : list[int] =[]
service_node_voting_test_snodes_decom : list[int] =[]
adv_pulse_total = 0
adv_pulse_success = 0
adv_vote_total = 0
adv_vote_success = 0
print_next_pulse = False
INT_MAX = 2**64-1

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


def generate_random_hash() -> str:
    random_bytes = os.urandom(32)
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
           
      
def test_lookahead(dist_index_to_dishonest_next_k, num_honest_test_nodes_le_index):
    '''
    dist_index_to_dishonest_next_k = [
        [12, 4,  7,  0,  1,  2,  4,  8,  4,  0,  5,  0],
        [16, 8,  16, 8,  15, 4,  6,  10, 5,  2,  7,  4],
        [18, 17, 21, 10, 23, 16, 9,  18, 7,  15, 11, 10],
    ]
    # TODO, we should have next_k rows too, but generally, the number of B indices within the range remains the same for next k
    num_honest_test_nodes_le_index = [0,  1,  2,  2,  4,  7,  8,  10, 11, 12, 14, 14]
    '''
    upper_limit = 15
    #print(f"dist_index_to_dishonest_next_k[0]:\n")
    #for i in range(len(dist_index_to_dishonest_next_k)):
        #print(f"\t\t\t[{dist_index_to_dishonest_next_k[i]},")
        
    for i in range(PULSE_QUORUM_SIZE):
        if dist_index_to_dishonest_next_k[0].count(0)>7:
            print("!!!success!!!")
            break
        # find the first index to start decom
        d = dist_index_to_dishonest_next_k[0][i]
        num_B = num_honest_test_nodes_le_index[i]
        # current C index has type H and we have enough B indices below the current index
        if d > 0 and d <= num_B and d<upper_limit:
            # the last C index with type D
            i_last_D = -1
            for i_last in range(i-1,-1,-1):
                if dist_index_to_dishonest_next_k[0][i_last]==0:
                    i_last_D = i_last
                    break
            # if we have enough B indices betwen i_last_D and the current C index
            diff_B = num_B
            if i_last_D >= 0:
                diff_B -= num_honest_test_nodes_le_index[i_last_D]
            if diff_B >= d:
                # TODO, if decommission makes number of 0s + len(ascending sublist) increase
                dist_index_to_dishonest_next_k2 = copy.deepcopy(dist_index_to_dishonest_next_k)
                num_honest_test_nodes_le_index2 = copy.deepcopy(num_honest_test_nodes_le_index)
                # decommission these B indices and update all lists

                # [1,2,2,8,9,12]
                # [1,2,2,2,2,5]
                if i>0 and d>=num_B-num_honest_test_nodes_le_index2[i-1]:
                    d_tmp = d-(num_B-num_honest_test_nodes_le_index2[i-1])
                    for j in range(i-1,0,-1):
                        tmp = num_honest_test_nodes_le_index2[j]
                        num_honest_test_nodes_le_index2[j] -= d_tmp
                        d_tmp -= min(d_tmp, tmp-num_honest_test_nodes_le_index2[j-1])
                        if d_tmp==0:
                            break
                    num_honest_test_nodes_le_index2[0] -= d_tmp
                for b in range(i,PULSE_QUORUM_SIZE):
                    num_honest_test_nodes_le_index2[b]-=d  
                      
                        
                for i_c in range(i,PULSE_QUORUM_SIZE):
                    for j_c in range(len(dist_index_to_dishonest_next_k2)):
                        dist_index_to_dishonest_next_k2[j_c][i_c] -= d
                for i_c in range(i,PULSE_QUORUM_SIZE):
                    for j_c in range(len(dist_index_to_dishonest_next_k2)):
                        if dist_index_to_dishonest_next_k2[j_c][i_c] < 0:
                            for j_c_tmp in range(len(dist_index_to_dishonest_next_k2)-2,j_c-1,-1):
                                dist_index_to_dishonest_next_k2[j_c_tmp][i_c] = dist_index_to_dishonest_next_k2[j_c_tmp+1][i_c]
                            # TODO, let it find the next k+1 D index
                            dist_index_to_dishonest_next_k2[len(dist_index_to_dishonest_next_k2)-1][i_c] = INT_MAX
                
                num_before = dist_index_to_dishonest_next_k.count(0)
                num_after = dist_index_to_dishonest_next_k2.count(0)
                if num_before < num_after:
                    dist_index_to_dishonest_next_k = dist_index_to_dishonest_next_k2
                    num_honest_test_nodes_le_index = num_honest_test_nodes_le_index2

    return dist_index_to_dishonest_next_k[0].count(0) > 7

def get_distance(A0_types, B, C2) -> bool:
    dist_index_to_dishonest = []
    num_honest_test_nodes_le_index = []
    i_B_cur = 0
    distance_not_too_large = []
    for i_C in range(len(C2)):
        i_cur = C2[i_C]
        sum_B = 0
        i_next = -1
        for i in range(i_cur, len(A0_types)):
            if not A0_types[i]:
                i_next = i
                break
        if i_next < 0:
            break
        for i_B in B:
            if i_B > i_cur:
                break
            if A0_types[i_B]: # honest
                sum_B+=1
            i_B_cur+=1
        d = i_next - i_cur
        dist_index_to_dishonest.append(d)
        n = sum_B
        num_honest_test_nodes_le_index.append(n)
        if n-d>=0:
            distance_not_too_large.append(i_C)
    #print(f"dist_index_to_dishonest:\t{dist_index_to_dishonest}\nnum_honest_test_nodes_le_index:\t{num_honest_test_nodes_le_index}\ndistance_not_too_large: {distance_not_too_large}")
    return dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large

def get_distance_lookahead(A0_types, B, C2, next_n=6) -> bool:  
    dist_index_to_dishonest_next_k = []
    distance_not_too_large_next_k = []
    for next_k in range(next_n):
        dist_index_to_dishonest = []
        num_honest_test_nodes_le_index = []
        i_B_cur = 0
        distance_not_too_large = []
        for i_C in range(len(C2)):
            i_cur = C2[i_C]
            sum_B = 0
            i_next = -1
            next_cnt = 0
            for i in range(i_cur, len(A0_types)):
                if next_cnt > next_k:
                    break
                if not A0_types[i]:
                    i_next = i
                    next_cnt+=1
            if i_next < 0:
                break
            for i_B in B:
                if i_B > i_cur:
                    break
                if A0_types[i_B]: # honest
                    sum_B+=1
                i_B_cur+=1
            d = i_next - i_cur
            dist_index_to_dishonest.append(d)
            n = sum_B

            num_honest_test_nodes_le_index.append(n)
            if n-d>=0:
                distance_not_too_large.append(i_C)
        dist_index_to_dishonest_next_k.append(dist_index_to_dishonest)
        distance_not_too_large_next_k.append(distance_not_too_large)
        #print(f"next_k: {next_k} dist_index_to_dishonest:\t{dist_index_to_dishonest}, num_honest_test_nodes_le_index:\t{num_honest_test_nodes_le_index}, distance_not_too_large: {distance_not_too_large}")
        
    return dist_index_to_dishonest_next_k, num_honest_test_nodes_le_index, distance_not_too_large_next_k


def find_decom(C2,A0,A0_types,B, k):
    n_decom = 0
    for idx in range(len(C2)):
        globals
        dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large = get_distance(A0_types,B,C2)
        i_C = C2[idx]    
        # if success
        if dist_index_to_dishonest.count(0)>7:
            if n_decom < k:
                l = []
                for i in range(k-n_decom):
                    l.append(B.pop(-1))
                remove_multiple_indices(A0,l)
                remove_multiple_indices(A0_types,l)
            break
        # if impossible  
        if not len(distance_not_too_large)>7:
            break
        # find the first possible C index = i
        if (not idx in set(distance_not_too_large)) or (not A0_types[i_C]):
            continue
        #print(f"idx: {idx} dist_index_to_dishonest:\t{dist_index_to_dishonest}, num_honest_test_nodes_le_index:\t{num_honest_test_nodes_le_index}, distance_not_too_large: {distance_not_too_large}")
        # number of Bs to remove = dist_index_to_dishonest[i] = n
        n = dist_index_to_dishonest[idx]
        if n+n_decom>k:
            break
        # number of Bs between the last Dishonest C index and i = n1
        i_last = 0
        i_last_C = 0
        for i in range(idx,-1,-1):
            if not A0_types[C2[i]]:
                i_last_C = C2[i]
                break
        for i in range(i_C,-1,-1):
            if not A0[i]:
                i_last = i
                break
        n1 = [j for j in range(len(B)) if 0 < B[j] <= i_C and A0_types[B[j]]]
        n1 = n1[:(min(len(n1),n))]
        if  len(n1) == n:
            l = [B[j] for j in n1]
            remove_multiple_indices(A0,l)
            remove_multiple_indices(A0_types,l)
            remove_multiple_indices_and_update(B,n1)
            n_decom += n
            # number of extra Bs to remove between 0 and i, n2 = n-n1
        else:        
            continue
    dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large = get_distance(A0_types,B,C2)
    #print(f"Final dist_index_to_dishonest:\t{dist_index_to_dishonest}, num_honest_test_nodes_le_index:\t{num_honest_test_nodes_le_index}, distance_not_too_large: {distance_not_too_large}")
    if dist_index_to_dishonest.count(0)>7:
        print("success")
        return True
    return False


def find_decom_combinatorial(C2, A0, A0_types, B, k):
    upper_limit = 13
    C2_2 = C2.copy()
    A0_2 = A0.copy()
    A0_types_2 = A0_types.copy()
    B_2 = B.copy()
    
    dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large = get_distance(A0_types,B,C2)
    #print(f"dist_index_to_dishonest:\t{dist_index_to_dishonest}\nnum_honest_test_nodes_le_index:\t{num_honest_test_nodes_le_index}\ndistance_not_too_large: {distance_not_too_large}")
    n_decom = 0
    for idx in range(len(C2)):
        globals
        dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large = get_distance(A0_types,B,C2)
        #print(f"idx {idx}")
        i_C = C2[idx]    
        # if success
        if dist_index_to_dishonest.count(0)>7:
            if n_decom < k:
                l = []
                for i in range(k-n_decom):
                    l.append(B.pop(-1))
                remove_multiple_indices(A0,l)
                remove_multiple_indices(A0_types,l)
            break
        # if impossible  
        if not len(distance_not_too_large)>7:
            break
        # find the first possible C index = i
        if (not idx in set(distance_not_too_large)) or (not A0_types[i_C]):
            continue
        #print(f"idx: {idx} dist_index_to_dishonest:\t{dist_index_to_dishonest}, num_honest_test_nodes_le_index:\t{num_honest_test_nodes_le_index}, distance_not_too_large: {distance_not_too_large}")
        # number of Bs to remove = dist_index_to_dishonest[i] = n
        n = dist_index_to_dishonest[idx]
        if n+n_decom>k:
            break
        if n>upper_limit:
            continue
        # number of Bs between the last Dishonest C index and i = n1
        i_last_C = 0
        for i in range(idx,-1,-1):
            if not A0_types[C2[i]]:
                i_last_C = C2[i]
                break

        n1 = [j for j in range(len(B)) if i_last_C <= B[j] <= i_C and A0_types[B[j]]]
        if len(n1) >= n:
            n1 = n1[:n]
            l = [B[j] for j in n1]
            remove_multiple_indices(A0,l)
            remove_multiple_indices(A0_types,l)
            remove_multiple_indices_and_update(B,n1)
            n_decom += n
        else:
            len_n1 = len(n1)
            l = [B[j] for j in n1]
            remove_multiple_indices(A0,l)
            remove_multiple_indices(A0_types,l)
            remove_multiple_indices_and_update(B,n1)
            n_decom += len_n1
            len_n2 = n-len_n1
            
            n2 = [j for j in range(len(B)-1,-1,-1) if 0 <= B[j] <= i_last_C and A0_types[B[j]]]
           
            indices = list(range(len(n2)))
            combinations_of_indices = list(itertools.combinations(indices, len_n2))
            random.shuffle(combinations_of_indices)
            start_time = time.time()  # Record the start time
            timeout = 3  # Set a timeout in seconds
            for combination in combinations_of_indices:
                if time.time() - start_time > timeout:
                    print("Timeout reached, breaking out of the loop")
                    break 
                selected = [n2[i] for i in combination]
                A0_copy = copy.deepcopy(A0)
                A0_types_copy = copy.deepcopy(A0_types)
                B_copy = copy.deepcopy(B)
                decom_indices = [B_copy[j] for j in selected]
                remove_multiple_indices(A0_copy, decom_indices)
                remove_multiple_indices(A0_types_copy, decom_indices)
                remove_multiple_indices_and_update(B_copy, selected)
                dist_index_to_dishonest2, num_honest_test_nodes_le_index2, distance_not_too_large2 = get_distance(A0_types_copy, B_copy, C2)
                #if (distance_not_too_large2).count(0)>=(distance_not_too_large).count(0):
                if (dist_index_to_dishonest2).count(0)>(dist_index_to_dishonest).count(0):
                    n_decom += len_n2
                    remove_multiple_indices(A0, decom_indices)
                    remove_multiple_indices(A0_types, decom_indices)
                    remove_multiple_indices_and_update(B, selected)
                    break
            # number of extra Bs to remove between 0 and i, n2 = n-n1
         
    dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large = get_distance(A0_types,B,C2)
    #print(f"Final dist_index_to_dishonest:\t{dist_index_to_dishonest}, num_honest_test_nodes_le_index:\t{num_honest_test_nodes_le_index}, distance_not_too_large: {distance_not_too_large}")
    if dist_index_to_dishonest.count(0)>7:
        print(f"success - {dist_index_to_dishonest}")
        return True
    
    # TODO should at the same time ensure the next quorum have 4<dishonest nodes<7
   
    # Prepare for next next quorum
    A0 = A0_2
    A0_types = A0_types_2
    B = B_2
    dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large = get_distance(A0_types,B,C2)
    n_decom = 0
    # get indices for next next
    partition_index = (len(active_snodes) - k) // 2 
    swap_indices = []
    pulse_entropy : list[str] = []
    cur_block_height = len(blocks)
    block_start = cur_block_height-(9+PULSE_QUORUM_SIZE) + 1
    block_end = block_start+PULSE_QUORUM_SIZE
    for i in range(block_start, block_end):
        pulse_entropy.append(blocks[i].pulse_rand)
    for i in range(PULSE_QUORUM_SIZE):
        entropy = pulse_entropy[i]
        rng = quorum_rng(entropy, 'pulse')
        swap_index = i + uniform_distribution_portable(rng, partition_index)
        if swap_index in set(swap_indices):
            swap_indices.append(i)
        else:
            swap_indices.append(swap_index)
    swap_indices.sort()
    # add offset, number of C2 indices <= swap_indices[i]
    for i in range(len(swap_indices)):
        swap_indices[i] += len([j for j in C2 if j <= swap_indices[i]])
    C2 = swap_indices
    for idx in range(len(C2)):
        globals
        dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large = get_distance(A0_types,B,C2)
        i_C = C2[idx]    
        if dist_index_to_dishonest.count(0)>7:
            if n_decom < k:
                l = []
                for i in range(k-n_decom):
                    l.append(B.pop(-1))
                remove_multiple_indices(A0,l)
                remove_multiple_indices(A0_types,l)
            break
        if not len(distance_not_too_large)>7:
            break
        if (not idx in set(distance_not_too_large)) or (not A0_types[i_C]):
            continue
        n = dist_index_to_dishonest[idx]
        if n+n_decom>k:
            break
        if n>upper_limit:
            continue
        i_last_C = 0
        for i in range(idx,-1,-1):
            if not A0_types[C2[i]]:
                i_last_C = C2[i]
                break
        n1 = [j for j in range(len(B)) if i_last_C <= B[j] <= i_C and A0_types[B[j]]]
        if len(n1) >= n:
            n1 = n1[:n]
            l = [B[j] for j in n1]
            remove_multiple_indices(A0,l)
            remove_multiple_indices(A0_types,l)
            remove_multiple_indices_and_update(B,n1)
            n_decom += n
        else:
            len_n1 = len(n1)
            l = [B[j] for j in n1]
            remove_multiple_indices(A0,l)
            remove_multiple_indices(A0_types,l)
            remove_multiple_indices_and_update(B,n1)
            n_decom += len_n1
            len_n2 = n-len_n1
            
            n2 = [j for j in range(len(B)-1,-1,-1) if 0 <= B[j] <= i_last_C and A0_types[B[j]]]
           
            indices = list(range(len(n2)))
            combinations_of_indices = list(itertools.combinations(indices, len_n2))
            random.shuffle(combinations_of_indices)
            start_time = time.time()  # Record the start time
            timeout = 3  # Set a timeout in seconds
            for combination in combinations_of_indices:
                if time.time() - start_time > timeout:
                    print("Timeout reached, breaking out of the loop")
                    break 
                selected = [n2[i] for i in combination]
                A0_copy = copy.deepcopy(A0)
                A0_types_copy = copy.deepcopy(A0_types)
                B_copy = copy.deepcopy(B)
                decom_indices = [B_copy[j] for j in selected]
                remove_multiple_indices(A0_copy, decom_indices)
                remove_multiple_indices(A0_types_copy, decom_indices)
                remove_multiple_indices_and_update(B_copy, selected)
                dist_index_to_dishonest2, num_honest_test_nodes_le_index2, distance_not_too_large2 = get_distance(A0_types_copy, B_copy, C2)
                if (dist_index_to_dishonest2).count(0)>(dist_index_to_dishonest).count(0):
                    n_decom += len_n2
                    remove_multiple_indices(A0, decom_indices)
                    remove_multiple_indices(A0_types, decom_indices)
                    remove_multiple_indices_and_update(B, selected)
                    break
          
    dist_index_to_dishonest, _, _ = get_distance(A0_types,B,C2)
    C2 = C2_2
    dist_index_to_dishonest_next, _, _ = get_distance(A0_types,B,C2)
    #print(f"Final dist_index_to_dishonest:\t{dist_index_to_dishonest}, num_honest_test_nodes_le_index:\t{num_honest_test_nodes_le_index}, distance_not_too_large: {distance_not_too_large}")
    if dist_index_to_dishonest.count(0)>7 and dist_index_to_dishonest_next.count(0)>4:
        print(f"success for next next quorum - next: {dist_index_to_dishonest_next}, next next: {dist_index_to_dishonest}")
        return True

    return False

def find_decom_combinatorial2(C2,A0,A0_types,B, k):
    dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large = get_distance(A0_types,B,C2)
    n_decom = 0
    for idx in range(len(C2)):
        globals
        dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large = get_distance(A0_types,B,C2)
        print(f"idx {idx}")
        i_C = C2[idx]    
        # if success
        if dist_index_to_dishonest.count(0)>7:
            print("success")
            print(n_decom, len(A0))
            if n_decom < k:
                l = []
                for i in range(k-n_decom):
                    l.append(B[- i])
                remove_multiple_indices(A0,l)
                remove_multiple_indices(A0_types,l)
            print(len(A0))
            break
        # if impossible  
        if not len(distance_not_too_large)>7:
            break
        # find the first possible C index = i
        if (not idx in set(distance_not_too_large)) or (not A0_types[i_C]):
            continue
        print(f"idx: {idx} dist_index_to_dishonest:\t{dist_index_to_dishonest}, num_honest_test_nodes_le_index:\t{num_honest_test_nodes_le_index}, distance_not_too_large: {distance_not_too_large}")
        # number of Bs to remove = dist_index_to_dishonest[i] = n
        n = dist_index_to_dishonest[idx]
        if n+n_decom>k:
            break
        n_decom += n
        i_last_C = 0
        for i in range(idx,-1,-1):
            if not A0_types[C2[i]]:
                i_last_C = C2[i]
                break
        n1 = [j for j in range(len(B)) if 0 <= B[j] <= i_C and A0_types[B[j]]]
        
        for n_tmp in range(len(n1),-1,-1):
            n2_found = False
            # remove all n1 nodes in the safe range
            indices = list(range(len(n1)))
            combinations_of_indices = list(itertools.combinations(indices, n_tmp))
            # test combinations of n1 Bs to remove, with a 10s timeout
            for combination in combinations_of_indices:
                selected = [n1[i] for i in combination]
                A0_copy = copy.deepcopy(A0)
                A0_types_copy = copy.deepcopy(A0_types)
                B_copy = copy.deepcopy(B)
                decom_indices = [B_copy[j] for j in selected]
                remove_multiple_indices(A0_copy, decom_indices)
                remove_multiple_indices(A0_types_copy, decom_indices)
                remove_multiple_indices_and_update(B_copy, selected)
                dist_index_to_dishonest2, num_honest_test_nodes_le_index2, distance_not_too_large2 = get_distance(A0_types_copy, B_copy, C2)
                n2 = [j for j in range(len(B_copy)) if B_copy[j] <= i_last_C and A0_types[B_copy[j]]]
                if (dist_index_to_dishonest2).count(0)>=(dist_index_to_dishonest).count(0):
                    n2_len = n-n_tmp
                    # number of extra Bs to remove between 0 and i, n2 = n-n1
                    if n2_len>0 and len(n2)>=n2_len:
                        indices_n2 = list(range(len(n2)))
                        combinations_of_indices_n2 = list(itertools.combinations(indices_n2, n2_len))
                        # TODO test combinations of n2 Bs to remove, with a 10s timeout
                        for combination_n2 in combinations_of_indices_n2:
                            A0_copy2 = copy.deepcopy(A0_copy)
                            A0_types_copy2 = copy.deepcopy(A0_types_copy)
                            B_copy2 = copy.deepcopy(B_copy)
                            selected_n2 = [n2[i] for i in combination_n2]
                            remove_B_indices = []
                            try:
                                decom_indices_n2 = [B_copy[j] for j in selected_n2]
                            except:
                                print(B_copy, selected_n2)
                            for i in decom_indices_n2:
                                for j in range(len(B)):
                                    if i == B[j]:
                                        remove_B_indices.append(j)
                            
                            remove_B_indices += selected
                            remove_B_indices.sort()
                            remove_multiple_indices(A0_copy2, decom_indices_n2)
                            remove_multiple_indices(A0_types_copy2, decom_indices_n2)
                            remove_multiple_indices_and_update(B_copy2, remove_B_indices)
                            dist_index_to_dishonest2, num_honest_test_nodes_le_index2, distance_not_too_large2 = get_distance(A0_types_copy2, B_copy2,C2)
                            if (dist_index_to_dishonest2).count(0)>(dist_index_to_dishonest).count(0):
                                remove_multiple_indices(A0, decom_indices + decom_indices_n2)
                                remove_multiple_indices(A0_types, decom_indices + decom_indices_n2)
                                remove_multiple_indices_and_update(B, remove_B_indices) 
                                n2_found = True
                                break
                    else:
                        remove_multiple_indices(A0, decom_indices)
                        remove_multiple_indices(A0_types, decom_indices)
                        remove_multiple_indices_and_update(B, selected) 
                        n2_found = True
                        combination_n2 = []
                        remove_B_indices = []
                if n2_found:
                    #print(f"found combination for n1 - combination: {combination}, decom_indices: {decom_indices}, n1: {n1}")
                    #print(f"found combination for n2 - combination: {combination_n2}, remove_B_indices: {remove_B_indices}, n2: {n2}")
                    break
            if n2_found:
                break
    dist_index_to_dishonest, num_honest_test_nodes_le_index, distance_not_too_large = get_distance(A0_types,B,C2)
    print(f"Final dist_index_to_dishonest:\t{dist_index_to_dishonest}, num_honest_test_nodes_le_index:\t{num_honest_test_nodes_le_index}, distance_not_too_large: {distance_not_too_large}")
    if dist_index_to_dishonest.count(0)>7:
        print("success")
        return True 
    return False

def find_decom_random(B,C):
    global adv_vote_success,active_snodes
    success = False

  
    A_test_last = copy.deepcopy(active_snodes)
    A_test_cur = copy.deepcopy(A_test_last)
    for next_n in range(1):
        candidate_indices = B.copy()
        for i in range(len(B)-1,-1,-1):
            A_test_cur = copy.deepcopy(A_test_last)
            candidate_indices.pop(-1)
            remove_multiple_indices(A_test_cur,candidate_indices)
            
            C,A_test_cur = test_next_pulse_quorum(A_test_cur,next_n)
            C.sort()
            n = sum(1 for i in range(PULSE_QUORUM_SIZE) if not A_test_cur[i].isHonest)
            if n > 7:
                adv_vote_success += 1
                success = True
                break
        if success:
            print("success")
            return True
            
        A_test_last = A_test_cur 


global_A0 = []
global_A0_types = []
global_C2 = []
global_k = 0
def find_decom_lookahead(global_C2,global_A0,global_A0_types,B,global_k):
    upper_limit = 13
    dist_index_to_dishonest_next_k, num_honest_test_nodes_le_index, distance_not_too_large_next_k = get_distance_lookahead(global_A0_types,B,global_C2)
    if (len(distance_not_too_large_next_k[0])>7):
        return test_lookahead(dist_index_to_dishonest_next_k,num_honest_test_nodes_le_index)
        quit()
    return False # TEST


sum_success = 0
max_cnt = 100
cur_cnt = 0
def find_nodes_to_decom() -> int:
    global cur_cnt,sum_success,max_cnt, active_snodes, decom_snodes, removed_snodes, service_node_voting_test_snodes_active, service_node_voting_test_snodes_decom, adv_vote_total, adv_vote_success,print_next_pulse
    adv_vote_total += 1
    # filter B to include only honest nodes
    B = [service_node_voting_test_snodes_active[i] for i in range(len(service_node_voting_test_snodes_active)) if active_snodes[service_node_voting_test_snodes_active[i]].isHonest] # and service_node_voting_test_snodes_active[i]<950]
    sizeB = len(B)
    B.sort()
    n_smaller_Bs = len([B[i] for i in range(len(B)) if B[i]<TOTAL_NODES//2])
    min_k = min(2, (len(B) - n_smaller_Bs))
    max_k = min(len(B)//2,int (n_smaller_Bs //2 + (len(B) - n_smaller_Bs)))
    
    min_k = min(0, (len(B) - n_smaller_Bs))
    max_k = int (n_smaller_Bs //1.5 + (len(B) - n_smaller_Bs))
    print(cur_cnt)
    cur_cnt+=1
    
    test_random = False
    if test_random:
        B = [service_node_voting_test_snodes_active[i] for i in range(len(service_node_voting_test_snodes_active)) if active_snodes[service_node_voting_test_snodes_active[i]].isHonest] # and service_node_voting_test_snodes_active[i]<950]
        B.sort()
        #print(f"current k: {k}")
        C,A = test_next_pulse_quorum(active_snodes)
        C.sort()
        C2, A2 = test_next_pulse_quorum_remove_k(active_snodes,0)
        C2.sort()
        #A_keys = [snode.pubkey for snode in A]
        #A2_keys = [snode.pubkey for snode in A2]
        A0 = copy.deepcopy(active_snodes)
        A0.sort(key=lambda node: node.blocksSinceLastValidate, reverse=True)
        A0_keys = [snode.pubkey for snode in A0]
        A0_types = [snode.isHonest for snode in A0]
        if find_decom_random(B, C2):
            sum_success += 1
    else:
        for k in range(max_k,min_k,-1):
            B = [service_node_voting_test_snodes_active[i] for i in range(len(service_node_voting_test_snodes_active)) if active_snodes[service_node_voting_test_snodes_active[i]].isHonest] # and service_node_voting_test_snodes_active[i]<950]
            B.sort()
            #print(f"current k: {k}")
            C,A = test_next_pulse_quorum(active_snodes)
            C.sort()
            C2, A2 = test_next_pulse_quorum_remove_k(active_snodes,k)
            C2.sort()
            #A_keys = [snode.pubkey for snode in A]
            #A2_keys = [snode.pubkey for snode in A2]
            A0 = copy.deepcopy(active_snodes)
            A0.sort(key=lambda node: node.blocksSinceLastValidate, reverse=True)
            A0_keys = [snode.pubkey for snode in active_snodes]
            A0_types = [snode.isHonest for snode in A0]
            #if find_decom_lookahead(C2, A0_keys, A0_types, B, k):
            if find_decom_combinatorial(C2, A0_keys, A0_types, B, k):
                sum_success += 1
                break
    
    if cur_cnt==max_cnt:
        print(f"success rate: {sum_success}/{max_cnt}")
        quit()
    return


def find_good_block_data() -> Block:
    global adv_pulse_total, adv_pulse_success
    adv_pulse_total += 1
    cnt = 0
    n = 0
    start_time = time.time()
    while(True):
        pulse_rand = generate_random_hash()
        block_hash = hash(pulse_rand)
        current_time = time.time()
        elapsed_time = current_time - start_time
        if elapsed_time > PULSE_TIME_OUT:
            #print("find_good_block_data - PULSE_TIME_OUT reached")
            break
        node_indices = generate_voting_quorum(block_hash)  # call generate_voting_quorum with the block_hash
        n = sum(1 for i in node_indices[:VOTING_QUORUM_SIZE] if(not active_snodes[i].isHonest)) 
        if (7<=n):  # if the next voting validators are dominated by adversary
            #print(f"find_good_block_data - good block hash found after {cnt} hashes. Next voting quorum has {n} bad nodes")
            adv_pulse_success += 1
            break
        cnt += 1
    return Block(block_hash,pulse_rand)


def generate_voting_quorum(block_hash):
    # seed rng with block_hash, shuffle the list as for Oxen to determine the validators and test nodes
    random.seed(block_hash)
    snodes = copy.deepcopy(active_snodes) + copy.deepcopy(decom_snodes)
    Y = len(active_snodes)
    Z = len(snodes)
    N = VOTING_QUORUM_SIZE
    # shuffle index [0,Y)
    partial_0Y = list(range(Y))
    random.shuffle(partial_0Y)
    # shuffle [N,Z)
    partial_NZ = partial_0Y[N:] + list(range(Y,Z))
    random.shuffle(partial_NZ)
    shuffled_indices =  partial_0Y[:N] + partial_NZ
    return shuffled_indices



def generate_pulse_quorum():
    global active_snodes, blocks, print_next_pulse
    # Sort active nodes based on blocksSinceLastValidate in descending order
    active_snodes.sort(key=lambda node: node.blocksSinceLastValidate, reverse=True)
    # increment time
    for i in range(len(active_snodes)):
        active_snodes[i].blocksSinceLastValidate += 1
    # Order the candidates so the first half nodes in the list are the validators for this round
    partition_index = len(active_snodes) // 2
    indices = []
    pulse_entropy : list[str] = []
    cur_block_height = len(blocks)
    block_start = cur_block_height-(9+PULSE_QUORUM_SIZE)
    block_end = block_start+PULSE_QUORUM_SIZE
    for i in range(block_start, block_end):
        pulse_entropy.append(blocks[i].pulse_rand)
    #print(f"pulse_entropy {pulse_entropy}")
    for i in range(PULSE_QUORUM_SIZE):
        entropy = pulse_entropy[i]
        rng = quorum_rng(entropy, 'pulse')
        validators_available = len(active_snodes) - i
        swap_index = i + uniform_distribution_portable(rng, min(partition_index, validators_available))
        tmp =  active_snodes[i]
        active_snodes[i] =  active_snodes[swap_index]
        active_snodes[swap_index] = tmp
        active_snodes[i].blocksSinceLastValidate = 0
        if swap_index in set(indices):
            indices.append(i)
        else:
            indices.append(swap_index)
    if print_next_pulse:
        indices.sort()
        n = sum(1 for i in range(PULSE_QUORUM_SIZE) if(not active_snodes[i].isHonest))
        x = [active_snodes[i].pubkey for i in range(PULSE_QUORUM_SIZE)]
        x.sort()
        print(f"Pulse - swap indices:\t{indices}, n: {n}, keys: \t{x}")
        print_next_pulse = False
    return 


def test_next_pulse_quorum(nodes,next_n=0):
    global blocks
    pulse_candidates = copy.deepcopy(nodes)
    pulse_candidates.sort(key=lambda node: node.blocksSinceLastValidate, reverse=True)
    partition_index = len(pulse_candidates) // 2
    swap_indices = []
    pulse_entropy : list[str] = []
    cur_block_height = len(blocks)
    block_start = cur_block_height-(9+PULSE_QUORUM_SIZE) + next_n
    block_end = block_start+PULSE_QUORUM_SIZE
    for i in range(block_start, block_end):
        pulse_entropy.append(blocks[i].pulse_rand)
    for i in range(PULSE_QUORUM_SIZE):
        entropy = pulse_entropy[i]
        rng = quorum_rng(entropy, 'pulse')
        validators_available = len(pulse_candidates) - i
        swap_index = i + uniform_distribution_portable(rng, min(partition_index, validators_available))
        tmp =  pulse_candidates[i]
        pulse_candidates[i] =  pulse_candidates[swap_index]
        pulse_candidates[swap_index] = tmp
        pulse_candidates[i].blocksSinceLastValidate = 0
        if swap_index in set(swap_indices):
            swap_indices.append(i)
        else:
            swap_indices.append(swap_index)
    return swap_indices,pulse_candidates


def test_next_pulse_quorum_remove_k(nodes,k,next_n=0):
    global blocks
    pulse_candidates = copy.deepcopy(nodes)
    pulse_candidates.sort(key=lambda node: node.blocksSinceLastValidate, reverse=True)
    partition_index = (len(pulse_candidates) - k) // 2 
    swap_indices = []
    pulse_entropy : list[str] = []
    cur_block_height = len(blocks)
    block_start = cur_block_height-(9+PULSE_QUORUM_SIZE) + next_n
    block_end = block_start+PULSE_QUORUM_SIZE
    for i in range(block_start, block_end):
        pulse_entropy.append(blocks[i].pulse_rand)
    for i in range(PULSE_QUORUM_SIZE):
        entropy = pulse_entropy[i]
        rng = quorum_rng(entropy, 'pulse')
        validators_available = len(pulse_candidates) - i - k
        swap_index = i + uniform_distribution_portable(rng, min(partition_index, validators_available))
        tmp =  pulse_candidates[i]
        pulse_candidates[i] =  pulse_candidates[swap_index]
        pulse_candidates[swap_index] = tmp
        pulse_candidates[i].blocksSinceLastValidate = 0
        if swap_index in set(swap_indices):
            swap_indices.append(i)
        else:
            swap_indices.append(swap_index)
    return swap_indices,pulse_candidates

def service_node_voting():
    global decom_snodes, active_snodes, blocks, service_node_voting_validators, service_node_voting_test_snodes_active, service_node_voting_test_snodes_decom
    block_hash = blocks[-1].hash
    indices = generate_voting_quorum(block_hash)
    service_node_voting_validators = []
    service_node_voting_test_snodes_active = []
    service_node_voting_test_snodes_decom = []
    for i in range(VOTING_QUORUM_SIZE):
        service_node_voting_validators.append(indices[i])
    for i in range(VOTING_QUORUM_SIZE,(VOTING_QUORUM_SIZE+50)):
        if indices[i] < len(active_snodes):
            service_node_voting_test_snodes_active.append(indices[i])
        else:
            service_node_voting_test_snodes_decom.append(indices[i]-len(active_snodes))

    find_nodes_to_decom()


def init(): # init the network
    global blocks, active_snodes
    # add NUM_EXISTING_BLOCKS random blocks to blocks
    blocks = [Block(binascii.hexlify(bytearray(random.getrandbits(8) for _ in range(32))).decode('ascii'),
                binascii.hexlify(bytearray(random.getrandbits(8) for _ in range(32))).decode('ascii'))
          for _ in range(NUM_EXISTING_BLOCKS)]
    # add 900 dishonest node and 1100 honest nodes to snodes
    # - randomly assign blocksSinceLastValidate for each node
    # - all nodes are active
    n = int(ADVERSARY_CONFIG * TOTAL_NODES)
    active_snodes = [SNode(i, False, random.randint(0, NUM_EXISTING_BLOCKS)) for i in range(n)] + [SNode(i, True, random.randint(0, NUM_EXISTING_BLOCKS)) for i in range(n,TOTAL_NODES)]
    random.shuffle(active_snodes)

def main():
    global blocks,active_snodes,removed_snodes
    #test_uniform_distribution_portable()

    init()
    n = sum(1 for node in active_snodes if(not node.isHonest))
    print(f"adversary controls {n/len(active_snodes)*100}% of the network ({n}/{len(active_snodes)})")
    i_cur = 0
    for i in range(MAX_ITERATION):    # each iteration simulates a Pulse round
        if (i//100 > i_cur):
            i_cur+=1
            n = sum(1 for node in active_snodes if(not node.isHonest))
            percentage = n/len(active_snodes)*100
            print(f"iteration {i} - adversary controls {percentage}% of the network ({n}/{len(active_snodes)})")
            if (percentage > 90):
                break
        # get quorum members using the get_quorum method, and reset their TimeSinceLastValidate
        generate_pulse_quorum()
        blocks = []
        for _ in range(23):
            block = Block(binascii.hexlify(bytearray(random.getrandbits(8) for _ in range(32))).decode('ascii'),
                binascii.hexlify(bytearray(random.getrandbits(8) for _ in range(32))).decode('ascii'))
            blocks.append(block)
        service_node_voting()
        # TODO print stats
    n = sum(1 for node in active_snodes if(not node.isHonest))
    print(f"adversary controls {n/len(active_snodes)*100}% of the network ({n}/{len(active_snodes)})")
    print(f"decom snodes: {len(decom_snodes)}")
    print(f"removed snodes: {len(removed_snodes)}")



if __name__ == "__main__":
    main()
