from ConfigReader import read_common_cfg
from ConfigReader import read_peer_info
from math import ceil
import random
import threading

cfg = read_common_cfg()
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
peers_list = read_peer_info()

def piece_number(cfg):
    file_size = cfg["FileSize"]
    piece_size = cfg["PieceSize"]
    # calculate how many pieces are needed.
    pieces = ceil(file_size/piece_size)
    return pieces


peers_list = read_peer_info()

def peer_has_file(peers_list):
    peer_availability = {}
    n = piece_number()
#Total number of pieces in the file.
TOTAL_PIECES = piece_number(cfg)

#stores the pieces currently owned by each peer.
# True if the peer has the piece and false if it doesn't.

def peer_has_file(peers_list):
    peer_availability = {}

    for peer in peers_list:
        if peer["has_file"] == 1:
            bool_list = [True] * TOTAL_PIECES
        else:
            bool_list = [False] * TOTAL_PIECES
        peer_availability[peer["peer_id"]] = bool_list
    return peer_availability

peer_availability = peer_has_file(peers_list)

#stores pieces currently requested
requested_pieces = {}

#protect shared dictionaries from multiple access by networking threads.
piece_lock = threading.Lock()

# Convert a peer's bitmap into bytes for a BITFIELD message.

def create_bitfield(peer_id):
    with piece_lock:
        if peer_id not in peer_availability:
            raise ValueError(f"Unknown peer:{peer_id}")

        bitmap = peer_availability[peer_id]
        bitfield = bytearray(ceil(TOTAL_PIECES/8))

        for i in range(TOTAL_PIECES):
            if bitmap[i]:
                byte_index = i // 8
                bit_index = 7 - (i % 8)

                bitfield[byte_index] |= (1 << bit_index)
        return bytes(bitfield)



# return pieces that the local peer doesn't have but the neighbor does.
def eligible_pieces(local_peer_id, neighbor_peer_id):
    with piece_lock:
        if local_peer_id not in peer_availability:
            raise ValueError(f"Unknown neighbor peer:{local_peer_id}")
        if neighbor_peer_id not in peer_availability:
            raise ValueError(f"Unknown neighbor peer:{neighbor_peer_id}")
        eligible = []
        local_peer_bool = peer_availability[local_peer_id]
        neighbor_peer_bool = peer_availability[neighbor_peer_id]

        for i in range(TOTAL_PIECES):
            if (not local_peer_bool[i]
                    and neighbor_peer_bool[i]
                    and i not in requested_pieces):
                eligible.append(i)

        return eligible
# if a piece isn't in requested pieces already, store its index and the neighbor it came from
def record_request(piece_index, neighbor_peer_id):
    with piece_lock:
        if not (0 <= piece_index < TOTAL_PIECES):
            raise ValueError(f"Invalid piece_index.")

        if neighbor_peer_id not in peer_availability:
            raise ValueError(f"Unknown neighbor peer:{neighbor_peer_id}")

        if piece_index in requested_pieces:
            return False

        requested_pieces[piece_index] = neighbor_peer_id
        return True

#if the peer received the requested piece, removes a completed piece request.
def complete_request(piece_index):
    with piece_lock:
        if piece_index in requested_pieces:
            requested_pieces.pop(piece_index)

#if the peer chokes you before the requested piece arrives
def release_requests(neighbor_peer_id):
    with piece_lock:
        removed_pieces = []  # we need a list because there may be multiple pieces a peer has and that it chocked from us
        for piece, peer in requested_pieces.items():
            if peer == neighbor_peer_id:
                removed_pieces.append(piece)
        for piece in removed_pieces:
            requested_pieces.pop(piece)

# marks a piece as owned by the local peer after it has been downloaded.
def mark_piece_received(local_peer_id,piece_index):
    with piece_lock:
        if local_peer_id not in peer_availability:
            raise ValueError(f"Unknown local peer:{local_peer_id}")
        if not(0 <= piece_index < TOTAL_PIECES):
            raise ValueError(f"Invalid piece_index.")
        peer_availability[local_peer_id][piece_index] = True
        requested_pieces.pop(piece_index,None)

#Update a neighbor's availability when it receives the HAVE message.

def update_peer_have(neighbor_peer_id,piece_index):
    with piece_lock:
        if neighbor_peer_id not in peer_availability:
            raise ValueError(f"Unknown neighbor peer:{neighbor_peer_id}")
        if not(0 <= piece_index < TOTAL_PIECES):
            raise ValueError(f"Invalid piece_index.")
        peer_availability[neighbor_peer_id][piece_index] = True

#Update a neighbor's complete piece availability from its BITFIELD message
def update_peer_bitfield(neighbor_peer_id,bitfield):
    with piece_lock:
        if not isinstance(bitfield,bytes):
            raise TypeError("bitfield must be bytes.")
        if neighbor_peer_id not in peer_availability:
            raise ValueError(f"Unknown neighbor peer:{neighbor_peer_id}")
        expected_bytes = ceil(TOTAL_PIECES/8)
        if len(bitfield) != expected_bytes:
            raise ValueError(f"Invalid BITFIELD length.")

        availability = []
        #Bits are read from most significant to the least significant
        for i in range(TOTAL_PIECES):
            byte_index = i // 8
            bit_index = 7 - ( i % 8)
            has_piece = (bitfield[byte_index] >> bit_index) & 1
            availability.append(bool(has_piece))
        unused_bits = (8 - (TOTAL_PIECES % 8)) % 8
        if unused_bits:
            if bitfield[-1] & ((1 << unused_bits) - 1):
                raise ValueError(f"Unused BITFIELD must be zero.")
        peer_availability[neighbor_peer_id]  = availability

#when a peer is unchocked by a neighbor, it should randomly select a piece
#def select_piece(local_peer_id, neighbor_peer_id):
 #   eligible = eligible_pieces(local_peer_id, neighbor_peer_id)
  #  if not eligible:
   #     return None
    #return random.choice(eligible)

def select_and_record_piece(local_peer_id, neighbor_peer_id):
    with piece_lock:
        if local_peer_id not in peer_availability:
            raise ValueError(f"Unknown local peer:{local_peer_id}")
        if neighbor_peer_id not in peer_availability:
            raise ValueError(f"Unknown neighbor peer:{neighbor_peer_id}")
        local_bitmap = peer_availability[local_peer_id]
        neighbor_bitmap = peer_availability[neighbor_peer_id]

        eligible = []

        for i in range(TOTAL_PIECES):
            if (not local_bitmap[i]
                and neighbor_bitmap[i]
                and i not in requested_pieces):
                eligible.append(i)
        if not eligible:
            return None
        piece_index = random.choice(eligible)
        requested_pieces[piece_index] = neighbor_peer_id

        return piece_index

def is_interested_in_neighbor(local_peer_id, neighbor_peer_id):
    with piece_lock:
        if local_peer_id not in peer_availability:
            raise ValueError(f"Unknown local peer:{local_peer_id}")

        if neighbor_peer_id not in peer_availability:
            raise ValueError(f"Unknown neighbor peer:{neighbor_peer_id}")

        local_bitmap = peer_availability[local_peer_id]
        neighbor_bitmap = peer_availability[neighbor_peer_id]

        for i in range(TOTAL_PIECES):
            if not local_bitmap[i] and neighbor_bitmap[i]:
                return True
        return False

