from Runtime.Actors.AppActors.VideoChunk import VideoChunkSVC, VideoPartialChunk, VideoChunk
from Runtime.Actors.AppActors.VideoManifest import ManifestSVC
from Runtime.Actors.AppActors.VideoPlayer import VideoPlayer

class VideoPlayerSVC(VideoPlayer):
    def __init__(self, manifest: ManifestSVC, buffer_threshold):
        super().__init__(buffer_threshold)
        self.codec = "SVC"
        self.manifest = manifest

        # used for retransmission
        self.previous_best_path_id = -1

    def log_transmission_done(self, chunk: VideoChunk):
        if isinstance(chunk, VideoPartialChunk):
            video_chunk = chunk.corresponding_chunk
            chunk_id = video_chunk.id
            self.log(
                str(
                    "chunk_id_in_time_dimension: " + str(
                        chunk.chunk_id_in_time_dimension) + ",chunk_size: " + str(self.buffer_manager.get_received_chunk_data_size_for_chunk_id_in_time_dimension(chunk.chunk_id_in_time_dimension))
                )
                , "TRANSMISSION_DONE"
            )
        else:
            self.log(
                str(
                    "chunk_id_in_time_dimension: " + str(chunk.chunk_id_in_time_dimension) + ",chunk_size: " + str(self.buffer_manager.get_received_chunk_data_size_for_chunk_id_in_time_dimension(chunk.chunk_id_in_time_dimension))
                )
                , "TRANSMISSION_DONE"
            )

    def decide_playable(self) -> dict:
        # check whether playable for each quality level

        quality_to_list_of_chunks = self.buffer_manager.return_quality_to_list_of_chunks_in_buffer_for_chunk_id_in_time_dimension(
            self.current_playing_chunk_id_in_time_dimension, unfinished=False)

        quality_level_to_playable = {}

        dependency_broken = False  # dependency of different layers
        items = sorted(quality_to_list_of_chunks.items(), key=lambda x: x[0])
        if 0 not in quality_to_list_of_chunks:
            # no critical chunk
            return {0: 0}
        for quality_level, chunks in items:
            if dependency_broken:
                quality_level_to_playable[quality_level] = 0
                continue

            # whether it contains full chunk
            for chunk in chunks:
                if type(chunk) is not VideoPartialChunk:
                    quality_level_to_playable[quality_level] = 1
                    break

            if quality_level in quality_level_to_playable:
                # the level is already playable, no need to further check
                continue
            else:
                # it is a list of partial chunks
                # try to see whether it can be combined into a full chunk
                quality_level_to_playable[quality_level] = VideoPartialChunk.whether_complete(chunks)
                dependency_broken = not quality_level_to_playable[quality_level]

        return quality_level_to_playable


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
        assert quality_to_playable_dict[current_quality_level] == 1
        return bitrate_for_chunk_id_in_time_dimension_for_quality_level
