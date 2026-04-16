import random
import time
import binascii
import copy
import logging
from data_types import *
from utils import *
from globals import *
from algorithms import *

logger = logging.getLogger("Oxen Simulation")
logger.setLevel(logging.DEBUG)
ch = logging.StreamHandler()
ch.setLevel(logging.DEBUG)
ch.setFormatter(CustomFormatter())
logger.addHandler(ch)

adv_pulse_total = 0
adv_pulse_success = 0
cnt_pulse_attack_attempt = 0
cnt_pulse_attack_success = 0
print_next_pulse = False
round = 0
iteration_cnt = 0
next_attacked_pulse_height = -1
rng = random.Random(RANDOM_SEED)
TEST_HEIGHT = 82
cnt_algorithm_wrong = 0
def quorum_log_str(sns):
    if not ENABLE_COLOR_OUTPUT:
        return "[" + ", ".join(str(sn.pubkey) for sn in sns) + "]"
    GREEN = "\033[92m"
    RED   = "\033[91m"
    RESET = "\033[0m"
    colored = [
        f"{GREEN if sn.isHonest else RED}{sn.pubkey}{RESET}"
        for sn in sns
    ]
    return ("[" + ", ".join(colored) + "]")
     
def find_nodes_to_decom(obligation_quorum, state) -> int:
    global cnt_pulse_attack_attempt, cnt_pulse_attack_success, iteration_cnt, next_attacked_pulse_height, cnt_algorithm_wrong
    decom_keys = []
    remove_keys = []
    success = False
    result = None
    blocks = state.blocks
    prediction_height = state.block_height + 1
    
    # state for next pulse (height i)
    # apply pending txs before making prediction
    sns_copy = apply_state_change_transactions(state, blocks[-1], copy.deepcopy(state.service_node_list), is_test = True) # pass a copy only
    active_snodes = get_sns_by_status(Status.ACTIVE, sns_copy)
    assert(len(obligation_quorum.decommed_workers)+len(obligation_quorum.workers)==VOTING_WORKER_SIZE)
    entropy = generate_pulse_entropy(blocks, state.block_height)
    swap_indices, quorum = generate_pulse_quorum(entropy, active_snodes, 0, True) # the active node list after next pulse

    # state for next next pulse (height i+1)
    entropy = generate_pulse_entropy(blocks, prediction_height)
    snodes1 = copy.deepcopy(active_snodes)
    _, honest_quorum = generate_pulse_quorum(entropy, snodes1, 0, True) # the active node list after next pulse
    # use the current obligation quorum's honest test nodes as decommission candidates
    honest_keys = []
    if (len(obligation_quorum.workers)>0):
        honest_keys = [key for key in obligation_quorum.workers if state.get_snode(key).isHonest]
    
    if TEST_V3:
        ks =  v3_get_revotable_workers(state)
        for k in ks:
            sn = state.get_snode(k)
            if sn is not None and sn.status == Status.ACTIVE and k not in honest_keys:
                honest_keys.append(k)
    active_snodes.sort(key=lambda sn: (sn.blocksSinceLastValidate, sn.pubkey), reverse=True)
    n_before = sum(1 for key in honest_quorum.validators if not state.get_snode(key).isHonest) # number of attacker validators in pulse quorum i+1
    if n_before < PULSE_MIN_SIG and len(honest_keys): # not enough attackers, try use our strategy if we have honest obligation quorum workers
        #logger.info(f"\tpredicted for iteration {iteration_cnt+1}: len: {len(active_snodes_after_pulse_copy)}, n: {n}, \t{[active_snodes_after_pulse_copy[i].pubkey for i in range(1,12)]}")
        cnt_pulse_attack_attempt += 1
        min_k = -1
        max_k = len(honest_keys)
        max_indices = max_k
        search_deadline = time.monotonic() + OBL_TIMEOUT
        for k in range(max_k,min_k,-1):
            if time.monotonic() >= search_deadline:
                logger.info(f"H {state.block_height} - OV1 strategy search timeout reached: {OBL_TIMEOUT}s")
                break
            snodes = copy.deepcopy(active_snodes) 
            snode_copy = copy.deepcopy(active_snodes) # the active node list after next pulse
            # pulse quorum validators for i + 1 after k removed nodes
            swap_indices, quorum = generate_pulse_quorum(entropy, snode_copy, k, True) 
            honest_indices = []
            for key in honest_keys:
                idx = find_index_for_key(key, snodes) # index of each worker in the active node list at height i+1
                if idx is not None: # an honest worker that was active when the obligation quorum was generated might have been decommissioned by the time the stored quorum runs
                    honest_indices.append(idx)
            honest_indices.sort()
            max_indices = len(honest_indices)
            if k >= max_indices:
                continue
            validators = swap_indices[1:]
            validators.sort()
            result = find_decom_combinatorial(snodes, honest_indices, validators, k)
            if result is not None and len(result):
                _, predicted_quorum = generate_pulse_quorum(entropy, snodes, 0, True)
                n=sum(1 for sn in snodes[1:PULSE_QUORUM_SIZE] if not sn.isHonest)
                if n>=PULSE_MIN_SIG:
                    success = True
                    cnt_pulse_attack_success += 1
                    next_attacked_pulse_height = prediction_height
                    decom_keys = result.copy()
                    q_pred = quorum_log_str(snodes[:PULSE_QUORUM_SIZE])
                    logger.info(
                        f"H {state.block_height} - pulse quorum (predict for H {prediction_height:>3}): "
                        f"{q_pred:<{QUORUM_COL_WIDTH}}  "
                        f"Success/Total: {cnt_pulse_attack_success}/{cnt_pulse_attack_attempt}, "
                        f"decommed {len(decom_keys)}, removed {len(remove_keys)}"
                    )
                    break
                else:
                    cnt_algorithm_wrong += 1
                    s = f"pulse quorum (predict for H {prediction_height:>3}): result doesn't match the actual quorum:\n"
                    s += f"\tswap indices: {swap_indices},\n\t actual quorum: {quorum_log_str(snodes[:PULSE_QUORUM_SIZE])}\n\t predicted quorum:  {quorum.validators}\n"
                    s += f"\thonest nodes: {honest_keys}, remove length: {len(result)}"
                    s += f"\tsnodes (before swap) active_snodes: {quorum_log_str(active_snodes)}"
                    s += f"\tsnodes (before swap) snodes: {quorum_log_str(snodes)}"
                    s += f"\tsnodes (before swap) snode_copy: {quorum_log_str(snode_copy)}"
                    print(s)
                    break
    elif not (n_before<PULSE_MIN_SIG):
        logger.info(
            f"H {state.block_height} - pulse quorum (predict for H {prediction_height:>3}) is already controlled by attackers"
        )
    elif not len(honest_keys):
        logger.info(
            f"H {state.block_height} - all obligation quorum workers are attackers, no decommission candidate"
        )
    if (not success) and (len(honest_keys) and n_before<PULSE_MIN_SIG): # decom all honest test snodes
        decom_keys = honest_keys
        logger.info(
            f"H {state.block_height} - failed to find a decommission comibination, decommission all honest workers instead "
            f"Success/Total: {cnt_pulse_attack_success}/{cnt_pulse_attack_attempt}"
        )
    return decom_keys, remove_keys


