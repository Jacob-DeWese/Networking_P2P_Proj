import socket
import threading
import sys
import io
import struct
import selectors
import collections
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
from PieceManager import getFileSize
from PieceManager import piece_number
from PieceManager import getFileName


class Server:
    def __init__(self, serverID, serverPort, serverhost, peerInfo, peerProcess):
        self.serverID = serverID
        self.serverPort = serverPort
        self.peerInfo = peerInfo
        self.serverhost = serverhost;
        self.peerProcess = peerProcess

    def main(self):
        # Print server information showing which server is running on which port
        print("The server " + str(self.serverID) + " is running on port " + str(self.serverPort))
        # Create a server socket to listen for incoming connections
        listener = socket.create_server((self.serverhost, self.serverPort))
        
        # Initialize client counter
        clientNum = 1
        try:
            # Infinite loop to continuously accept incoming client connections
            while True:
                # Accept a new connection and get the connection object and client address
                conn, addr = listener.accept()
                # Set TCP connection establishment flag to True
                tcpEstablished = True
                # Start a new handler thread for the connected client
                Server.Handler(conn, clientNum, self.serverID, addr[0], self.peerInfo, self.peerProcess).start()
                # This line appears to be a commented-out logging function
                # log_event()
                # Print connection information for the newly connected client
                print(f"Client {clientNum} is connected from {addr}.")
                # Increment the client counter for the next connection
                clientNum += 1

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
        finally:
            # Ensure the server socket is closed when exiting
            listener.close()

    class Handler(threading.Thread):
        def __init__(self, connection, no, serverID, clientAddress, peerInfo, peerProcess):
            super().__init__()
            self.message = None  # message received from the client
            self.MESSAGE = None  # Uppercase message send to the client
            self.connection = connection
            self.in_stream = None  # Stream read from the socket ("in" is reserved in Python)
            self.out = None  # Stream write to the socket
            self.no = no  # The index number of the client
            self.serverID = serverID
            self.clientID = None
            self.lastClient = False
            self.peerInfo = peerInfo
            self.expectedClient = False
            self.clientAddress = clientAddress;
            self.peerProcess = peerProcess

        def run(self):
            try:
                # Initialize inputStream and outputStream
                self.out = self.connection.makefile("w", encoding="utf-8")
                self.in_stream = self.connection.makefile("r", encoding="utf-8")

                try:
                    # Whenever a connection is established between two peers, each of the peers of the
                    # connection sends to the other one the handshake message before sending other messages.

                    # handshake message receiver
                    recvhsmsg = self._recv_exact(HANDSHAKE_LEN)
                    # hanshake message parser
                    header, remote_peer_ID, found = parse_HandshakeMessage(recvhsmsg, self.peerInfo)
                    self.expectedClient = found;
                    print("Server.py 83 :" + str(self.expectedClient))
                    print("Client's hsmsg:" + str(recvhsmsg))

                    self.clientID = remote_peer_ID
                    print("Server received handshake message from client " + str(self.clientAddress))
                    hsmsg = build_HandshakeMessage(self.serverID)
                    print("Server's hsmsg:" + str(hsmsg))
                    self.connection.sendall(hsmsg)
                    # recieved Client's bitfield
                    print("Server sent handshake message to client " + str(self.clientAddress))
                    msg_type, decoded_payload = decode_message(self.connection)
                    
                    mylog = Logger.Logger(self.serverID, self.clientID)
                    mylog.serverTCP();
                    #print(f"Type={msg_type}, Payload={decoded_payload}")
                    #send self bitfield to Client 
                    payload_arr = bytes(self.peerProcess.peer_bitfields[self.serverID])
                    self.connection.sendall(build_ActualMessage(5, payload_arr))
                    # updated bitfield record
                    # self.peerProcess.peer_bitfields[self.clientID]=decoded_payload
                    load_bitfield(self, self.clientID, decoded_payload)
                    #print("Server.py 104:"+str(decoded_payload))
                    #print("Server.py 105:"+str(self.peerProcess.peer_bitfields))
                    
                    filename = getFileName()
                    print(filename)
                    
                    #JPG reader
                    with open("peer_"+str(self.serverID)+"/"+str(filename), "rb") as binary_file:
                        image_bytes = binary_file.read()

                    self.connection.sendall(image_bytes)
                    print("Server sent an image to the client " + self.clientAddress)
                    
                    
                    


                    lastClient = "False";

                    while True:
                        # Receive the message sent from the client
                        line = self.in_stream.readline()
                        if not line:
                            raise EOFError
                        self.message = line.rstrip("\n")
                        # Show the message to the user
                        print(f"Receive message: {self.message} from client {self.no}")

                        # Check if all peers are connected with all other peers
                        if self.message == "lastClient":
                            print("All peers are connected")
                            self.lastClient = True;
                        # payload
                        if self.lastClient == True:
                            print("start exchanging payload")

                        # Capitalize all letters in the message
                        self.MESSAGE = self.message.upper()
                        # Send MESSAGE back to the client
                        self.send_message(self.MESSAGE)
                except UnicodeDecodeError:
                    print("Data received in unknown format", file=sys.stderr)
            except (OSError, EOFError):
                if self.expectedClient == False:
                    print(f"Disconnect with an unexpected client {self.no} \n")
                else:
                    print(f"Unexpectedly disconnect with Client {self.no} \n")
            finally:
                # Close connections
                for stream in (self.in_stream, self.out, self.connection):
                    try:
                        if stream is not None:
                            stream.close()
                    except OSError:
                        print(f"Disconnect with Client {self.no}")

        # Receives 32-byte handshake message header
        def _recv_exact(self, n: int) -> bytes:
            buf = bytearray()
            while len(buf) < n:
                chunk = self.connection.recv(n - len(buf))
                if not chunk:
                    raise EOFError("Connection closed while receiving handshake")
                buf.extend(chunk)
            return bytes(buf)

        def send_message(self, msg):
            try:
                self.out.write(msg + "\n")
                self.out.flush()
                # print(f"Send message: {msg} to Client {self.no}")
            except OSError as e:
                print(f"I/O error: {e}")


##Do not delete this function, or Server can't be tested individually
'''
if __name__ == "__main__":
    #Must be corresponding to the entries of PeerInfo.cfg
    serverID = 1002
    port = 6008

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

    server = Server(serverID, port, host, peerInfo, bitmap)
    server.main()
'''
