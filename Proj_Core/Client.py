import socket
import sys
from Message import MESSAGE_TYPES
from Message import MESSAGE_NAMES
from Message import build_ActualMessage
from Message import recv_exact
from Message import decode_message
from Message import load_bitfield
from Message import bitfield_to_list
from Message import build_HandshakeMessage
from Message import HANDSHAKE_LEN
from Message import parse_HandshakeMessage
from Message import bits_to_bytes
from PieceManager import store_Bitfield
import Logger
import time
from PieceManager import piece_number
from PieceManager import getFileSize
from PieceManager import getFileName


# import Logger
class Client:
    def __init__(self, host, port, peer_ID, serverID, peerInfo, numAliveServer, peerProcess):
        self.host = host
        self.port = port
        self.requestSocket = None  # Socket connect to server
        self.out = None  # Stream write to the socket
        self.in_stream = None  # Stream read from the socket
        self.message = ""  # Message send to the server
        self.MESSAGE = ""  # Capitalized message read from the server
        self.peer_ID = peer_ID
        self.serverID = serverID
        self.peerInfo = peerInfo
        self.numAliveServer = numAliveServer
        self.peerProcess = peerProcess
        self.lastClient = False;

    def run(self):
        print("Client.py is called")
        try:
            # Create a socket to connect to the server.
            with socket.create_connection((self.host, self.port), timeout=3.0) as self.requestSocket:
                print(f"Connected to {self.host} in port {self.port}")

                # Whenever a connection is established between two peers, each of the peers of the
                # connection sends to the other one the handshake message before sending other messages.
                hsmsg = build_HandshakeMessage(self.peer_ID)
                print("Client's hsmsg:" + str(hsmsg))
                self.requestSocket.sendall(hsmsg)
                print("Client sent handshake message to server " + self.host)
                recvhsmsg = self._recv_exact(HANDSHAKE_LEN)
                # hanshake message parser
                header, remote_peer_ID, found = parse_HandshakeMessage(recvhsmsg, self.peerInfo)
                print("Server's hsmsg:" + str(recvhsmsg))
                print("client.py 46 :" + str(found))

                self.serverID = remote_peer_ID;
                print("Client received handshake message from server "+ self.host)
                #Not sure if unexpected connections should be logged or not.
                mylog = Logger.Logger(self.peer_ID, self.serverID)
                mylog.clientTCP();
                #send self bitfield to server 
                #print(self.peerProcess.peer_bitfields[self.peer_ID])
                arr= bitfield_to_list(self, self.peer_ID)
                #payload_arr = bytes(self.peerProcess.peer_bitfields[self.peer_ID])
                payload_arr = bytes(arr)
                self.requestSocket.sendall(build_ActualMessage(5, payload_arr))
                # recieved Server's bitfield
                msg_type, decoded_payload = decode_message(self.requestSocket)
                # print(f"Type={msg_type}, Payload={decoded_payload}")
                # updated bitfield record
                # self.peerProcess.peer_bitfields[self.serverID]=decoded_payload
                load_bitfield(self, self.serverID, decoded_payload)
                print("client.py 66:"+ str(self.peerProcess.peer_bitfields))


                
                #image_bytes receiver
                FileSize = getFileSize();
                image_bytes = self._recv_exact(FileSize)
                filename = getFileName()
                print("Client received a file from the server: "+ self.host)
                with open("peer_"+str(self.peer_ID)+"/"+str(filename), "wb") as binary_file:
                    binary_file.write(image_bytes)
                print("Client saved a file")

                if found == False:
                    time.sleep(1.0)
                    print("Not an expected server. Client Connection closed.")
                    self.requestSocket.shutdown(socket.SHUT_RDWR)
                    self.requestSocket.close()
                    return;

                # Check if all peers are connected with all other peers
                if self.numAliveServer == len(self.peerInfo) - 2:
                    print("This last client is connected. All all peers are connected with all other peers.")
                    self.lastClient = True;
                    self.message = b"lastClient";
                    self.requestSocket.sendall(self.message)

                # Initialize inputStream and outputStream
                self.out = self.requestSocket.makefile("w", encoding="utf-8")
                self.in_stream = self.requestSocket.makefile("r", encoding="utf-8")

                while True:
                    # Read a sentence from the standard input
                    self.message = input("Hello, please input a sentence: \n")
                    # Send the sentence to the server
                    self.send_message(self.message)
                    # Receive the upperCase sentence from the server
                    self.MESSAGE = self.in_stream.readline()
                    if not self.MESSAGE:
                        print("Server closed the connection")
                        break
                    # Show the message to the user
                    # print("Receive message: " + self.MESSAGE)

        except ConnectionRefusedError:
            print("Connection refused. You need to initiate a server first.", file=sys.stderr)
        except socket.gaierror:
            print("You are trying to connect to an unknown host.", file=sys.stderr)
        except (EOFError, KeyboardInterrupt):
            print()
        except OSError as e:
            print(f"I/O error: {e}", file=sys.stderr)
            print("Note that it is normal to fail to connect to non-running peers!")
        finally:
            # Close connection
            for stream in (self.in_stream, self.out, self.requestSocket):
                try:
                    if stream is not None:
                        stream.close()
                except OSError as e:
                    print(f"I/O error: {e}", file=sys.stderr)
        print("Client.py is closed\n")

    # Send a text message to the output stream
    '''
    def send_message(self,message):
        try:
            # Stream write the message
            self.out.write(message + "\n")
            self.out.flush()
        except OSError as e:
            print(f"I/O error: {e}", file=sys.stderr)
    '''

    #Receives 32-byte handshake message header 
    #This function is wirtten with the help of AI, because I was unable to figure out how to recieve the bytes continuously.
    def _recv_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self.requestSocket.recv(n - len(buf))
            if not chunk:
                raise EOFError("Connection closed while receiving data")
            buf.extend(chunk)
        return bytes(buf)

    # Send a byte message to the output stream
    def send_message(self, message):
        try:
            if isinstance(message, str):
                message = (message + "\n").encode("utf-8")
            self.requestSocket.sendall(message)
            print(f"Client sent message: {message} to server {self.host}")

        except OSError as e:
            print(f"I/O error: {e}", file=sys.stderr)

'''
if __name__ == "__main__":
    #Must be corresponding to the entries of PeerInfo.cfg
    serverID = 1002
    port = 6008
    peer_ID = 1007

    peers = []
    with open("PeerInfo.cfg", "r") as file:
        for line in file:
            parts = line.split()
            if not parts:
                continue
            peer_id = int(parts[0])
            host = parts[1]
            port = int(parts[2])
            has_file = int(parts[3])

            peer = {
                "peer_id": peer_id,
                "host": host,
                "port": int(port),
                "has_file": has_file
            }
            peers.append(peer)

    peerInfo = [1001, 1002]
    host = "192.168.1.159"
    bitmap = [1]*306

    client = Client(host, port, peer_ID, serverID, peerInfo, numAliveServer, peerProcess)
    client.run()
'''