def find_good_block_data(block_template, state) -> Block:
    global adv_pulse_success,adv_pulse_total
    start_time = time.time()
    tmp_pulse_rand = generate_random_hash(rng)
    while(True):
        pulse_rand = generate_random_hash(rng)
        block_hash = hash(pulse_rand)
        current_time = time.time()
        elapsed_time = current_time - start_time
        if elapsed_time > PULSE_TIME_OUT:
            break
        predicted_quorum = generate_voting_quorum(block_hash, state)  # call generate_voting_quorum with the block_hash
        n_attacker_validators = sum(1 for key in predicted_quorum.validators if(not state.get_snode(key).isHonest))
        if (VOTING_MIN_SIG<=n_attacker_validators):
            tmp_pulse_rand = pulse_rand
            adv_pulse_success += 1
            adv_pulse_total += 1
            break
    block_template.update_pulse_rand(tmp_pulse_rand)
    return block_template


def generate_voting_quorum(block_hash, state):
    # seed rng with block_hash, shuffle the list as for Oxen to determine the validators and test nodes
    active_snodes = copy.deepcopy(get_sns_by_status(Status.ACTIVE, state.service_node_list)) 
    decom_snodes =  copy.deepcopy(get_sns_by_status(Status.DECOMMED, state.service_node_list))
    active_snodes.sort(key=lambda sn: sn.pubkey)
    decom_snodes.sort(key=lambda sn: sn.pubkey)
    snodes = copy.deepcopy(active_snodes) + copy.deepcopy(decom_snodes)
    service_node_voting_validators : list[SNode] = []
    service_node_voting_test_snodes_active : list[SNode] = []
    service_node_voting_test_snodes_decom : list[SNode] = []
    
    shuffled_indices = get_shuffled_indices(len(active_snodes), len(snodes), VOTING_QUORUM_SIZE, block_hash)
    for i in range(VOTING_QUORUM_SIZE):
        service_node_voting_validators.append(active_snodes[shuffled_indices[i]].pubkey)
    for i in range(VOTING_QUORUM_SIZE,(VOTING_QUORUM_SIZE+VOTING_WORKER_SIZE)):
        if shuffled_indices[i] < len(active_snodes):
            service_node_voting_test_snodes_active.append(active_snodes[shuffled_indices[i]].pubkey)
        else:
            service_node_voting_test_snodes_decom.append(decom_snodes[shuffled_indices[i]-len(active_snodes)].pubkey)
    quorum = ObligationQuorum(
        service_node_voting_validators, 
        service_node_voting_test_snodes_active, 
        service_node_voting_test_snodes_decom
        )
    return quorum

