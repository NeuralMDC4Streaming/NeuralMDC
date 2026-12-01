from Runtime.Actors.AppActors.VideoChunk import VideoChunkAVC, VideoPartialChunk, VideoChunk
from Runtime.Actors.AppActors.VideoManifest import ManifestAVC
from Runtime.Actors.AppActors.VideoPlayer import VideoPlayer
from Runtime.Event.TransportTask import APPTransportTask
from Runtime.Event.Task import Task


class VideoPlayerAVC(VideoPlayer):
    def __init__(self, manifest: ManifestAVC, buffer_threshold=30):
        super().__init__(buffer_threshold)
        self.manifest = manifest
        self.timer_action = {
            1: [self.playback_logic, self.request_logic, self.retransmission_logic]
        }

    def decide_quality_level(self, quality_to_list_of_chunks):
        self.current_quality_level = -1
        for quality_level, chunks in quality_to_list_of_chunks.items():
            if len(chunks) > 0 and quality_level >= self.current_quality_level:
                self.current_quality_level = quality_level
                break

    def decide_playable(self) -> dict:
        # check whether playable for each quality level
        quality_to_list_of_chunks = self.buffer_manager.return_quality_to_list_of_chunks_in_buffer_for_chunk_id_in_time_dimension(
            self.current_playing_chunk_id_in_time_dimension, unfinished=False)
        quality_level_to_playable = {}
        items = sorted(quality_to_list_of_chunks.items(), key=lambda x: x[0])
        for quality_level, chunks in items:
            # whether it contains full chunk
            for chunk in chunks:
                if type(chunk) is not VideoPartialChunk:
                    quality_level_to_playable[quality_level] = 1
                    break

            if quality_level in quality_level_to_playable:
                # the level is already playable, no need to further check
                continue

            # it is a list of partial chunks
            # try to see whether it can be combined into a full chunk
            quality_level_to_playable[quality_level] = 1 if VideoPartialChunk.whether_complete(chunks) else 0
        return quality_level_to_playable

    def retransmission_logic(self):
        return
        current_time = self.get_time_in_ms()
        hard_tasks = self.request_manager.get_all_hard_app_task_id_list()
        for app_task_id in hard_tasks:
            app_task = Task.uuid_to_instance[app_task_id]
            if self.request_manager.is_soft_task(app_task_id):
                continue
            if current_time >= app_task.task_estimated_duration_in_ms:
                self.request_manager.do_not_care_about_task(app_task_id)
                corresponding_chunk: VideoChunk = self.request_manager.get_chunk_by_app_transport_task_id(app_task_id)
                if not corresponding_chunk.is_critical():
                    continue
                # get the current progress
                progress = self.buffer_manager.get_chunk_progress(corresponding_chunk.id)
                new_app_task = APPTransportTask(self.get_name(), int(corresponding_chunk.size_in_byte * (1 - progress)),
                                                start_time_in_ms=self.get_time_in_ms(), path_id=0,
                                                task_estimated_duration=app_task.task_estimated_duration_in_ms)
                self.log(
                    str({
                        "retransmission_chunk": str(corresponding_chunk),
                    }), "RETRANSMISSION"
                )
                self.add_app_task_for_video_chunk(corresponding_chunk, new_app_task)



    def log_transmission_done(self, chunk):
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
        # times the valuue of playable_dict
        assert current_quality_level in quality_to_playable_dict
        # only one key
        assert len(quality_to_playable_dict.keys()) == 1
        key = list(quality_to_playable_dict.keys())[0]
        value = quality_to_playable_dict[key]
        assert value == 1
        return bitrate_for_chunk_id_in_time_dimension_for_quality_level
