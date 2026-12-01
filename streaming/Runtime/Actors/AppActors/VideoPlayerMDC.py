from Runtime.Actors.AppActors.VideoChunk import VideoChunkMDC, VideoPartialChunk, VideoChunk
from Runtime.Actors.AppActors.VideoPlayer import VideoPlayer
from Runtime.Actors.AppActors.VideoManifest import ManifestMDC
from Runtime.Event.Event import ControlEvent
from Runtime.Event.Task import Task
from Runtime.Event.TransportTask import APPTransportTask, APPTaskDone


class VideoPlayerMDC(VideoPlayer):
    def __init__(self, manifest: ManifestMDC, request_threshold, buffer_threshold):
        super().__init__(buffer_threshold)
        self.codec = "MDC"
        self.timer_action = {
            1: [self.playback_logic, self.request_logic]
        }
        self.manifest = manifest

        self.critical_chunk_id_in_time_dimension = []
        self.request_threshold = request_threshold
        self.pass_list = []

    def add_app_task_for_video_chunk(self, video_chunk: VideoChunk, app_transport_task: APPTransportTask):
        chunk_id_in_time_dimension = video_chunk.chunk_id_in_time_dimension
        self.request_manager.add_hard_ongoing_task(video_chunk.id, app_transport_task.id,
                                                   chunk_id_in_time_dimension)
        self.critical_chunk_id_in_time_dimension.append(chunk_id_in_time_dimension)
        self.trigger_event(
            ControlEvent(self.get_name(), "TransportActor_0", app_transport_task)
        )

    def evaluate_completeness(self, chunk_list: list[VideoChunkMDC],
                              chunk_id_to_progress_for_chunk_id_in_time_dimension: dict) -> float:
        # given a list of chunks, calculate how many data are received for the chunk id in time dimension
        quality_level = chunk_list[0].quality_level
        # assert that all chunks have the same quality level
        assert all(chunk.quality_level == quality_level for chunk in chunk_list)
        # group by stream id
        stream_id_to_chunks = {}
        for chunk in chunk_list:
            if chunk.stream_id not in stream_id_to_chunks:
                stream_id_to_chunks[chunk.stream_id] = []
            stream_id_to_chunks[chunk.stream_id].append(chunk)

        # for each stream, calculate the completeness
        stream_id_to_completeness = {}
        for stream_id in stream_id_to_chunks:
            chunks = stream_id_to_chunks[stream_id]
            stream_id_to_completeness[stream_id] = 0

            # assume that the list only contains partial chunks or only one full chunk, no mixed
            # assume that byte range of partial chunks do not overlap
            def contain_full_chunk(chunks):
                return any(type(chunk) is not VideoPartialChunk for chunk in chunks)

            match contain_full_chunk(chunks):
                case True:
                    stream_id_to_completeness[stream_id] = 1 * chunk_id_to_progress_for_chunk_id_in_time_dimension[
                        chunks[0].id]
                case False:
                    # add the range of the partial chunks to get the total size, weighted by their progress
                    corresponding_full_chunk = chunks[0].corresponding_chunk
                    total_size = corresponding_full_chunk.size_in_byte
                    total_progress = 0
                    for chunk in chunks:
                        total_progress += chunk_id_to_progress_for_chunk_id_in_time_dimension[
                                              chunk.id] * chunk.partial_chunk_size / total_size
                    stream_id_to_completeness[stream_id] = total_progress
                    assert 0 <= stream_id_to_completeness[stream_id] <= 1.01  # allow some numerical error
                    if stream_id_to_completeness[stream_id] > 1:
                        stream_id_to_completeness[stream_id] = 1

        # calculate the total completeness and return
        supposed_number_of_streams = quality_level + 2
        total_completeness = 0
        for stream_id in range(supposed_number_of_streams):
            if stream_id not in stream_id_to_completeness:
                continue
            total_completeness += stream_id_to_completeness[stream_id]
        normalized_total_completeness = total_completeness / supposed_number_of_streams
        if normalized_total_completeness == 0.2:
            pass
        return normalized_total_completeness

    def evaluate_completeness_for_chunk_id_in_time_dimension(self, current_playing_chunk_id_in_time_dimension) -> dict:
        quality_to_list_of_chunks, chunk_id_to_progress_for_chunk_id_in_time_dimension = self.buffer_manager.return_quality_to_list_of_chunks_in_buffer_for_chunk_id_in_time_dimension(
            current_playing_chunk_id_in_time_dimension, unfinished=True)  # unfinished chunks are also considered
        if quality_to_list_of_chunks == {}:
            return {}
        assert len(quality_to_list_of_chunks.keys()) == 1  # we assume that we only have requests for one quality level
        key = list(quality_to_list_of_chunks.keys())[0]
        chunks = quality_to_list_of_chunks[key]

        result = self.evaluate_completeness(chunks, chunk_id_to_progress_for_chunk_id_in_time_dimension)
        return {
            key: result
        }

    def decide_playable(self) -> dict:
        quality_to_list_of_chunks, chunk_id_to_progress_for_chunk_id_in_time_dimension = self.buffer_manager.return_quality_to_list_of_chunks_in_buffer_for_chunk_id_in_time_dimension(
            self.current_playing_chunk_id_in_time_dimension, unfinished=True)  # unfinished chunks are also considered
        if quality_to_list_of_chunks == {}:
            return {}
        assert len(quality_to_list_of_chunks.keys()) == 1  # we assume that we only have requests for one quality level
        key = list(quality_to_list_of_chunks.keys())[0]
        chunks = quality_to_list_of_chunks[key]

        result = self.evaluate_completeness(chunks, chunk_id_to_progress_for_chunk_id_in_time_dimension)
        if result < self.request_threshold:
            result = 0
        return {
            key: result
        }

    def log_transmission_done(self, chunk: VideoChunk):
        if isinstance(chunk, VideoPartialChunk):
            self.log(
                str(
                    "chunk_id_in_time_dimension: " + str(
                        chunk.chunk_id_in_time_dimension) + ",chunk_size: " + str(
                        self.buffer_manager.get_received_chunk_data_size_for_chunk_id_in_time_dimension(
                            chunk.chunk_id_in_time_dimension))
                )
                , "TRANSMISSION_DONE"
            )
        else:
            self.log(
                str(
                    "chunk_id_in_time_dimension: " + str(chunk.chunk_id_in_time_dimension) + ",chunk_size: " + str(
                        self.buffer_manager.get_received_chunk_data_size_for_chunk_id_in_time_dimension(
                            chunk.chunk_id_in_time_dimension))
                )
                , "TRANSMISSION_DONE"
            )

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
                chunk_progress = self.evaluate_completeness_for_chunk_id_in_time_dimension(
                    chunk.chunk_id_in_time_dimension)
                key = list(chunk_progress.keys())[0]
                value = chunk_progress[key]
                if value >= self.request_threshold or chunk.chunk_id_in_time_dimension in self.pass_list:
                    self.request_manager.to_soft_task(task.app_task.id)
                if task.progress == 1:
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

    def get_bitrate(self):
        # assume we have
        # "current_quality_level": self.current_quality_level,
        # "quality_to_playable_dict": self.quality_to_playable_dict
        # codec specific

        current_quality_level = self.current_quality_level
        quality_to_playable_dict = self.quality_to_playable_dict
        current_chunk_id_in_time_dimension = self.current_playing_chunk_id_in_time_dimension
        bitrate_for_chunk_id_in_time_dimension_for_quality_level = self.manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
            current_chunk_id_in_time_dimension, current_quality_level)
        # times the value of playable_dict
        assert current_quality_level in quality_to_playable_dict
        # only one key
        assert len(quality_to_playable_dict.keys()) == 1
        key = list(quality_to_playable_dict.keys())[0]
        value = quality_to_playable_dict[key]
        return bitrate_for_chunk_id_in_time_dimension_for_quality_level * value
