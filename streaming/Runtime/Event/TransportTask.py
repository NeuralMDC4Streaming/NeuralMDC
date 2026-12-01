from Runtime.Actors.AppActors.ByteRange import InclusiveByteRangeCollection
from Runtime.Event.PacketEvent import PacketEvent
from Runtime.Event.Task import Task


class APPTransportTask(Task):
    def __init__(self, src, size_in_byte, start_time_in_ms=-1, path_id=-1, task_estimated_duration=-1):
        super().__init__()
        self.src = src
        self.size_in_byte = size_in_byte
        self.type = "GET"  # download task, hardcoded for now
        self.start_time_in_ms = start_time_in_ms  # start time in ms
        self.end_time = -1
        self.path_id = path_id  # if path_id is -1, then it is not set
        self.progress = 0
        self.task_estimated_duration_in_ms = task_estimated_duration
        self.estimated_finish_time_in_ms = self.start_time_in_ms + self.task_estimated_duration_in_ms

    def update_progress(self, progress):
        self.progress = progress


class APPRetransmissionTask(Task):
    def __init__(self, src, app_task_id, path_id=-1):
        super().__init__()
        self.src = src
        self.app_task_id = app_task_id
        self.path_id = path_id


class APPCancelTask(Task):
    def __init__(self, src, app_task_id):
        # only usable for tight control loop
        super().__init__()
        self.src = src
        self.app_task_id = app_task_id


class APPTaskDone(Task):
    def __init__(self, app_task, progress):
        super().__init__()
        self.app_task = app_task
        self.progress = progress


class TransportTask(Task):
    def __init__(self):
        super().__init__()


class TransportDataTask(TransportTask):
    def __init__(self, src: str, dst: str, size_in_byte: int, path_id=-1, app_task=None):
        super().__init__()
        self.packet_id_to_packet_event: dict[int, PacketEvent] = {}
        self.packet_event_list = []
        self.unsent_packet_id_list = []
        self.acknowledged_packet_id_list = []
        self.size_in_bit = size_in_byte * 8
        self.src = src
        self.dst = dst
        self.mtu_in_bit = 1500 * 8 * 100  # increase mtu for faster simulation
        self.type = "GET"  # hardcoded
        self.path_id = path_id  # if path_id is -1, then it is not set
        self.total_packet_n = 0
        self.acknowledged_packet_n = 0

        self.app_task: APPTransportTask = app_task
        self.app_task_done_bool = False
        self.transmitted_size_in_progress = 0

    def update_progress(self, transmitted_size_in_bit):
        self.transmitted_size_in_progress += transmitted_size_in_bit
        if self.transmitted_size_in_progress == self.size_in_bit:
            self.app_task_done_bool = True
        if self.transmitted_size_in_progress > self.size_in_bit:
            raise Exception("Progress exceeds the total size of the task")
        return self.transmitted_size_in_progress / self.size_in_bit

    def is_finished(self):
        return self.transmitted_size_in_progress == self.size_in_bit

    def segmentation(self):
        raise NotImplementedError
        remaining_size_in_bit = self.size_in_bit
        packet_event_list = []
        while remaining_size_in_bit >= self.mtu_in_bit:
            packet_event_list += [PacketEvent(self.dst, self.src, self.mtu_in_bit, self.path_id, self.id)]
            remaining_size_in_bit -= self.mtu_in_bit

        if remaining_size_in_bit > 0:
            packet_event_list += [PacketEvent(self.dst, self.src, remaining_size_in_bit, self.path_id, self.id)]

        self.packet_event_list: list[PacketEvent] = packet_event_list
        self.total_packet_n = len(packet_event_list)
        # sort the list by packet size
        self.packet_event_list.sort(key=lambda x: x.size_in_bit, reverse=False)  # sort by size in ascending order
        self.unsent_packet_id_list = [packet_event.id for packet_event in self.packet_event_list]
        self.packet_id_to_packet_event = {packet_event.id: packet_event for packet_event in self.packet_event_list}
        return packet_event_list

    def acknowledge(self, packet_id):
        if packet_id in self.acknowledged_packet_id_list:
            return
        self.acknowledged_packet_id_list.append(packet_id)
        self.acknowledged_packet_n += 1

    def transport_task_done(self):
        return self.acknowledged_packet_n == self.total_packet_n

    def app_task_done(self):
        return self.app_task_done_bool

    def flow_control_limit_send_on_unsent_packet_list(self, flow_control_limit: list):
        raise NotImplementedError

    def path_schedule(self, packet_event: PacketEvent):
        # randomly select a path based on rtt
        raise NotImplementedError

    def random_schedule_packet(self):
        pass

    def proportional_schedule_packet(self):
        pass

    def minrtt_schedule_packet(self):
        raise NotImplementedError

    def __str__(self):
        return f"(TransportTask: {self.size_in_bit} bytes, id: {self.id}, dst: {self.dst})"


class TransportRetransmissionTask(TransportTask):
    def __init__(self, transport_data_task, path_id=-1):
        super().__init__()
        self.transport_data_task = transport_data_task
        self.path_id = path_id


class TransportCancelTask(TransportTask):
    def __init__(self, transport_task_id):
        super().__init__()
        self.transport_task_id = transport_task_id


class AcknowledgementTask(TransportTask):
    def __init__(self, packet_id: int, src: str, dst: str):
        super().__init__()
        self.packet_id = packet_id
        self.src = src
        self.dst = dst

    def __str__(self):
        return f"(AcknowledgementTask: {self.packet_id}, src: {self.src}, dst: {self.dst})"
