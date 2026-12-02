import random
import threading
import Logger


from ConfigReader import read_common_cfg

class ChokingManager:
    # Initialize the manager's state for tracking neighbors and their choking status.
    def __init__(self, peer_id, has_file):
        # read the common configuration settings.
        self.config = read_common_cfg()
        self.peer_id = peer_id
        self.has_file = has_file
        self.logger = Logger.Logger(self.peer_id,None)
        # store the chocking config values.
        self.k = self.config["NumberOfPreferredNeighbors"]
        self.unchoking = self.config["UnchokingInterval"]
        self.optimistic = self.config["OptimisticUnchokingInterval"]

        # store information about connected neighbors.

        self.neighbors = {}
        self.preferred_neighbors = set()

        self.optimistic_neighbor = None
        # protect shared neighbor information because multiple threads may access it.
        self.lock = threading.Lock()

        # add a stop event for the timer.
        self.stop_event = threading.Event()
        self.threads = []
        self.action_lock = threading.Lock()

    # New neighbors start out choked and uninterested until their status is updated.
    def add_neighbor(self, neighbor_id):
        with self.lock:
            self.neighbors[neighbor_id] = {
                "interested": False,
                "choked": True,
                "download_rate_count": 0
            }
    # Update a neighbor's interest status only if that neighbor is currently registered.
    def update_interest(self,neighbor_id, interested):
        with self.lock:
            if neighbor_id in self.neighbors:
                self.neighbors[neighbor_id]["interested"] = interested

    # Keep track of the previous selection to determine whether the preferred neighbors changed.
    def select_preferred_neighbors(self):
        with self.lock:
            previous_preferred = set(self.preferred_neighbors)
            interested_neighbors = []

            for neighbor_id, info in self.neighbors.items():
                if info["interested"]:
                    interested_neighbors.append(neighbor_id)
            # Peers with the complete file select random preferred neighbors.
            if self.has_file:
                selected = random.sample(
                    interested_neighbors,
                    min(self.k,len(interested_neighbors))
                )
            else:
               # Downloading peers prioritize interested neighbors based on their download rates.
                rates = {
                    neighbor_id: self.neighbors[neighbor_id]["download_rate_count"]
                    for neighbor_id in interested_neighbors
                }


                # sort neighbors by download rate from the highest to the lowest.
                sorted_neighbors = sorted(
                    interested_neighbors,
                    key=lambda neighbor: rates[neighbor],
                    reverse=True
                )

                # if there's a tie, break it randomly. Here, making sure that randomized neighbors with equal download rates avoid favoring the same peers.
                selected = []
                index = 0

                while len(selected) < self.k and index < len(sorted_neighbors):
                    current_rate = rates[sorted_neighbors[index]]
                    tied_neighbors = []

                    while (index < len(sorted_neighbors)
                      and rates[sorted_neighbors[index]] == current_rate):
                        tied_neighbors.append(sorted_neighbors[index])
                        index += 1
                    random.shuffle(tied_neighbors)
                    remaining_slots = self.k - len(selected)
                    selected.extend(tied_neighbors[:remaining_slots])

            # store the preferred neighbors.
            #reset the download counter after each selection interval.
            self.preferred_neighbors = set(selected)
            #reset download counters for the next interval.
            for info in self.neighbors.values():
                info["download_rate_count"] = 0

            new_preferred = set(self.preferred_neighbors)
            if new_preferred != previous_preferred:
                self.logger.main(3,sorted(new_preferred))
            return new_preferred

    # track the number of bytes received from each neighbor for preferred selection of neighbors.
    def record_download(self,neighbor_id,bytes_received):
        with self.lock:
            if neighbor_id in self.neighbors:
                self.neighbors[neighbor_id]["download_rate_count"] += bytes_received


    #def get_desired_unchoked_neighbors(self):
     #   with self.lock:
      #      desired = set(self.preferred_neighbors)

       #     if self.optimistic_neighbor is not None:
        #        desired.add(self.optimistic_neighbor)
         #   return desired

   # only interested neighbors that are currently choked are eligible for optimistic unchoking.
    def select_optimistic_neighbor(self):
        with self.lock:
            previous_neighbor = self.optimistic_neighbor
            eligible_neighbors = []

            for neighbor_id, info in self.neighbors.items():
                if info["interested"] and info["choked"]:
                    eligible_neighbors.append(neighbor_id)
            # when the selection changes, we record the newly selected optimistic neighbor.
            if eligible_neighbors:
                self.optimistic_neighbor = random.choice(eligible_neighbors)
            else:
                self.optimistic_neighbor = None

            selected_neighbor = self.optimistic_neighbor

            #log only when a new optimistic neighbor is selected.
            if selected_neighbor is not None and selected_neighbor != previous_neighbor:
                optimistic_logger = Logger.Logger(self.peer_id,selected_neighbor)
                optimistic_logger.main(4)

            return selected_neighbor
    # combine both preferred and optimistic neighbors to determine which peers should be unchoked.
    def get_choking_changes(self):
        with self.lock:
            desired = set(self.preferred_neighbors)

            if self.optimistic_neighbor is not None:
                desired.add(self.optimistic_neighbor)
            current = set()

            for neighbor_id,info in self.neighbors.items():
                if not info["choked"]:
                    current.add(neighbor_id)


            to_unchoke = desired - current
            to_choke = current - desired

            return to_choke, to_unchoke

    def set_neighbor_choked(self, neighbor_id, choked):
        with self.lock:
            if neighbor_id in self.neighbors:
                self.neighbors[neighbor_id]["choked"] = choked

    def update_has_file(self, has_file):
        with self.lock:
            self.has_file = has_file

    # figure which neighbors need a choking-state change and pass those changes to the networking code.
    def apply_choking_changes(self,on_changes):
        # Because we want to prevent overlapping state-change operations so we serialize choking updates.
        with self.action_lock:
            to_choke, to_unchoke = self.get_choking_changes()

            if to_choke or to_unchoke:
                on_changes(to_choke, to_unchoke)

    #update the preferred neighbors every p seconds.
    def preferred_neighbor_loop(self, on_changes):
        while not self.stop_event.wait(self.unchoking):
            self.select_preferred_neighbors()
            self.apply_choking_changes(on_changes)

    #select a new optimistic neighbor every m seconds.
    def optimistic_unchoking_loop(self, on_changes):
        while not self.stop_event.wait(self.optimistic):
            self.select_optimistic_neighbor()
            self.apply_choking_changes(on_changes)

    # start preferred-neighbor and optimistic-unchoking processes in separate threads.
    def start(self, on_changes):
        if self.threads:
            return

        self.stop_event.clear()

        preferred_thread = threading.Thread(
            target=self.preferred_neighbor_loop,
            args=(on_changes,),
            daemon=True
        )

        optimistic_thread = threading.Thread(
            target=self.optimistic_unchoking_loop,
            args=(on_changes,),
            daemon=True
        )

        self.threads = [preferred_thread, optimistic_thread]

        for thread in self.threads:
            thread.start()

    # signal both background threads to stop and wait for them to finish.
    def stop(self):
        self.stop_event.set()

        for thread in self.threads:
            thread.join()
        self.threads.clear()