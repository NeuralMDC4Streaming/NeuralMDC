import sys

from loguru import logger

# Remove the default logger
logger.remove()
# Add a new logger with the desired log level
logger.add(sys.stderr, level="INFO")

from Runtime.Actors.AppActors.VideoChunk import VideoChunkAVC, VideoChunkSVC, VideoChunk, VideoChunkMDC
from Data.DataPreparation import get_quality_to_chunk_id_in_time_dimension_to_size_in_byte_list


class Manifest:
    def __init__(self):
        self.codec = None
        self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list = {
            # quality_level -> list[chunk_size]
        }
        self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks = {
            # chunk_id_in_time_dimension -> quality_level -> list[Chunk]
        }
        self.chunk_length_in_second = 0
        self.total_chunks_in_time_dimension = 0
        self.video_length_in_second = 0
        self.chunk_length_in_ms = 0

    def get_n_chunks_in_time_dimension(self):
        return self.total_chunks_in_time_dimension

    def highest_quality(self):
        return max(self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list.keys())

    def get_chunk_list_for_chunk_id_in_time_dimension_and_quality_level(self, chunk_id_in_time_dimension,
                                                                        quality_level) -> list[VideoChunk]:
        # return all the chunks corresponding to the chunk_id_in_time_dimension and quality_level
        return self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[chunk_id_in_time_dimension][quality_level]


class ManifestAVC(Manifest):
    def __init__(self, chunk_second: int = 1):
        super().__init__()
        self.codec = "h265"
        self.quality_to_chunk_size_in_byte_list = get_quality_to_chunk_id_in_time_dimension_to_size_in_byte_list(
            self.codec, chunk_second
        )
        self.chunk_length_in_ms = chunk_second * 1000
        self.total_chunks_in_time_dimension = len(self.quality_to_chunk_size_in_byte_list[0])
        self.video_length_in_second = self.total_chunks_in_time_dimension * self.chunk_length_in_ms / 1000
        self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks = {}
        for quality_level, chunk_size_list in self.quality_to_chunk_size_in_byte_list.items():
            for time in chunk_size_list:
                chunk_size = chunk_size_list[time]
                if time not in self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks:
                    self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[time] = {}
                self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[time][quality_level] = [
                    VideoChunkAVC(time,
                                  chunk_size[0],
                                  quality_level)]
        self.total_chunks_in_time_dimension = len(self.quality_to_chunk_size_in_byte_list[0])

    def highest_quality(self):
        return max(self.quality_to_chunk_size_in_byte_list.keys())

    def get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(self, chunk_id_in_time_dimension, quality_level):
        return self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[chunk_id_in_time_dimension][quality_level][
            0].size_in_byte * 8 / self.chunk_length_in_ms * 1000


