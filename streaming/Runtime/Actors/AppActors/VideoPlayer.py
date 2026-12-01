import random

from Runtime.Actors.Actor import Actor
from Runtime.Actors.AppActors.VideoBufferManagement import BufferManager
from Runtime.Actors.AppActors.VideoChunk import VideoChunk, VideoPartialChunk
from Runtime.Actors.AppActors.VideoManifest import Manifest
from Runtime.Actors.AppActors.VideoPlayerEnum import VideoPlayerPlaybackState, PathSelectionPolicy, ABRPolicy
from Runtime.Actors.AppActors.VideoPlayerRequestManager import RequestManager
from Runtime.Event.TransportTask import APPTransportTask, APPTaskDone, APPRetransmissionTask, APPCancelTask
from Runtime.Event.Task import Task
from Runtime.Event.Event import ControlEvent, RuntimeEvent


class VideoPlayer(Actor):
    def __init__(self, buffer_threshold=30):
        super().__init__()
        self.path_scheduling_policy_handlers: dict = {
            PathSelectionPolicy.OffloadToTransportLayer: self.execute_offloading_to_transport_layer_policy,
            PathSelectionPolicy.SEQUENTIAL: self.execute_sequential_logic,
            PathSelectionPolicy.BEST_PATH: self.execute_best_path_policy,
            PathSelectionPolicy.PARALLEL: self.execute_parallel_logic,
            PathSelectionPolicy.FIRST_PATH: self.execute_first_path_policy,
        }

        self.abr_policy_handlers = {
            ABRPolicy.BufferBased: self.buffer_based,
        }
        self.timer_action = {
            1: [self.playback_logic, self.request_logic, self.retransmission_logic],
        }
        self.state = VideoPlayerPlaybackState.IDLE
        self.buffer_manager = BufferManager()

        # The buffering logic of a VOD player consists of two primary states: filling and waiting. In the filling state,
        # the player actively fetches video segments to maintain a sufficient buffer for smooth playback, resuming this
        # process when the buffer drops below a predefined threshold. Once the buffer reaches its target level,
        # the player enters a waiting or idle state, pausing segment fetching until the buffer depletes again.
        # This cycle ensures continuous playback by dynamically switching between filling and waiting as needed.
        # request manager related states
        self.buffer_threshold = 15  # 30 seconds
        self.low_buffer_threshold = 10
        self.cooldown = False  # cooldown if buffer threshold is reached
        self.next_chunk_to_request_id_in_time_dimension = 0

        # playback logic related states
        self.current_playing_chunk_id_in_time_dimension = 0
        self.playback_progress_within_chunk_in_ms = 0
        self.current_quality_level = 0
        self.quality_level_history = []
        self.quality_to_playable_dict = None
        self.startup_time = 0
        self.end_time = 0
        self.buffered_time = 0
        self.started_chunk_id_in_time_dimension = []

        self.consecutive_buffering_time = 0
        self.previous_buffering_time_in_ms = -1

        # info related to the video represented by the manifest
        self.manifest: Manifest | None = None
        self.request_manager = RequestManager()
        # policy
        self.path_scheduling_policy: PathSelectionPolicy = PathSelectionPolicy.OffloadToTransportLayer
        self.abr_policy: ABRPolicy = ABRPolicy.BufferBased

    def get_statistics(self):
        return {
            "startup_time": self.startup_time,
            "buffered_time": self.buffered_time,
            "total_time": self.end_time - self.startup_time,
            "end_time": self.end_time,
            "buffering_ratio": self.buffered_time / (self.end_time - self.startup_time),
        }

    def get_best_path_id(self):
        throughput = self.get_throughput_prediction_in_bps()
        return throughput.index(max(throughput))

    def summarize_performance(self):
        print(f"buffering_ratio = {self.buffered_time / (self.end_time - self.startup_time)}")

    def get_surplus_buffer_chunks_n(self):
        latest_chunk_id_in_buffer = self.buffer_manager.largest_chunk_id()
        if latest_chunk_id_in_buffer == -1:
            return 0
        surplus_buffer_chunks_n = latest_chunk_id_in_buffer - self.current_playing_chunk_id_in_time_dimension
        if surplus_buffer_chunks_n < 0:
            return 0
        return surplus_buffer_chunks_n

    def has_reached_buffer_threshold(self):
        if self.get_surplus_buffer_chunks_n() >= self.buffer_threshold:
            self.cooldown = True

    def has_reached_low_buffer_threshold(self):
        if self.get_surplus_buffer_chunks_n() <= self.low_buffer_threshold:
            self.cooldown = False

    def get_next_chunk_to_request(self):
        return self.next_chunk_to_request_id_in_time_dimension

    def whether_need_cooldown(self):
        self.has_reached_buffer_threshold()
        self.has_reached_low_buffer_threshold()
        return self.cooldown

    def load_manifest(self, manifest: Manifest):
        pass

    def update_quality_level(self):
        raise NotImplementedError

    def update_chunk_playback_progress(self):
        self.playback_progress_within_chunk_in_ms += self.get_ms_per_step()
        if self.playback_progress_within_chunk_in_ms == self.manifest.chunk_length_in_ms:
            self.playback_progress_within_chunk_in_ms = 0
            self.current_playing_chunk_id_in_time_dimension += 1
            # cancel the ongoing tasks that are obsolete
            if self.path_scheduling_policy == PathSelectionPolicy.PARALLEL:
                for task in self.request_manager.get_obsolete_tasks(
                        self.current_playing_chunk_id_in_time_dimension - 1):
                    self.trigger_event(
                        ControlEvent(self.get_name(), "TransportActor_0", APPCancelTask(self.get_name(), task))
                    )
                    self.log(
                        str(
                            {
                                "chunk_id_in_time_dimension": (self.current_playing_chunk_id_in_time_dimension - 1)
                            }
                        ), "CANCEL"
                    )

            return "chunk_done"
        else:
            return "chunk_playing"

    def playback_logic(self):
        match self.state:
            case VideoPlayerPlaybackState.IDLE:
                self.playback_logic_handle_not_idle()
            case VideoPlayerPlaybackState.NOT_IDLE_PLAYING:
                result = self.update_chunk_playback_progress()
                if result == "chunk_done":
                    # check whether video is done
                    # if self.current_playing_chunk_id == self.manifest.total_chunks_in_time_dimension:
                    if self.current_playing_chunk_id_in_time_dimension == self.manifest.total_chunks_in_time_dimension:
                        self.playback_logic_handle_not_idle_done()
                    else:
                        self.playback_logic_handle_not_idle()

            case VideoPlayerPlaybackState.NOT_IDLE_BUFFERING:
                self.playback_logic_handle_not_idle()
            case _:
                raise NotImplementedError("Unhandled state")

        self.log_current_state()

    def buffer_based(self):
        n_surplus_buffer_chunks = self.get_surplus_buffer_chunks_n()
        # if the buffer exceeds lower threshold, then quality to highest quality
        if n_surplus_buffer_chunks >= self.low_buffer_threshold:
            return self.manifest.highest_quality()
        # if the buffer is below lower threshold, then map surplus buffer chunks to quality levels
        ratio = n_surplus_buffer_chunks / self.low_buffer_threshold
        quality_level = int(ratio * self.manifest.highest_quality())
        return quality_level

    def playback_logic_handle_not_idle_done(self):
        self.end_time = self.get_time_in_ms()
        self.trigger_event(RuntimeEvent("END"))

    def decide_playable(self):
        # codec specific
        raise NotImplementedError

    def playback_logic_handle_not_idle(self):
        self.quality_to_playable_dict = self.decide_playable()

        values = self.quality_to_playable_dict.values()

        # if one of the values is greater than 0, then the video is playable
        if not any(values):
            self.state = VideoPlayerPlaybackState.NOT_IDLE_BUFFERING
            if self.startup_time != 0:  # only counted as buffering if the video has started
                self.buffered_time += self.get_ms_per_step()
            return

        self.state = VideoPlayerPlaybackState.NOT_IDLE_PLAYING

        # current quality level is the highest quality level that is playable
        highest_playable_quality = -1
        for quality_level, whether_playable in self.quality_to_playable_dict.items():
            if whether_playable and quality_level > highest_playable_quality:
                highest_playable_quality = quality_level
        self.current_quality_level = highest_playable_quality

        assert self.current_quality_level != -1, "Quality level not found"

        if self.current_playing_chunk_id_in_time_dimension == 0:
            self.startup_time = self.get_time_in_ms()

    def get_average_quality_level(self):
        return sum(self.quality_level_history) / len(self.quality_level_history)

    def add_app_task_for_video_chunk(self, video_chunk: VideoChunk, app_transport_task: APPTransportTask):
        # called by the policy handlers
        is_critical = video_chunk.is_critical()
        chunk_id_in_time_dimension = video_chunk.chunk_id_in_time_dimension
        if is_critical:
            self.request_manager.add_hard_ongoing_task(video_chunk.id, app_transport_task.id,
                                                       chunk_id_in_time_dimension)
        else:
            self.request_manager.add_soft_ongoing_task(video_chunk.id, app_transport_task.id,
                                                       chunk_id_in_time_dimension)
        self.trigger_event(
            ControlEvent(self.get_name(), "TransportActor_0", app_transport_task)
        )

    def retransmission_logic(self):
        return
        # get the best path
        best_path_id = self.get_best_path_id()
        hard_ongoing_chunk_id_list = self.request_manager.get_hard_ongoing_chunk_id_list()
        if len(hard_ongoing_chunk_id_list) == 0:
            return

        if self.get_current_step_number() == 50 * 100:
            pass
        for hard_ongoing_chunk_id in hard_ongoing_chunk_id_list:
            corresponding_app_task_id_list = self.request_manager.get_ongoing_hard_app_task_id_list_by_chunk_id(
                hard_ongoing_chunk_id)

            for app_task_id in corresponding_app_task_id_list:
                existing_task = APPTransportTask.uuid_to_instance[app_task_id]
                existing_path_id = existing_task.path_id
                if existing_path_id != best_path_id:
                    self.trigger_event(
                        ControlEvent(self.get_name(), "TransportActor_0",
                                     APPRetransmissionTask(self.get_name(), app_task_id, best_path_id))
                    )
                    self.log(
                        str(
                            {
                                "chunk_id_in_time_dimension": VideoChunk.get_id_time_dimension(hard_ongoing_chunk_id),
                                "path_id": best_path_id
                            }
                        ), "RETRANSMISSION"
                    )

    def log_current_state(self):
        match self.state:
            case VideoPlayerPlaybackState.IDLE:
                self.log("IDLE")
            case VideoPlayerPlaybackState.NOT_IDLE:
                self.log("NOT_IDLE")
            case VideoPlayerPlaybackState.NOT_IDLE_PLAYING:
                bitrate = self.get_bitrate()
                self.log(
                    str(
                        {
                            "chunk_id_in_time_dimension": self.current_playing_chunk_id_in_time_dimension,
                            "current_playing_progress": self.playback_progress_within_chunk_in_ms,
                            "current_quality_level": self.current_quality_level,
                            "quality_to_playable_dict": self.quality_to_playable_dict,
                            "bitrate": bitrate
                        }
                    ), "PLAYING"
                )
                if self.current_playing_chunk_id_in_time_dimension not in self.started_chunk_id_in_time_dimension:
                    self.log(
                        f"chunk_id_in_time_dimension: {self.current_playing_chunk_id_in_time_dimension}"
                        , "START_PLAYING")
                    self.started_chunk_id_in_time_dimension.append(self.current_playing_chunk_id_in_time_dimension)
                self.consecutive_buffering_time = 0
                self.previous_buffering_time_in_ms = -1
            case VideoPlayerPlaybackState.NOT_IDLE_BUFFERING:
                if self.startup_time != 0:
                    self.log(
                        f"chunk_id_in_time_dimension: {self.current_playing_chunk_id_in_time_dimension}"
                        , "BUFFERING")
                    current_time_in_ms = self.get_time_in_ms()
                    if self.previous_buffering_time_in_ms == -1:
                        self.previous_buffering_time_in_ms = current_time_in_ms
                    else:
                        if self.previous_buffering_time_in_ms == current_time_in_ms - self.get_ms_per_step():
                            self.consecutive_buffering_time += self.get_ms_per_step()
                        if self.consecutive_buffering_time >= 50000:
                            #  print("Buffering too long")
                            pass
                    self.previous_buffering_time_in_ms = current_time_in_ms

            case VideoPlayerPlaybackState.NOT_IDLE_DONE:
                self.log("NOT_IDLE_DONE")
            case _:
                raise NotImplementedError("Unhandled state")

        # log the buffer size
        self.log(
            f"buffer_size: {self.get_surplus_buffer_chunks_n()}"
            , "BUFFER_SIZE"
        )

    def request_logic(self):
        if self.next_chunk_to_request_id_in_time_dimension == -1:
            return  # do nothing if the video is done
        if self.request_manager.is_there_chunk_under_request():
            return  # do nothing if there is an outstanding task
        if self.whether_need_cooldown():
            return  # do nothing if the buffer is relatively full
        # select the quality level
        quality_level = self.abr_policy_handlers[self.abr_policy]()
        self.log(
            f"Requesting chunk {self.next_chunk_to_request_id_in_time_dimension} with quality level {quality_level}")
        self.log(str(
            {
                "chunk_id_in_time_dimension": self.next_chunk_to_request_id_in_time_dimension,
                "quality_level": quality_level
            }), "REQUEST")
        # get the list of chunks to request
        video_chunk_list = self.manifest.get_chunk_list_for_chunk_id_in_time_dimension_and_quality_level(
            self.next_chunk_to_request_id_in_time_dimension, quality_level)
        # execute the policy
        result = self.path_scheduling_policy_handlers[self.path_scheduling_policy](video_chunk_list)
        if result == -1:
            return
        self.next_chunk_to_request_id_in_time_dimension += 1
        if self.next_chunk_to_request_id_in_time_dimension == self.manifest.total_chunks_in_time_dimension:
            self.next_chunk_to_request_id_in_time_dimension = -1

    def execute_best_path_policy(self, video_chunk_list: list[VideoChunk]):
        throughput_list_in_bps = self.get_throughput_prediction_in_bps()
        for video_chunk in video_chunk_list:
            best_path = throughput_list_in_bps.index(max(throughput_list_in_bps))
            app_transport_task = APPTransportTask(self.get_name(), video_chunk.size_in_byte,
                                                  start_time_in_ms=self.get_time_in_ms(),
                                                  path_id=best_path)
            self.add_app_task_for_video_chunk(video_chunk, app_transport_task)
            # print("Request Chunk on Best Path", video_chunk.chunk_id_in_time_dimension, best_path)

    def execute_sequential_logic(self, video_chunk_list: list[VideoChunk]):
        throughput_list = self.get_throughput_prediction_in_bps()
        # if all the throughput is 0, then just use best path
        if all(throughput == 0 for throughput in throughput_list):
            self.execute_best_path_policy(video_chunk_list)
            return

        for video_chunk in video_chunk_list:
            partial_chunks, path_list = video_chunk.split_into_partial_chunks(throughput_list)
            self.log(
                str(
                    {
                        "video_chunk": str(video_chunk),
                        "number_of_partial_chunks": len(partial_chunks),
                    }
                ),
                "SPLIT"
            )
            for partial_chunk, path_id in zip(partial_chunks, path_list):
                app_transport_task = APPTransportTask(self.get_name(), partial_chunk.size_in_byte,
                                                      start_time_in_ms=self.get_time_in_ms(),
                                                      path_id=path_id)
                self.add_app_task_for_video_chunk(partial_chunk, app_transport_task)

    def execute_parallel_logic(self, video_chunk_list: list[VideoChunk]):
        throughput_list = self.get_throughput_prediction_in_bps()
        throughput_in_byte_list = [throughput * 320 for throughput in throughput_list]  # TODO hack
        # sort the video chunk list by quality level, ascending
        video_chunk_list.sort(key=lambda x: x.quality_level)  # we want prioritize the base layer, hence the sorting
        available_paths = []
        for i in range(len(throughput_in_byte_list)):
            if throughput_in_byte_list[i] > 0:
                available_paths.append(i)

        # the logic is the following:
        # select the best path, then see whether the chunk can be transmitted
        # if yes, then transmit the chunk on the path
        # if no, quit
        def can_transmit(chunk_size_in_byte, throughput_in_byte):
            return chunk_size_in_byte <= (throughput_in_byte * self.manifest.chunk_length_in_ms / 1000)

        def get_best_path(throughput_list):
            return throughput_list.index(max(throughput_list))

        sent = False
        unsent_chunk_list = []
        for video_chunk in video_chunk_list:
            unsent_chunk_list.append(video_chunk)

        for video_chunk in video_chunk_list:
            best_path = get_best_path(throughput_in_byte_list)
            if can_transmit(video_chunk.size_in_byte, throughput_in_byte_list[best_path]):
                app_transport_task = APPTransportTask(self.get_name(), video_chunk.size_in_byte,
                                                      start_time_in_ms=self.get_time_in_ms(),
                                                      path_id=best_path)
                throughput_in_byte_list[best_path] -= video_chunk.size_in_byte
                self.add_app_task_for_video_chunk(video_chunk, app_transport_task)
                self.log(str({
                    "chunk": str(video_chunk),
                    "path_id": best_path
                }), "PARALLEL_DECISION")
                unsent_chunk_list.remove(video_chunk)
                sent = True
            else:
                break

        if not sent:  # at least one chunk must be sent. Must be the base layer if applicable. Otherwise, just send the first one
            # to the best path
            # self.execute_first_path_policy(video_chunk_list[:1])
            return -1

        if self.codec == "MDC":
            if unsent_chunk_list != []:
                self.pass_list.append(video_chunk.chunk_id_in_time_dimension)
                return
            # randomly send the chunks to the rest of the available_paths
            # for chunk in unsent_chunk_list:
            #     best_path = random.choice(available_paths)
            #     app_transport_task = APPTransportTask(self.get_name(), chunk.size_in_byte,
            #                                           start_time_in_ms=self.get_time_in_ms(),
            #                                           path_id=best_path)
            #     self.add_app_task_for_video_chunk(chunk, app_transport_task)
            #     self.log(str({
            #         "chunk": str(chunk),
            #         "path_id": best_path
            #     }), "PARALLEL_DECISION")
            #     unsent_chunk_list.remove(chunk)

        else:
            self.execute_best_path_policy(unsent_chunk_list)

        # for chunk in unsent_chunk_list:
        #     for path in range(2,
        #                       len(throughput_in_byte_list)):  # check the rest of the paths to see if they can transmit the chunk
        #         if can_transmit(chunk.size_in_byte, throughput_in_byte_list[path]):
        #             app_transport_task = APPTransportTask(self.get_name(), chunk.size_in_byte,
        #                                                   start_time_in_ms=self.get_time_in_ms(),
        #                                                   path_id=path)
        #             throughput_in_byte_list[path] -= chunk.size_in_byte
        #             self.add_app_task_for_video_chunk(chunk, app_transport_task)
        #             self.log(str({
        #                 "chunk": str(chunk),
        #                 "path_id": path
        #             }), "PARALLEL_DECISION")

    def execute_offloading_to_transport_layer_policy(self, video_chunk_list: list[VideoChunk]):
        for video_chunk in video_chunk_list:
            app_transport_task = APPTransportTask(self.get_name(), video_chunk.size_in_byte,
                                                  start_time_in_ms=self.get_time_in_ms())
            self.add_app_task_for_video_chunk(video_chunk, app_transport_task)

    def execute_first_path_policy(self, video_chunk_list: list[VideoChunk]):
        for video_chunk in video_chunk_list:
            app_transport_task = APPTransportTask(self.get_name(), video_chunk.size_in_byte,
                                                  start_time_in_ms=self.get_time_in_ms(),
                                                  path_id=0)
            self.add_app_task_for_video_chunk(video_chunk, app_transport_task)

    def handle_control_event(self, event: ControlEvent):
        task: Task = event.task
        match task:
            case APPTaskDone():
                task: APPTaskDone
                chunk_id = self.request_manager.get_chunk_id_by_app_transport_task_id(task.app_task.id)
                assert chunk_id in VideoChunk.uuid_to_instance, "Chunk not found"
                chunk: VideoChunk = VideoChunk.uuid_to_instance[chunk_id]
                self.buffer_manager.update_chunk(chunk, progress=task.progress)
                self.log(
                    str(
                        {
                            "chunk": str(chunk),
                            "progress": task.progress
                        }
                    ), "TRANSMISSION_IN_PROGRESS"
                )

                if task.progress == 1:
                    self.request_manager.finish_task(task.app_task.id)
                    # check whether the chunk is before the current playing chunk
                    if chunk.chunk_id_in_time_dimension < self.current_playing_chunk_id_in_time_dimension:
                        self.log(
                            str(
                                {
                                    "chunk": str(chunk)
                                }
                            )
                            , "WASTED_TRANSMISSION"
                        )
                    self.log_transmission_done(chunk)
            case _:
                raise NotImplementedError("Unhandled task type")

    def log_transmission_done(self, chunk):
        raise NotImplementedError

    def get_bitrate(self):
        # assume we have
        # "current_quality_level": self.current_quality_level,
        # "quality_to_playable_dict": self.quality_to_playable_dict
        # codec specific
        raise NotImplementedError
