from Runtime.Event.Event import Event


class PacketEvent(Event):
    def __init__(self, src, dest, transport_data_task):
        super().__init__(src, dest)
        self.transport_data_task = transport_data_task
        self.stuck_times = 0  # assume if the packet is stuck for 10 times, it is lost
        self.progress = 0
        self.updated_times = 0  # trigger update event 10 times
        self.dropped = False
        self.dropper_time = 10  # drop the packet if the dropper_time is 0
        self.path_id = transport_data_task.path_id

    def __str__(self):
        return f"PacketEvent: {self.src} -> {self.dest} : {self.transport_data_task.size_in_bit} bytes, id: {self.id}"

    def update_progress(self, consumed_in_bit):
        self.progress = self.transport_data_task.update_progress(consumed_in_bit)

    def need_notify_upper_layer(self):
        if self.progress == 1:
            return True
        temp = self.progress * 10
        if self.updated_times < temp:
            self.updated_times = int(temp) + 1
            return True
        return False

    def is_finished(self):
        return self.progress == 1

    def get_remaining_size_in_bit(self):
        return self.transport_data_task.size_in_bit - self.transport_data_task.transmitted_size_in_progress

    def get_progress(self):
        return self.progress


class DropPacketEvent(Event):
    def __init__(self, packet_event_id):
        super().__init__("DropPacketEvent", "DropPacketEvent")
        self.packet_event_id = packet_event_id
