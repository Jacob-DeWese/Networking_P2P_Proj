#1. need to parse the value in common.cfg
def read_common_cfg():
    config = {}  # create a dictionary to store values
    with open("Common.cfg", "r") as file:
        for line in file:
            parts = line.split() # split the line where there is a whitespace
            if not parts:
                continue
            key = parts[0]  # the key will be the string value
            if (key != "FileName"):
                value = int(parts[1])  # the value will the numbers and second half of the part
            else:
                value = parts[1]
            config[key] = value
    #place values in the dictionary
    return config #return the dictionary

def read_peer_info():
    #create a list to store the info for all peers.
    peers = []
    #Open the peerInfo file to read the configuration for each peer.
    with open("PeerInfo.cfg", "r") as file:
        for line in file:
            #split each line using whitespace.
            parts = line.split()
            #skip empty lines in the configuration file.
            if not parts:
                continue
                #extract and convert each peer's configuration values.
            peer_id = int(parts[0])
            host = parts[1]
            port = int(parts[2])
            has_file = int(parts[3])
            # store the peer's info in a dictionary.
            peer = {
                "peer_id": peer_id,
                "host": host,
                "port": port,
                "has_file": has_file
            }
            #add the peer dictionary to the list of registered peers.
            peers.append(peer)

    return peers