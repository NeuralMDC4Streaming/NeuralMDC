from Runtime.Event.Event import Event, ControlEvent
from Runtime.Event.PacketEvent import PacketEvent
from Runtime.TrafficManager import NetworkStatistics


class Actor:
    type_to_actor_number = {
        # actor_type: actor_number
    }
    def __init__(self):
        self.actor_type = self.__class__.__name__
        self.runtime = None
        self.children_actors = {
            # actor_name: actor
        }
        self.timer_action = {
            # step number: [action_list]
        }
        self.parent_actor = None
        self.registered = False

        if self.actor_type not in Actor.type_to_actor_number:
            Actor.type_to_actor_number[self.actor_type] = 0
        self.instance_id = Actor.type_to_actor_number[self.actor_type]
        Actor.type_to_actor_number[self.actor_type] += 1

    def __str__(self) -> str:
        return self.actor_type + "_" + str(self.instance_id)

    def trigger_event(self, event: Event):
        # pass the event to the parent actor
        if self.parent_actor is not None:
            self.parent_actor.trigger_event(event)
        else:
            raise NotImplementedError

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

    def handle_control_event(self, event: ControlEvent):
        raise NotImplementedError

    def handle_packet_event(self, event: PacketEvent):
        raise NotImplementedError

    def get_name(self):
        return str(self.__class__.__name__) + "_" + str(self.instance_id)

    def install_actor(self, actor: "Actor"):
        self.children_actors[actor.get_name()] = actor

    def log(self, message: str, log_type: str = "None"):
        self.parent_actor.detailed_log(self.actor_type, self.instance_id, message, log_type)

    def detailed_log(self, actor_type: str, instance_id: int, message: str, log_type: str = "None"):
        # pass to parent
        if self.parent_actor is not None:
            self.parent_actor.detailed_log(actor_type, instance_id, message, log_type)
        else:
            raise NotImplementedError

    def get_network_statistics(self) -> NetworkStatistics:
        if self.parent_actor is not None:
            return self.parent_actor.get_network_statistics()
        else:
            raise NotImplementedError

    def get_current_step_number(self):
        if self.parent_actor is not None:
            return self.parent_actor.get_current_step_number()
        else:
            raise NotImplementedError


    def get_time_in_ms(self):
        if self.parent_actor is not None:
            return self.parent_actor.get_time_in_ms()
        else:
            raise NotImplementedError

    def get_throughput_prediction_in_bps(self):
        if self.parent_actor is not None:
            return self.parent_actor.get_throughput_prediction_in_bps()
        else:
            raise NotImplementedError

    def get_ms_per_step(self):
        if self.parent_actor is not None:
            return self.parent_actor.get_ms_per_step()
        else:
            raise NotImplementedError
