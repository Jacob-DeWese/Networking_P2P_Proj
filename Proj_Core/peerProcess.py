import sys
import Client
import Server
import threading
import time
from ConfigReader import read_peer_info
from PieceManager import set_Bit, neighbor_Interested
from PieceManager import getPieceSize, getFileSize
from PieceManager import piece_number
from FileManager import FileManager
from Message import build_HaveMessage, build_ActualMessage
from Message import parse_HaveMessage
import Logger
import socket


# for finding bitfield size
def RoundUp_To_Eight(n: int) -> int:
    if n <= 8:
        return 8
    return ((n + 7) // 8) * 8


class peerProcess():
    def __init__(self, peer_id):
        self.peer_id = peer_id;
        self.server_thread = [];
        self.client_thread = [];
        self.peer_bitfields = {};
        # A list of servers listed in PeerInfo.cfg Need peerInfo reader!
        # peer0= dict(peer_ID =1001, host="192.168.1.131", port=8000)
        # peer1= dict(peer_ID =1002, host="192.168.1.139", port=8000)
        # peer0= dict(peer_ID =1001, host="10.138.187.221", port=8000)

        # Ways for the peers to send and receive their 'have' message(s)
        self.conn = {}
        self.lock = {}
        self.interested = {}
        self.threadLock = threading.Lock()

        # A list of dicts stores peers info.
        self.peerInfo = read_peer_info()

        # Checking if this peer has the file from PeerInfo.cfg
        has_file = 0
        for peer in self.peerInfo:
            if peer['peer_id'] == self.peer_id:
                has_file = peer['has_file']
                break
        self.file_manager = FileManager(self.peer_id, has_file)

        # initialize peer_bitfields

        pieceNumber = piece_number()
        bitfieldSize = RoundUp_To_Eight(pieceNumber)
        numByte = bitfieldSize // 8
        '''
        #old one
        self.peer_bitfields = {
            peer["peer_id"]: [0] * bitfieldSize for peer in self.peerInfo
        }
        '''
        self.peer_bitfields = {
            peer["peer_id"]: {j: [0] * 8 for j in range(numByte)}
            for peer in self.peerInfo
        }

        full_bytes, remainder = divmod(pieceNumber, 8)
        for peer in self.peerInfo:
            peer_id = peer['peer_id']
            if peer.get('has_file') == 1 and peer_id in self.peer_bitfields:
                bitfield = self.peer_bitfields[peer_id]
                for j in range(numByte):
                    if j < full_bytes:
                        bitfield[j] = [1] * 8
                    elif j == full_bytes and remainder > 0:
                        bitfield[j] = [1] * remainder + [0] * (8 - remainder)
                    else:
                        bitfield[j] = [0] * 8

        '''
        #old one
        for peer in self.peerInfo:
            if peer['peer_id'] == self.peer_id:
                if peer['has_file'] == 1:
                    self.peer_bitfields[peer['peer_id']][:pieceNumber] = [1] * pieceNumber
                break
        '''

        print(self.peer_bitfields)
        # print(getFileSize())
        # print(getPieceSize())
        # print(pieceNumber)#306 index(0-305)
        # print(bitfieldSize)#312/8=39

        self.local_peer = next(
            peer for peer in self.peerInfo
            if peer['peer_id'] == self.peer_id
        )

        for peer in self.peerInfo:
            if peer['peer_id'] == self.peer_id:
                self.port = peer['port']
                self.host = peer['host']
                break

    # Attempt connections to every peer that may already be running.
    def startClient(self):
        # for the first peerprocess
        if len(self.peerInfo) == 0:
            print("No peers available")
            return
        print("There are " + str(len(self.peerInfo)) + " peers available")

        aliveServer = 0;
        for peer in self.peerInfo:
            if peer["peer_id"] == self.peer_id:
                continue
            addrLocalhost = peer["host"]
            port = peer["port"]

            try:
                if not (1 <= port <= 65535):
                    raise ValueError("Port out of range")
            except ValueError:
                print("Port out of range.")
                continue

            try:
                '''
                with socket.create_connection((addrLocalhost, port), timeout=1.0):
                    print("peek")
                    pass
                '''

                client = Client.Client(addrLocalhost, port, self.peer_id, peer["peer_id"], self.peerInfo, aliveServer,
                                       self)
                # IMPORTANT: pass the method itself, do NOT call it
                myClient = threading.Thread(
                    target=client.run,
                    daemon=True,
                )
                myClient.start()
                print(f"Client created for {addrLocalhost}:{port}")
                time.sleep(0.5)
                self.client_thread.append(myClient)
                aliveServer = aliveServer + 1

            except Exception as e:
                print(f"Failed client for {addrLocalhost}:{port}: {e}")
                print("Note that it is normal to fail to connect to non-running peers.")

        if aliveServer == 0:
            print("The connection failed because all the server(s) provided is not alive.")
            print("Note that it is normal for the first running peer to fail to connect to other peers.")

        print("This end is peerID = " + str(self.peer_id) + " There are " + str(aliveServer) + " servers alive.\n")

    def startServer(self):
        try:
            server = Server.Server(self.peer_id, self.port, self.host, self.peerInfo, self)
            myServer = threading.Thread(
                target=server.main,
                args=(),
                daemon=True
            )
            myServer.start()
            print("Server started in background thread.")
            self.server_thread.append(myServer)

        except Exception as e:
            print(f"Failed to start server: {e}")

    """
    Functions built for sending/receiving 'have'
    AI use for these functions: used for pointing out bugs in receive_HaveMessage, with the if condition initially
    not including the check for neighbor_interested, and deliver_Data for the lock checks (if lock is None/with lock)
    as I previously had just sock.sendall(data), which resulted in some errors
    """
    def connected_Peer(self, neighborID, socket):
        with self.threadLock:
            self.conn[neighborID] = socket
            self.lock[neighborID] = threading.Lock()
            self.interested[neighborID] = False

    def disconnected_Peer(self, neighborID):
        with self.threadLock:
            self.conn.pop(neighborID, None)
            self.lock.pop(neighborID, None)
            self.interested.pop(neighborID, None)

    def deliver_Data(self, neighborID, data):
        with self.threadLock:
            sock = self.conn.get(neighborID)
            lock = self.lock.get(neighborID)
        if lock is None:
            return
        with lock:
            sock.sendall(data)

    def send_HaveMessage(self, piece_index):
        message = build_HaveMessage(piece_index)
        with self.threadLock:
            neighborIDs = list(self.conn.keys())
        for neighborID in neighborIDs:
            try:
                self.deliver_Data(neighborID, message)
            except OSError:
                continue

    def receive_HaveMessage(self, neighborID, payload):
        index = parse_HaveMessage(payload)
        if index not in range(0, piece_number()):
            return
        Logger.Logger(self.peer_id, neighborID).main(7, index)
        set_Bit(neighborID, index)
        if self.interested[neighborID] is False and not neighbor_Interested(self.peer_id, neighborID):
            self.deliver_Data(neighborID, build_ActualMessage(2, b""))
            self.interested[neighborID] = True

    def run(self):
        print(f"Starting PeerProcess {self.peer_id}.")

        # Check the condition of peer_has_file from FileManager.py
        if not self.file_manager.peer_has_file(self.peer_id):
            print(f"PeerProcess {self.peer_id} has no file to peer.")
            sys.exit(1)

        self.startServer()
        time.sleep(0.5)
        print("\n")
        self.startClient()

        # Keep the main thread alive while any clients run
        for t in self.server_thread:
            t.join()

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("PeerProcess shutting down.")


def main():
    print("Main is called.")
    peer_id = int(sys.argv[1])
    myPeerProcess = peerProcess(peer_id);
    myPeerProcess.run()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Please provide a peer_ID.")
        sys.exit(1)
    main()
