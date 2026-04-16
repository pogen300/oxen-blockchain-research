import os


def _float_from_env(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    return float(value)


def _str_from_env(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    return value

INT_MAX = 2**64-1
# state-change transaction
ACTIVE2DECOM = 0
DECOM2REMOVE = 1
RECOM = 2
# logging
ENABLE_COLOR_OUTPUT = False
QUORUM_COL_WIDTH = 60
# search algo limits
SEARCH_ALGO_N2_POOL_SIZE = 14
SEARCH_ALGO_MAX_COMBINATIONS = 256
# size for each quorum. matches the mainnet's configuration
PULSE_QUORUM_SIZE = 25 # mitigated: 25, else: 12
PULSE_MIN_SIG = 16 # mitigated: 16, else: 7
VOTING_QUORUM_SIZE = 10 
VOTING_WORKER_SIZE = 50
VOTING_MIN_SIG =7
DECOM_THRESHOLD = 1000 # the grace period depends on the node's participation in the past but 1000 block is a reasonable value
TOTAL_NODES = 2000 # 2000 nodes is similar to the size of mainnet
NUM_EXISTING_BLOCKS = 100 # initialize the network with 100 blocks to source entropy from
MAX_ITERATION = 10000 # number of iterations for the algorithm terminates if no success
PULSE_TIME_OUT = 5 # for local hash computation timeout
OBL_TIMEOUT=20
SINGLE_SEARCH_TIMEOUT = 5
VOTE_LIFE = 65 
# variables
ADVERSARY_CONFIG = _float_from_env("OXEN_ADVERSARY_CONFIG", 0.31) # fraction of adversary nodes
RANDOM_SEED = _str_from_env("OXEN_RANDOM_SEED", '1') # seed for the rng to make the simulated result reproducable
REORG_BUFFER = 11 # V3.1 set this to anything other than 11 (the intended reorgBuffer) to simulate the effect of late/early voting
TEST_V4 = False # V4 immediate dereg
TEST_V3 = True # V3.2 revoting
