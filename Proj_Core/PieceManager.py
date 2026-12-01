from ConfigReader import read_common_cfg
from ConfigReader import read_peer_info
from Message import bytes_to_bits
from math import ceil
import random
import threading


cfg = read_common_cfg()
lock = threading.Lock()
#getter functions

def get_packet_piece_indexes(index: int) -> list[int]:
    #first byte: [0, 1, 2, 3, 4, 5, 6, 7]
    #second byte: [8, 9, 10, 11, 12, 13, 14, 15]
    start = index * 8
    numPieces = piece_number()
    end = min(start + 8, numPieces)
    return list(range(start, end))

def piece_to_packet_and_bit(piece_idx: int) -> tuple[int, int]:
    #find a certain packet in which bytes the piece is located
    #for exammple file_size = 10000232, piece_size = 32768. And the 306th packet(index 305) is at the second bit(index 1) of the 38th byte
    pkt_idx = piece_idx // 8
    bit_pos = piece_idx % 8
    return pkt_idx, bit_pos  #return(305,1)

def getFileSize():
    return cfg["FileSize"]
def getPieceSize():
    return cfg["PieceSize"]

#setter function
def setbitfield0():
    bitfield= [False]*piece_number(cfg);
    return bitfield;

def piece_number():
    file_size = cfg["FileSize"]
    piece_size = cfg["PieceSize"]
    pieces = ceil(file_size/piece_size)
    return pieces


peers_list = read_peer_info()

def peer_has_file(peers_list):
    peer_availability = {}
    n = piece_number()
    for peer in peers_list:
        if peer["has_file"] == 1:
            bool_list = [True]*n
        else:
            bool_list = [False]*n
        peer_availability[peer["peer_id"]] = bool_list
    return peer_availability

peer_availability = peer_has_file(peers_list)
requested_pieces = {}

def eligible_pieces(local_peer_id, neighbor_peer_id):
    eligible = []
    local_peer_bool = peer_availability[local_peer_id]
    neighbor_peer_bool = peer_availability[neighbor_peer_id]
    n = piece_number()
    for i in range(n):
        if (not local_peer_bool[i]
                and neighbor_peer_bool[i]
                and i not in requested_pieces):
            eligible.append(i)

    return eligible
# if a piece isn't in requested pieces already, store its index and the neighbor it came from
def record_request(piece_index, neighbor_peer_id):
    requested_pieces[piece_index] = neighbor_peer_id

#if the peer received the requested piece
def complete_request(piece_index):
    if piece_index in requested_pieces:
        requested_pieces.pop(piece_index)

#if the peer chokes you before the requested piece arrives
def release_requests(neighbor_peer_id):
    removed_pieces = [] # we need a list because there may be multiple pieces a peer has and that it chocked from us
    for piece, peer in requested_pieces.items():
        if peer == neighbor_peer_id:
            removed_pieces.append(piece)
    for piece in removed_pieces:
        requested_pieces.pop(piece)

#when a peer is unchocked by a neighbor, it should randomly select a piece
def select_piece(local_peer_id, neighbor_peer_id):
    eligible = eligible_pieces(local_peer_id, neighbor_peer_id)
    if not eligible:
        return None
    return random.choice(eligible)

# These functions are used to track the pieces that each peer has/doesn't have, and
# updates as they receive them
def set_bit(peer_id, piece_index, value=True):
    with lock:
        peer_availability[peer_id][piece_index] = value

def count_pieces(peer_id):
    with lock:
        count = 0
        for has_piece in peer_availability[peer_id]:
            if has_piece:
                count += 1
        return count

def all_pieces(peer_id):
    with lock:
        return all(peer_availability[peer_id])

def all_peers_complete():
    with lock:
        for bits in peer_availability.values():
            for has_piece in bits:
                if not has_piece:
                    return False
        return True

# AI was used to help with a bug in this function, as I initially had neighbor_interest[i] and self_interest[i] swapped
def neighbor_interested(self_id, neighbor_peer_id):
    with lock:
        self_interest = peer_availability[self_id]
        neighbor_interest = peer_availability[neighbor_peer_id]
        for i in range(len(self_interest)):
            if neighbor_interest[i] and not self_interest[i]:
                return True
        return False

def store_bitfield(peer_id, payload):
    bits = bytes_to_bits(bytes(payload), piece_number())
    with lock:
        peer_availability[peer_id] = bits