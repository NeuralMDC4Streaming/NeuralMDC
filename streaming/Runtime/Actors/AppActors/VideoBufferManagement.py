from functools import total_ordering

from Runtime.Actors.AppActors.VideoChunk import VideoChunk


class BufferManager:
    def __init__(self):
        self.chunk_buffer = {
            # chunk_id_in_time_dimension -> quality_level -> list[Chunk]
        }
        self.chunk_id_to_progress: dict[int, int] = {
            # chunk_id -> progress
        }


    def get_received_chunk_data_size_for_chunk_id_in_time_dimension(self, chunk_id_in_time_dimension):
        quality_to_list_of_chunks = self.chunk_buffer.get(chunk_id_in_time_dimension, {})
        total_size = 0
        for quality in quality_to_list_of_chunks:
            for chunk in quality_to_list_of_chunks[quality]:
                size = chunk.size_in_byte
                progress = self.chunk_id_to_progress[chunk.id]
                total_size += size * progress
        return total_size


    def exist_chunk_with_chunk_id_in_time_dimension(self, chunk_id_in_time_dimension):
        # check whether the video player has received some chunks with the given chunk_id_in_time_dimension
        return chunk_id_in_time_dimension in self.chunk_buffer

    def get_chunk_progress(self, chunk_id):
        return self.chunk_id_to_progress.get(chunk_id, 0)

    def __contains__(self, item: VideoChunk):
        temp_chunk_id = item.chunk_id_in_time_dimension
        temp_quality_level = item.quality_level
        if temp_chunk_id in self.chunk_buffer:
            if temp_quality_level in self.chunk_buffer[temp_chunk_id]:
                return True
        return False

    def update_chunk(self, chunk: VideoChunk, progress):
        self.chunk_buffer.setdefault(chunk.chunk_id_in_time_dimension, {}).setdefault(chunk.quality_level, [])
        # ensure that the list does not contain duplicated chunks
        if chunk not in self.chunk_buffer[chunk.chunk_id_in_time_dimension][chunk.quality_level]:
            self.chunk_buffer[chunk.chunk_id_in_time_dimension][chunk.quality_level].append(chunk)
        self.chunk_id_to_progress[chunk.id] = progress

    def return_quality_to_list_of_chunks_in_buffer_for_chunk_id_in_time_dimension(self, chunk_id_in_time_dimension,
                                                                                  unfinished=False):
        # given the chunk id, return all the chunks
        match unfinished:
            case False:
                if chunk_id_in_time_dimension not in self.chunk_buffer:
                    return {}
                # filter out the unfinished chunks
                chunks = {
                    # quality_level -> list[Chunk]
                }
                for quality_to_chunk in self.chunk_buffer[chunk_id_in_time_dimension]:
                    for chunk in self.chunk_buffer[chunk_id_in_time_dimension][quality_to_chunk]:
                        if self.chunk_id_to_progress[chunk.id] == 1:
                            chunks.setdefault(chunk.quality_level, []).append(chunk)
                return chunks
            case True:
                if chunk_id_in_time_dimension not in self.chunk_buffer:
                    return {}, {}
                chunk_id_to_progress_for_chunk_id_in_time_dimension = {}
                for quality in self.chunk_buffer[chunk_id_in_time_dimension]:
                    chunk_list = self.chunk_buffer[chunk_id_in_time_dimension][quality]
                    for chunk in chunk_list:
                        chunk_id_to_progress_for_chunk_id_in_time_dimension[chunk.id] = self.chunk_id_to_progress[
                            chunk.id]
                return self.chunk_buffer[
                    chunk_id_in_time_dimension], chunk_id_to_progress_for_chunk_id_in_time_dimension

    def largest_chunk_id(self):
        return max(self.chunk_buffer.keys(), default=-1)