class ManifestSVC(Manifest):
    def __init__(self, chunk_second: int = 1, svc_codec ="shvc"):
        assert svc_codec in ["shvc", "swift"]
        super().__init__()
        self.chunk_length_in_ms = chunk_second * 1000
        self.codec = svc_codec
        self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list = get_quality_to_chunk_id_in_time_dimension_to_size_in_byte_list(
            codec=self.codec,
            chunk_second=chunk_second,
        )
        self.total_chunks_in_time_dimension = len(self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list[0].keys())
        self.video_length_in_second = self.total_chunks_in_time_dimension * self.chunk_length_in_ms / 1000

        self.total_chunks_in_time_dimension = len(
            self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list[0].keys())
        logger.debug(f"Total chunks in time dimension: {self.total_chunks_in_time_dimension}")

        # get all the SVC chunks required
        highest_quality = max(self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list.keys())
        layer_id_to_chunk_id_in_time_dimension_to_layer = {}
        chunk_id_in_time_dimension_to_layer_size_in_byte_list_for_highest_quality = \
            self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list[highest_quality]
        logger.debug(
            f"Chunk id in time dimension to layer size list for highest quality: {chunk_id_in_time_dimension_to_layer_size_in_byte_list_for_highest_quality}")

        for chunk_id_in_time_dimension, layer_size_list in chunk_id_in_time_dimension_to_layer_size_in_byte_list_for_highest_quality.items():
            for layer_id, layer_size in enumerate(layer_size_list):
                layer_id_to_chunk_id_in_time_dimension_to_layer.setdefault(layer_id, {})
                layer_id_to_chunk_id_in_time_dimension_to_layer[layer_id][chunk_id_in_time_dimension] = VideoChunkSVC(
                    chunk_id_in_time_dimension=chunk_id_in_time_dimension,
                    size_in_byte=layer_size,
                    quality_level=layer_id,
                )

        # set the chunk_id_in_time_dimension_to_quality_to_list_of_chunks
        for chunk_id_in_time_dimension in range(self.total_chunks_in_time_dimension):
            for quality_level in range(highest_quality + 1):
                if chunk_id_in_time_dimension not in self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks:
                    self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[chunk_id_in_time_dimension] = {}
                self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[chunk_id_in_time_dimension][
                    quality_level] = []
                for q in range(0, quality_level + 1):
                    self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[chunk_id_in_time_dimension][
                        quality_level].append(
                        layer_id_to_chunk_id_in_time_dimension_to_layer[q][chunk_id_in_time_dimension]
                    )

        logger.debug(
            self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks
        )

    def get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(self, chunk_id_in_time_dimension, quality_level):
        total_bitrate = 0
        corresponding_list = self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[chunk_id_in_time_dimension][
            quality_level]
        for chunk in corresponding_list:
            total_bitrate += chunk.size_in_byte * 8 / self.chunk_length_in_ms * 1000
        return total_bitrate


class ManifestMDC(Manifest):
    def __init__(self, chunk_second: int = 1):
        super().__init__()
        self.chunk_length_in_ms = chunk_second * 1000
        self.codec = "mdc"
        self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list = get_quality_to_chunk_id_in_time_dimension_to_size_in_byte_list(
            codec=self.codec,
            chunk_second=chunk_second,
        )
        self.total_chunks_in_time_dimension = len(self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list[0].keys())
        self.video_length_in_second = self.total_chunks_in_time_dimension * self.chunk_length_in_ms / 1000

        logger.debug(
            f"Quality to chunk id in time dimension to size in byte list: {self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list}")

        self.total_chunks_in_time_dimension = len(
            self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list[0].keys())

        logger.debug(
            f"Total chunks in time dimension: {self.total_chunks_in_time_dimension}"
        )

        # get all the MDC chunks required
        self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks = {}
        for chunk_id_in_time_dimension in range(self.total_chunks_in_time_dimension):
            self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[chunk_id_in_time_dimension] = {}
            for quality_level, chunk_id_in_time_dimension_to_size_in_byte_list in self.quality_to_chunk_id_in_time_dimension_to_size_in_byte_list.items():
                self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[chunk_id_in_time_dimension].setdefault(
                    quality_level, [])
                list_of_chunk_size = chunk_id_in_time_dimension_to_size_in_byte_list[chunk_id_in_time_dimension]
                stream_id = 0
                for chunk_size in list_of_chunk_size:
                    self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[chunk_id_in_time_dimension][
                        quality_level].append(
                        VideoChunkMDC(
                            chunk_id_in_time_dimension=chunk_id_in_time_dimension,
                            size_in_byte=chunk_size,
                            quality_level=quality_level,
                            stream_id=stream_id,
                        )
                    )
                    stream_id += 1

        logger.debug(
            f"Chunk id in time dimension to quality to list of chunks: {self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks}"
        )

    def get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(self, chunk_id_in_time_dimension, quality_level):
        number_of_streams = quality_level + 2
        return self.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[chunk_id_in_time_dimension][quality_level][
            0].size_in_byte * 8 / self.chunk_length_in_ms * 1000 * number_of_streams
