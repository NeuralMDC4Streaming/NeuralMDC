import random

from Runtime.Actors.Actor import Actor
from Runtime.Event.Event import Event, ControlEvent, RuntimeEvent
from Runtime.Event.PacketEvent import PacketEvent
from Runtime.TrafficManager import TrafficManager, NetworkStatistics, NetworkQuota
from Runtime.configuration import Configuration
from log_analysis import preprocess_folder, chunk_level_analysis

random.seed(42)  # Set the seed for reproducibility


class Runtime(Actor):

    def __init__(self, config: Configuration = None):
        super().__init__()
        self.current_time_in_ms = None
        self.end = False
        self.current_step = 0
        self.event_scheduler = {
            # step_num: [event1, event2, ...]
        }

        self.timer_scheduler = {
            # step -> [actor]
        }
        self.timer_scheduler_keys = []
        if config is None:
            config = Configuration()
        self.config = config
        self.traffic_manager: TrafficManager = TrafficManager(config.scaling_factor, config.ms_per_step, config.trace_id)
        self.colocated_actors = {
            # actor -> [actor1, actor2, ...]
        }

        self.current_quota: NetworkQuota | None = None

        self.ms_per_step = config.ms_per_step

        # log
        self.log_storage = {
            # actor_type, instance_id, log_type, message
        }

        self.dropped_packet_list = []

    # def get_average_throughput_in_mbps(self):
    #     return self.traffic_manager.get_average_throughput_in_mbps()

    def get_average_throughput_in_time(self, start_time_in_ms, end_time_in_ms):
        return self.traffic_manager.get_average_throughput_in_time(start_time_in_ms, end_time_in_ms)

    def colocate_actors(self, actor1: Actor, actor2: Actor):
        self.colocated_actors.setdefault(actor1.get_name(), []).append(actor2.get_name())
        self.colocated_actors.setdefault(actor2.get_name(), []).append(actor1.get_name())

    def latency_in_ms_to_n_steps(self, latency: int) -> int:
        number_of_steps = self.current_quota.get_latency_with_path(0) // self.ms_per_step
        if number_of_steps == 0:
            number_of_steps = 1
        return number_of_steps

    def trigger_event(self, event: Event):
        event.metrics = self.get_network_statistics()
        # check the event type
        if isinstance(event, RuntimeEvent):
            event: RuntimeEvent
            if event.command == "END":
                if self.config.debug:
                    print("Simulation ends {}".format(self.current_step))
                self.end = True
                raise Exception("Simulation ends")

        elif isinstance(event, ControlEvent):
            event: ControlEvent
            # if colocated, trigger immediately
            if event.dest in self.colocated_actors:
                for actor_name in self.colocated_actors[event.dest]:
                    if actor_name == event.src:
                        dest_actor = self.children_actors[event.dest]
                        dest_actor.handle_event(event)
                        return
            # put the control event into the event scheduler, adding the latency
            number_of_steps = self.latency_in_ms_to_n_steps(self.current_quota.get_latency_with_path(0))
            self.event_scheduler.setdefault(self.current_step + number_of_steps, []).append(event)
        elif isinstance(event, PacketEvent):
            event: PacketEvent
            # put the packet event into the event scheduler, processing based on the latency of the path
            number_of_steps = self.latency_in_ms_to_n_steps(self.current_quota.get_latency_with_path(event.path_id))
            self.event_scheduler.setdefault(self.current_step + number_of_steps,
                                            []).append(event)
        else:
            raise Exception("Unknown event type")

    def install_actor(self, actor: Actor):
        # install the timer action of the actor
        for time, action in actor.timer_action.items():
            if time not in self.timer_scheduler:
                self.timer_scheduler[time] = []
            self.timer_scheduler[time].append(actor)

        actor.parent_actor = self
        self.children_actors[actor.get_name()] = actor
        self.timer_scheduler_keys = list(self.timer_scheduler.keys())
        self.timer_scheduler_keys.sort()

    def run(self):
        while True:
            try:
                self.step()
                if self.current_time_in_ms >= 3000000:
                    exit()
            except Exception as e:
                # if it is the end of the simulation, break the loop
                if self.end:
                    Actor.type_to_actor_number = {}
                    break
                else:
                    raise e

        self.collect_logs()

    def step(self):
        # get the network metrics of the current step
        self.current_quota = self.traffic_manager.get_quota(self.current_step)
        self.handle_timer_action()
        self.handle_event_scheduler()
        self.current_step += 1

        self.current_time_in_ms = self.current_step * self.ms_per_step
        if self.config.debug:
            if self.current_time_in_ms % 10000 == 0:
                print(f"Current time: {self.current_time_in_ms / 1000} seconds")

    def get_current_time_in_ms(self):
        return self.current_time_in_ms

    def handle_timer_action(self):
        # if current step can be divided by the time, then trigger the action for the actor
        for key in self.timer_scheduler_keys:
            if self.current_step % key == 0 and self.current_step != 0:
                for actor in self.timer_scheduler[key]:
                    # get the list of actions that need to be triggered
                    actions = actor.timer_action[key]
                    for action in actions:
                        action()

    def handle_event_scheduler(self):
        # check if the current step is in the event scheduler
        total_consumption_of_throughput = []
        # assign 0 to the total consumption of throughput based on the number of paths
        for i in range(self.current_quota.get_path_count()):
            total_consumption_of_throughput.append(0)

        stuck_paths = []
        throughput_list = self.get_throughput_prediction_in_bps()
        best_path = throughput_list.index(max(throughput_list))


        if self.current_step in self.event_scheduler:
            event_list = self.event_scheduler[self.current_step]
            random.shuffle(event_list)
            for event in self.event_scheduler[self.current_step]:
                if isinstance(event, ControlEvent):
                    event: ControlEvent
                    assert event.dest in self.children_actors, f"Actor {event.dest} not found"
                    destination_actor = self.children_actors[event.dest]
                    destination_actor.handle_event(event)
                elif isinstance(event, PacketEvent):
                    event: PacketEvent
                    pk_event = event
                    assert pk_event.dest in self.children_actors
                    destination_actor = self.children_actors[pk_event.dest]
                    path_id = pk_event.path_id
                    if path_id not in stuck_paths:
                        size_in_bit = pk_event.get_remaining_size_in_bit()
                        actual_consumption_bit = self.current_quota.consume_throughput_in_bps_with_path(
                            path_id, size_in_bit)
                        self.log(
                            f"Consuming throughput: {actual_consumption_bit} bit, remaining: {size_in_bit} bit, path_id: {path_id}, best_path: {best_path}"
                        )
                        if self.current_step > 5000:
                            pass
                        if actual_consumption_bit == 0:
                            pk_event.stuck_times += 1
                            if pk_event.stuck_times == 10:
                                pk_event.path_id = best_path
                                pk_event.stuck_times = 0
                        else:
                            pk_event.stuck_times = 0
                        pk_event.update_progress(actual_consumption_bit)
                        remaining_path_throughput = self.current_quota.get_throughput_with_path(path_id)
                        if remaining_path_throughput == 0:
                            stuck_paths.append(path_id)
                    else:
                        pk_event.stuck_times += 1
                        if pk_event.stuck_times == 10:
                            pk_event.path_id = best_path
                            pk_event.stuck_times = 0

                    if pk_event.need_notify_upper_layer():
                        destination_actor.handle_event(pk_event)
                    if pk_event.dropped:
                        pk_event.dropper_time -= 1
                        if pk_event.dropper_time == 0:
                            self.dropped_packet_list.append(pk_event)
                            continue
                    if not pk_event.is_finished():
                        # put the packet event into the next step
                        self.event_scheduler.setdefault(
                            self.current_step + 1, []).append(pk_event)

                else:
                    raise Exception("Unknown event type")

        # delete the current step from the event scheduler
        if self.current_step in self.event_scheduler:
            del self.event_scheduler[self.current_step]

    def get_time_in_ms(self):
        return self.current_step * self.ms_per_step

    def log(self, message, log_type="None"):
        # call detailed log
        self.detailed_log("Runtime", 0, message, log_type)

    def detailed_log(self, actor_type, instance_id, message, log_type="None"):
        # if log_type == "None":
        #     return
        # current time + actor type + instance id + message
        current_time = self.get_time_in_ms() / 1000
        self.log_storage.setdefault(current_time, []).append(
            (actor_type, instance_id, log_type, message))

    def get_network_statistics(self) -> NetworkStatistics:
        return self.traffic_manager.get_metrics(self.current_step)

    #
    # def get_network_prediction(self):
    #     return self.traffic_manager.get_network_prediction(self.current_step)

    def get_current_step_number(self):
        return self.current_step

    def get_throughput_prediction_in_bps(self):
        return self.traffic_manager.get_throughput_prediction_in_bps(self.current_step)

    def get_ms_per_step(self):
        return self.ms_per_step

    def collect_logs(self):
        # create a folder under emulator_logs
        import os
        import time
        import uuid
        import yaml
        if not os.path.exists("emulator_logs"):
            os.makedirs("emulator_logs")
        current_unix_timestamp = int(time.time())
        uuid_str = str(uuid.uuid4())
        folder_name = f"{current_unix_timestamp}_{uuid_str}"
        full_folder_name = f"emulator_logs/{folder_name}"
        os.makedirs(full_folder_name)
        # write the log to the folder and the configuration
        # save config as yaml, save log as csv
        with open(f"{full_folder_name}/config.yaml", "w") as f:
            yaml.dump(self.config.to_dict(), f)
        with open(f"{full_folder_name}/log.csv", "w") as f:
            f.write("time|actor_type|instance_id|log_type|message\n")
            for time, logs in self.log_storage.items():
                for log in logs:
                    f.write(f"{time}|{log[0]}|{log[1]}|{log[2]}|{log[3]}\n")
        preprocess_folder(folder_name)
        chunk_level_analysis(folder_name)
