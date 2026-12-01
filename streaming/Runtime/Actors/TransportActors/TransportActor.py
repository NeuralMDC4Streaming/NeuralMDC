from Runtime.Actors.Actor import Actor
from Runtime.Event.Event import ControlEvent
from Runtime.Event.PacketEvent import PacketEvent, DropPacketEvent
from Runtime.Event.Task import Task
from Runtime.Event.TransportTask import APPTransportTask, APPTaskDone, TransportDataTask, AcknowledgementTask, \
    APPRetransmissionTask, TransportRetransmissionTask, APPCancelTask, TransportCancelTask
from Runtime.TrafficManager import NetworkStatistics


class TransportActor(Actor):
    def __init__(self):
        super().__init__()
        self.timer_action = {1: [self.transport]}
        self.pair_actor_name = "TransportActor_1" if self.instance_id == 0 else "TransportActor_0"

        self.network_statistics: NetworkStatistics | None = None

        self.sender_task_id_to_transport_task_sending = {
            # task_id -> task
        }
        self.receiver_task_id_to_transport_data_task_delegated = {

        }
        self.transport_data_task_id_to_app_task: dict[int, APPTransportTask] = {
            # transport_task_id -> AppTask
        }
        self.receiver_app_task_id_to_transport_data_task_list: dict[int, list[TransportDataTask]] = {
            # app_task_id -> [transport_task1, transport_task2, ...]
        }
        self.sender_transport_data_task_to_packet_event: dict[TransportDataTask, PacketEvent] = {
            # transport_task -> packet_event
        }

    def handle_event(self, event):
        match event:
            case ControlEvent():
                event: ControlEvent
                self.handle_control_event(event)
            case PacketEvent():
                event: PacketEvent
                self.handle_packet_event(event)
            case _:
                raise NotImplementedError("Unhandled event type")

    def transport(self):
        pass

    def handle_control_event(self, event: ControlEvent):
        task = event.task
        if isinstance(task, TransportDataTask):
            self._handle_transport_data_task(task)
        elif isinstance(task, TransportRetransmissionTask):
            self._handle_transport_retransmission_task(task)
        elif isinstance(task, APPTransportTask):
            self._handle_app_transport_task(task)
        elif isinstance(task, APPRetransmissionTask):
            self._handle_app_retransmission_task(task)
        elif isinstance(task, APPCancelTask):
            self.__handle_app_cancel_task(task)
        elif isinstance(task, TransportCancelTask):
            self._handle_transport_cancel_task(task)
        else:
            raise NotImplementedError("Unhandled control task type")

    def _handle_app_retransmission_task(self, task: APPRetransmissionTask):
        corresponding_transport_task_list = self.receiver_app_task_id_to_transport_data_task_list.get(task.app_task_id)
        for transport_task in corresponding_transport_task_list:
            self.trigger_event(
                ControlEvent(self.get_name(), self.pair_actor_name,
                             TransportRetransmissionTask(transport_task, task.path_id))
            )

    def __handle_app_cancel_task(self, task: APPCancelTask):
        corresponding_transport_task_list = self.receiver_app_task_id_to_transport_data_task_list.get(task.app_task_id)
        for transport_task in corresponding_transport_task_list:
            self.trigger_event(
                ControlEvent(self.get_name(), self.pair_actor_name,
                             TransportCancelTask(transport_task.id))
            )

    def _handle_app_transport_task(self, task: APPTransportTask):
        assert task.type == "GET", "Only support GET task"
        self.log(f"Received APP task: {task.size_in_byte} bytes")
        app_task: APPTransportTask = task
        path_id = app_task.path_id
        if path_id == -1:  # use minRTT
            raise NotImplementedError("Not implemented")
        else:
            transport_data_task = TransportDataTask(self.get_name(), self.pair_actor_name, app_task.size_in_byte,
                                                    path_id=app_task.path_id, app_task=app_task)
            self.receiver_app_task_id_to_transport_data_task_list.setdefault(app_task.id, []).append(
                transport_data_task)
        self.trigger_event(
            ControlEvent(self.get_name(), self.pair_actor_name, transport_data_task)
        )
        self.receiver_task_id_to_transport_data_task_delegated[transport_data_task.id] = transport_data_task

    def handle_packet_event(self, pk_event: PacketEvent):
        transport_data_task = pk_event.transport_data_task
        app_transport_task: APPTransportTask = transport_data_task.app_task
        assert app_transport_task.id in self.receiver_app_task_id_to_transport_data_task_list, "App task not found"
        transport_data_task_list = self.receiver_app_task_id_to_transport_data_task_list.get(app_transport_task.id)
        # remove the transport task from the list
        assert transport_data_task in transport_data_task_list, "Transport task not found"

        self.trigger_event(
            ControlEvent(self.get_name(),
                         app_transport_task.src,
                         APPTaskDone(app_transport_task, progress=pk_event.get_progress()))
        )
        if pk_event.is_finished():
            transport_data_task_list.remove(transport_data_task)
        return

    def _handle_transport_data_task(self, task: TransportDataTask):
        self.sender_task_id_to_transport_task_sending[task.id] = task
        new_packet_event = PacketEvent(task.dst, task.src, task)
        self.sender_transport_data_task_to_packet_event[task] = new_packet_event
        self.trigger_event(
            new_packet_event  # switch src and dst and begin sending
        )

    def _handle_transport_retransmission_task(self, task: TransportRetransmissionTask):
        corresponding_transport_data_task = task.transport_data_task
        corresponding_transport_data_task.path_id = task.path_id
        corresponding_packet_event = self.sender_transport_data_task_to_packet_event.get(corresponding_transport_data_task)
        corresponding_packet_event.path_id = task.path_id

    def _handle_transport_cancel_task(self, task: TransportCancelTask):
        transport_task_id = task.transport_task_id
        task = Task.uuid_to_instance.get(transport_task_id)
        packet_event = self.sender_transport_data_task_to_packet_event.get(task)
        packet_event.dropped = True