def swap(i, swap_index, sns):
    tmp =  sns[i]
    sns[i] =  sns[swap_index]
    sns[swap_index] = tmp
    sns[i].blocksSinceLastValidate = 0
    return sns

def generate_pulse_entropy(blocks, target_block_height):
    pulse_entropy : list[str] = []
    block_start = target_block_height-(9+PULSE_QUORUM_SIZE)
    block_end = block_start+PULSE_QUORUM_SIZE
    for i in range(block_start, block_end):
        pulse_entropy.append(blocks[i].pulse_rand)
    return pulse_entropy

def generate_pulse_quorum(entropy, sns, k, is_test): # k: number of nodes to be removed
    len_sns = len(sns) - k
    sns.sort(key=lambda sn: (sn.blocksSinceLastValidate, sn.pubkey), reverse=True)
    swap_indices = generate_pulse_indices(entropy, len_sns)
    sns = apply_pulse_swap_indices(sns, swap_indices)
    return swap_indices, PulseQuorum(
        [sn.pubkey for sn in sns[1:PULSE_QUORUM_SIZE]], 
        sns[0].pubkey
        )

def apply_pulse_swap_indices(sns: list[SNode], swap_indices: list[int]):
    for sn in sns:
        sn.blocksSinceLastValidate += 1
    for i, idx in enumerate(swap_indices):
        swap(i, idx, sns)
    return sns

def generate_pulse_indices(pulse_entropy, len_sns):
    swap_indices = []
    swap_indices.append(0)
    partition_index = len_sns // 2 
    for i in range(1,PULSE_QUORUM_SIZE):
        entropy = pulse_entropy[i]
        r = quorum_rng(entropy, 'pulse')
        validators_available = len_sns - i
        swap_index = i + uniform_distribution_portable(r, min(partition_index, validators_available))
        if swap_index in set(swap_indices):
            swap_indices.append(i)
        else:
            swap_indices.append(swap_index)
    return swap_indices
    
