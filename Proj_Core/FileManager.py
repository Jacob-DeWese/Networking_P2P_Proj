import os
import threading
from ConfigReader import read_common_cfg
from ConfigReader import read_peer_info
from PieceManager import piece_number, cfg


class FileManager:
    def __init__(self, peer_id, has_file):
        self.config = read_common_cfg()
        self.peer_id = peer_id
        self.has_file = has_file
        self.lock = threading.Lock()

    # Gets the filepath of the peer, pulling the 'FileName' condition from the Common.cfg gile
    def get_FilePath(self):
        return os.path.join(f"peer_{self.peer_id}", cfg["FileName"])

    # Creating subdirectory taken from GeeksForGeeks: https://www.geeksforgeeks.org/python/create-a-directory-in-python/
    def create_Subdirectory(self):
        directory = f"peer_{self.peer_id}"
        os.makedirs(directory, exist_ok=True)
        return directory

    """
    Checks the has_file condition for each peer in PeerInfo.cfg and verifies if the file is in the expected
    subdirectory, and if the size of the file matches the expected size in Common.cfg. If the peer doesn't
    have the file, then we create an empty file of FileSize, since transferred bytes will be placed on this file.
    """
    def peer_HasFile(self, peer_id):
        info = read_peer_info()
        sizeOfFile = read_common_cfg()["FileSize"]
        self.create_Subdirectory()
        filePath = self.get_FilePath()
        has_file = self.has_file
        for peer in info:
            if peer["peer_id"] == peer_id:
                has_file = peer["has_file"]
                break

        if has_file == 1:
            if not os.path.isfile(filePath):
                return False
            fileSize = os.path.getsize(filePath)
            if fileSize == sizeOfFile:
                return True
            else:
                return False
        elif has_file == 0:
            # To piece the received bytes together more simply, if a peer doesn't have the file, then we
            # create a blank file in the subdirectory, and initialize it to the size of the file in Common.cfg
            with open(filePath, 'wb') as fp:
                fp.truncate(sizeOfFile)
                return True
        return False

    # Gets the starting position of the received piece relative to its original file. Purpose of this is to then
    # indicate to the newly created file, where this data should go
    def piece_StartPos(self, piece_index):
        numPieces = piece_number()
        sizeOfFile = read_common_cfg()["FileSize"]
        if piece_index < 0 or piece_index >= numPieces:
            raise ValueError(f"Piece index {piece_index} is out of range 0 to {numPieces - 1}")
        offset = piece_index * cfg["PieceSize"]
        length = min(cfg["PieceSize"], sizeOfFile - offset)
        return offset, length

    # Gets the offset and length of the starting position to know where in the file it should be placing the received pieces
    def read_PieceInfo(self, piece_index):
        offset, length = self.piece_starting_position(piece_index)
        with self.lock:
            with open(self.get_file_path(), 'rb') as fp:
                # Seek python function adapted from here: https://www.geeksforgeeks.org/python/python-seek-function/
                fp.seek(offset)
                data = fp.read(length)
        if len(data) != length:
            raise ValueError(f"Piece {piece_index}: {len(data)} bytes read, expected {length}")
        return data

    # Write the piece to the expected offset in the file, and for the calculated length in piece_StartPos
    def write_PieceInfo(self, piece_index, data):
        offset, length = self.piece_StartPos(piece_index)
        if len(data) != length:
            raise ValueError(f"Piece {piece_index}: {len(data)} bytes received, expected {length}")
        with self.lock:
            with open(self.get_FilePath(), 'r+b') as fp:
                # Seek python function adapted from here: https://www.geeksforgeeks.org/python/python-seek-function/
                fp.seek(offset)
                fp.write(data)
                fp.flush()
