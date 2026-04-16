import logging
from utils import hash
from enum import Enum
from globals import ENABLE_COLOR_OUTPUT

class CustomFormatter(logging.Formatter):
    pink = "\x1b[35m"
    green = "\x1b[32m"
    grey = "\x1b[38;20m"
    yellow = "\x1b[33;20m"
    red = "\x1b[31;20m"
    bold_red = "\x1b[31;1m"
    reset = "\x1b[0m"
    plain_format = "%(message)s"

    FORMATS = {
        logging.DEBUG: green + plain_format + reset,
        logging.INFO: pink + plain_format + reset,
        logging.WARNING: yellow + plain_format + reset,
        logging.ERROR: red + plain_format + reset,
        logging.CRITICAL: bold_red + plain_format + reset
    }

    def format(self, record):
        if ENABLE_COLOR_OUTPUT:
            log_fmt = self.FORMATS.get(record.levelno, self.plain_format)
        else:
            log_fmt = self.plain_format
        formatter = logging.Formatter(log_fmt)
        return formatter.format(record)
        
class DecomData(object):
    index : int
    pubkey : int
    def __init__(self, index,pubkey):
        self.index = index
        self.pubkey = pubkey

class Status(Enum):
    ACTIVE = 0
    DECOMMED = 1
    REMOVED = 2
    
class SNode(object):
    pubkey : int
    isHonest : bool
    blocksSinceLastValidate : int # start with 0, increment after each round, reset after it is chosen as a validator
    status : Status
    blocksSinceLastDecom : int = 0
    def __init__(self, pubkey, isHonest, blocksSinceLastValidate):
        self.pubkey = pubkey
        self.isHonest = isHonest
        self.blocksSinceLastValidate = blocksSinceLastValidate
        self.status = Status.ACTIVE
    def decom(self):
        self.status = Status.DECOMMED
    def remove(self):
        self.status = Status.REMOVED
    def recom(self):
        if self.status == Status.DECOMMED:
            self.status = Status.ACTIVE
            self.blocksSinceLastValidate = 0

class ObligationQuorum():
    validators : list[int] = []
    workers : list[int] = []
    decommed_workers : list[int] = []
    def __init__(self, validators, workers, decommed_workers):
        self.validators = validators
        self.workers = workers
        self.decommed_workers = decommed_workers

class PulseQuorum():
    validators : list[int] = []
    producer : int = None
    def __init__(self, validators, producer):
        self.validators = validators
        self.producer = producer
           
class Transaction(object):
    block_height : int
    pubkey : int
    tx_type : int
    def __init__(self, block_height, pubkey, tx_type):
        self.pubkey = pubkey
        self.block_height = block_height
        self.tx_type = tx_type        
        
class Block:
    def __init__(self, hash: str, pulse_rand: str, txs: list[Transaction] | None = None):
        self.hash       = hash
        self.pulse_rand = pulse_rand
        self.txs        = txs if txs is not None else []
    def add_tx(self, tx : Transaction):
        self.txs.append(tx)
    def update_pulse_rand(self, pulse_rand):
        self.pulse_rand = pulse_rand
        self.hash = hash(pulse_rand)
    def add_obligation_quorum(self, quorum):
        self.obligation_quorum = quorum
                
class State(object):
    obligation_quorums : list[ObligationQuorum] = []
    pulse_quorums : list[PulseQuorum]
    blocks : list[Block] = []
    mempool : list[Transaction] = []
    block_height : int = 0
    service_node_list : list[SNode] = []

    def __init__(self):
        self.obligation_quorums = {}
        self.pulse_quorums = {}
        self.blocks = []
        self.mempool = []
        self.service_node_list = []

    def add_snodes(self, sns):
        self.service_node_list = sns
        self.snode_by_pubkey: dict[int, SNode] = {
            sn.pubkey: sn for sn in self.service_node_list
        }
        
    def get_snode(self, pubkey: int) -> SNode | None:
        return self.snode_by_pubkey.get(pubkey)
    
    def trim(self, k: int) -> None:
        if len(self.blocks) > k:
            del self.blocks[:-k]
        if len(self.obligation_quorums) > k:
            del self.obligation_quorums[:-k]
        if len(self.pulse_quorums) > k:
            del self.pulse_quorums[:-k]
        self.block_height = len(self.blocks)

    def block_add(self, block):
        self.blocks.append(block)
        self.block_height += 1
        
    def tx_add(self, tx):
        self.mempool.append(tx)
        
    def clear_mempool(self):
        self.mempool = []
        
    def remove_tx(self, tx):
        self.mempool.remove(tx)
        
    def add_pulse_quorum(self, quorum):
        self.pulse_quorums.append(quorum)
        
    def add_obligation_quorum(self, quorum):
        self.obligation_quorums.append(quorum)