def service_node_voting(state):
    block_height = state.block_height
    if len(state.obligation_quorums) > REORG_BUFFER:
        obligation_quorum = state.obligation_quorums[block_height-REORG_BUFFER]
        txs = []        
        n = sum(1 for key in obligation_quorum.validators if(not state.get_snode(key).isHonest)) 
        if (n>=VOTING_MIN_SIG):  # if the validators are dominated by adversary
            if TEST_V4:
                decom_keys = []
                remove_keys = [key for key in obligation_quorum.workers if state.get_snode(key).isHonest]
            else:
                decom_keys, remove_keys = find_nodes_to_decom(obligation_quorum, state) # call find_nodes_to_decom to strategically decommission nodes so that we can manipulate the next quorum composition
            for k in decom_keys:
                txs.append(Transaction(block_height, k ,ACTIVE2DECOM))
            for k in remove_keys:
                txs.append(Transaction(block_height, k ,DECOM2REMOVE))
        elif (n>=3):
            # don't allow honest node being recommissioned
            pass
        else: # honest quorum, recommission any decommissioned test nodes
            n_honest_validators = sum(1 for key in obligation_quorum.validators if state.get_snode(key).isHonest and state.get_snode(key).status == Status.ACTIVE)
            if n_honest_validators >= VOTING_MIN_SIG:
                for w in obligation_quorum.decommed_workers:
                    txs.append(Transaction(block_height,w,RECOM))
        
        # remove all decommed test snodes who has been decommed for many blocks
        decommed_snodes = [state.get_snode(key) for key in obligation_quorum.decommed_workers]
        for sn in decommed_snodes:
            if sn.blocksSinceLastDecom > DECOM_THRESHOLD:
                txs.append(Transaction(block_height, sn.pubkey, DECOM2REMOVE))
                
        add_transactions(txs, state)

def v3_get_revotable_workers(state):
    revotable_workers = []
    total_quorums = len(state.obligation_quorums)
    k = min(total_quorums, VOTE_LIFE)
    end = total_quorums - REORG_BUFFER
    start = max(0, end - k)
    recent_quorums = state.obligation_quorums[start:end]
    for q in recent_quorums:
        n = sum(1 for key in q.validators if not state.get_snode(key).isHonest) 
        if n >= VOTING_MIN_SIG:
            honest_keys = [key for key in q.workers if state.get_snode(key).isHonest]
            honest_keys += [key for key in q.decommed_workers if state.get_snode(key).isHonest]
            revotable_workers += honest_keys
    revotable_workers = list(dict.fromkeys(revotable_workers))
    return revotable_workers
            
def add_transactions(txs, state):
    for tx in txs:
        state.tx_add(tx)
        #print(f"add_transactions - H {state.block_height} added tx.pubkey {tx.pubkey}")
    
def apply_state_change_transactions(state, block, sns, is_test= False):
    n_decom = 0
    n_recom = 0
    n_remove = 0
    for tx in block.txs:
        sn = next((sn for sn in sns if sn.pubkey == tx.pubkey), None)
        if sn is not None:
            if tx.tx_type == ACTIVE2DECOM:
                if TEST_V4: 
                    n_remove += 1
                    sn.remove()
                else:        
                    sn.decom()
                    n_decom += 1
            elif tx.tx_type == DECOM2REMOVE:
                n_remove += 1
                sn.remove()
            else:
                sn.blocksSinceLastDecom = 0
                sn.recom()
                n_recom+=1
    if (n_recom or n_decom or n_remove) and not is_test:
        print(f"H {state.block_height} - recommissioned {n_recom}, decommissioned {n_decom}, removed {n_remove}")
    return sns

# add txs to the block
def add_txs_to_block(block_template, state):
    for tx in state.mempool:
        block_template.add_tx(tx)
    state.clear_mempool()
    return block_template
        
def pulse(quorum, state):
    global adv_pulse_total
    block_template = Block(binascii.hexlify(bytearray(random.getrandbits(8) for _ in range(32))).decode('ascii'), binascii.hexlify(bytearray(random.getrandbits(8) for _ in range(32))).decode('ascii'))
    block_template = add_txs_to_block(block_template, state)
    n_attacker = sum(1 for key in quorum.validators if not  state.get_snode(key).isHonest)
    if n_attacker >= PULSE_MIN_SIG:
        adv_pulse_total += 1
        block_template = find_good_block_data(block_template, state)
    return block_template
    
