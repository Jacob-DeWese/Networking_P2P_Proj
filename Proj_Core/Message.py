import struct
import socket

MESSAGE_TYPES = {
    "CHOKE": 0,
    "UNCHOKE": 1,
    "INTERESTED": 2,
    "NOT_INTERESTED": 3,
    "HAVE": 4,
    "BITFIELD": 5,
    "REQUEST": 6,
    "PIECE": 7
}

MESSAGE_NAMES = {
    0: "CHOKE",
    1: "UNCHOKE",
    2: "INTERESTED",
    3: "NOT_INTERESTED",
    4: "HAVE",
    5: "BITFIELD",
    6: "REQUEST",
    7: "PIECE"
}

# need to figure out how to calculate the size for BITFIELD and pieces.
MESSAGE_PAYLOADSIZE = {
    0: 0,
    1: 0,
    2: 0,
    3: 0,
    4: 4,
    5: 10,
    6: 4,
    7: 10
}

HANDSHAKE_LEN = 32

# needs to figure out how to build the data of payload
# Maybe a converstion (JPG to Bytefile)
'''
def build_Payload() -> bytes:
    payloadBytes = bytes(5);
    return payloadBytes

#Haven't implemented the payload yet. Need actual data of payload.
def build_ActualMessage(msgLength, msgType, payload=b""):
    lengthBytes = msgLength.to_bytes(4, 'big');
    typeBytes = msgLength.to_bytes(1, 'big');

    return (lengthBytes + typeBytes + payload)
'''


def bitfield_to_list(self, peer_id):
    bitfield = self.peerProcess.peer_bitfields.get(peer_id, {})
    result = []
    for byte_index in sorted(bitfield):
        result.extend(bitfield[byte_index])
    return result


def load_bitfield(self, peer_id, bit_list):
    self.peerProcess.peer_bitfields[peer_id] = {
        i // 8: bit_list[i: i + 8] for i in range(0, len(bit_list), 8)
    }


def build_ActualMessage(msg_type: int, payload: bytes) -> bytes:
    # >  = big-endian
    # I  = 4-byte unsigned int (message length)
    # B  = 1-byte unsigned int (message type)
    # payloadBytes = payload if isinstance(payload, bytes) else bytes(payload)
    type_part = struct.pack(">B", msg_type)
    message_length = len(type_part) + len(payload)
    length_part = struct.pack(">I", message_length)
    return length_part + type_part + payload


'''
def build_ActualMessage(msg_type: int, payload: list[int] | bytes) -> bytes:
    # >  = big-endian
    # I  = 4-byte unsigned int (message length)
    # B  = 1-byte unsigned int (message type)
    if isinstance(payload, list):
        payload_bytes = bytes(payload)
    else:
        payload_bytes = payload

    type_part = struct.pack(">B", msg_type)
    message_length = len(type_part) + len(payload_bytes)
    length_part = struct.pack(">I", message_length)
    return length_part + type_part + payload_bytes
'''


def recv_exact(conn: socket.socket, num_bytes: int) -> bytes:
    buf = bytearray()
    while len(buf) < num_bytes:
        chunk = conn.recv(num_bytes - len(buf))
        if not chunk:
            raise ConnectionError("Connection closed.")
        buf.extend(chunk)
    return bytes(buf)


def decode_message(conn: socket.socket):
    # Part 1: Message_length (4 bytes, big-endian)
    length_bytes = recv_exact(conn, 4)
    (message_length,) = struct.unpack(">I", length_bytes)

    if message_length < 1:
        raise ValueError("message_length must be at least 1 byte (for Message_type).")

    # Part 2: Message_type (1 byte)
    type_bytes = recv_exact(conn, 1)
    (message_type,) = struct.unpack(">B", type_bytes)

    # Part 3: Message_payload (remaining message_length - 1 bytes)
    payload_len = message_length - 1
    payload_bytes = recv_exact(conn, payload_len)

    if message_type in {0, 1, 2, 3}:
        return message_type, None
    elif message_type == 5:
        # if payload_len != 4:
        # raise ValueError(f"Expected 4-byte payload, got {payload_len} bytes.")
        # (value,) = struct.unpack(">I", payload_bytes)
        # value= bytes_to_bits(payload_bytes)
        value = list(payload_bytes)
        return message_type, value
    elif message_type in {4, 6, 7}:
        return message_type, list(payload_bytes)
    else:
        raise ValueError(f"Unknown message_type: {message_type}")

        # handshake message is 32 bytes.


def build_HandshakeMessage(peer_ID):
    # 18 bytes
    headerBytes = b"P2PFILESHARINGPROJ";
    # 10-byte zero bits
    zeroBytes = bytes(10);
    peerIDBytes = peer_ID.to_bytes(4, 'big');
    return (headerBytes + zeroBytes + peerIDBytes)


# Parses the received handshake message
def parse_HandshakeMessage(data: bytes, expectedPeerID):
    if len(data) != 32:
        raise ValueError("There are {len(data)} bytes in the handshake, not 32.")
    headerBytes = data[0:18];
    zeroBytes = data[18:28];
    peer_ID = struct.unpack(">I", data[28:32])[0]

    # Data Validation
    if headerBytes != b"P2PFILESHARINGPROJ":
        raise ValueError(f"Handshake header is wrong: {headerBytes!r}")
    if zeroBytes != bytes(10):
        raise ValueError("Handshake zero bits are not 10-byte zero bits")

    print("Message.py 142")
    found = False;
    print("Message.py 144")
    print("Message.py ")
    '''
    if peer_ID in expectedPeerID:
        found = True;
    '''
    for peer in expectedPeerID:
        if peer['peer_id'] == peer_ID:
            found = True;
    print("Message.py found :" + str(found))

    return headerBytes, peer_ID, found


def bytes_to_bits(data: bytes, total_bits: int = 312) -> list[int]:
    bits = []
    for byte_val in data:
        for bit_pos in range(7, -1, -1):
            bits.append((byte_val >> bit_pos) & 1)
            if len(bits) == total_bits:
                return bits
    return bits


def bits_to_bytes(bits: list[int]) -> bytes:
    out = bytearray()
    for i in range(0, len(bits), 8):
        byte_val = 0
        for bit in bits[i:i + 8]:
            byte_val = (byte_val << 1) | (1 if bit else 0)
        # Pad on the right with zeros if the last group has fewer than 8 bits
        if len(bits[i:i + 8]) < 8:
            byte_val <<= (8 - len(bits[i:i + 8]))
        out.append(byte_val)
    return bytes(out)

def build_HaveMessage(piece_index) -> bytes:
    return build_ActualMessage(4, struct.pack(">I", piece_index))

def parse_HaveMessage(payload) -> int:
    return int.from_bytes(bytes(payload), "big")

'''
    def parse_message():
        length = recv(4)
        type = recv(1)
        payload = recv(length-1)
'''

'''
File purpose:
Used by PeerProcess.py
'''