def init(state): # init the network
    # add NUM_EXISTING_BLOCKS random blocks to blocks
    random.seed(RANDOM_SEED)
    blocks = [Block(binascii.hexlify(bytearray(random.getrandbits(8) for _ in range(32))).decode('ascii'), binascii.hexlify(bytearray(random.getrandbits(8) for _ in range(32))).decode('ascii')) for _ in range(NUM_EXISTING_BLOCKS)]
    # - randomly assign blocksSinceLastValidate for each node
    # - all nodes are active
    n = int(ADVERSARY_CONFIG * TOTAL_NODES)
    sns = [SNode(i, False, random.randint(0, NUM_EXISTING_BLOCKS)) for i in range(n)] + [SNode(i, True, random.randint(0, NUM_EXISTING_BLOCKS)) for i in range(n,TOTAL_NODES)]
    random.shuffle(sns)
    state.blocks = blocks
    state.add_snodes(sns)
    
    state.obligation_quorums = [
        ObligationQuorum(
            validators=[sn.pubkey for sn in sns[:VOTING_QUORUM_SIZE]],
            workers=[sn.pubkey for sn in sns[VOTING_QUORUM_SIZE:VOTING_QUORUM_SIZE+VOTING_WORKER_SIZE]],
            decommed_workers=[]
        )
        for _ in range(NUM_EXISTING_BLOCKS)
    ]

    state.pulse_quorums = [
        PulseQuorum(
            validators=[sn.pubkey for sn in sns[1:PULSE_QUORUM_SIZE]],
            producer=sns[0].pubkey)
        for _ in range(NUM_EXISTING_BLOCKS)
    ]
    
def get_sns_by_status(status : Status, sns_copy):
    return [sn for sn in sns_copy if sn.status == status]


def main():
    global round, iteration_cnt, adv_pulse_total, adv_pulse_success
    state : State = State()
    init(state)
    n = sum(1 for node in state.service_node_list if (not node.isHonest))
    print(f"adversary controls {n/len(state.service_node_list)*100}% of the network ({n}/{len(state.service_node_list)})")
    i_cur = 0
    i = 0
    while True:
        iteration_cnt = i
        active_snodes = get_sns_by_status(Status.ACTIVE, state.service_node_list)
        if (i//100 > i_cur):
            i_cur+=1
            n_attacker = sum(1 for sn in state.service_node_list if(not sn.isHonest))
            percentage = n_attacker/len(active_snodes)*100
            print(f"iteration {iteration_cnt} - adversary controls {percentage}% of the network ({n_attacker}/{len(active_snodes)})")
            
            if (percentage > 80 or i >= MAX_ITERATION):
                n = sum(1 for node in active_snodes if(not node.isHonest))
                print(f"adversary controls {n/len(active_snodes)*100}% of the network ({n}/{len(active_snodes)})")
                print(f"Attack 1: {adv_pulse_success}/{adv_pulse_total}")
                print(f"Attack 2: {cnt_pulse_attack_success}/{cnt_pulse_attack_attempt}")
                print(f"decom snodes: {len(get_sns_by_status(Status.DECOMMED, state.service_node_list))}")
                print(f"removed snodes: {len(get_sns_by_status(Status.REMOVED, state.service_node_list))}")
                print(f"cnt_algorithm_wrong: {cnt_algorithm_wrong}")
                quit()
        # get quorum members using the get_quorum method, and reset their TimeSinceLastValidate
        entropy = generate_pulse_entropy(state.blocks, state.block_height)
        si, quorum = generate_pulse_quorum(entropy, active_snodes, 0, False) # the active node list after next pulse  
        if state.block_height == next_attacked_pulse_height:
            q_act = quorum_log_str(active_snodes[:PULSE_QUORUM_SIZE])
            logger.debug(
                f"H {state.block_height} - pulse quorum (actual  for H {state.block_height:>3}): "
                f"{q_act:<{QUORUM_COL_WIDTH}}"
            )
        state.add_pulse_quorum(quorum)
        # run pulse to produce new block
        block = pulse(quorum, state)
        state.block_add(block)
        # increment decommed node's decom counter
        decommed_snodes = get_sns_by_status(Status.DECOMMED, state.service_node_list)
        for sn in decommed_snodes:
            sn.blocksSinceLastDecom += 1

        obligation_quorum = generate_voting_quorum(block.hash, state)
        state.add_obligation_quorum(obligation_quorum)
        service_node_voting(state)
        apply_state_change_transactions(state, block, state.service_node_list)
        
        i+=1

if __name__ == "__main__":
    main()
