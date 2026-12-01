from Runtime.Actors.AppActors.ByteRange import InclusiveByteRange


class VideoChunk:
    uuid = 0
    uuid_to_instance = {
    }

    def __init__(self, chunk_id_time_dimension, size_in_byte, quality_level):
        self.chunk_id_in_time_dimension = chunk_id_time_dimension
        self.size_in_byte = size_in_byte
        self.quality_level = quality_level
        self.partial_chunk = False

        self.id = VideoChunk.uuid
        VideoChunk.uuid += 1
        VideoChunk.uuid_to_instance[self.id] = self
        self.partial_chunk_id_list = []  # used

    def is_critical(self):
        return False

    @staticmethod
    def get_byte_range_by_chunk_id(chunk_id):
        return VideoChunk.uuid_to_instance[chunk_id].byte_range

    @staticmethod
    def get_size_in_byte_by_chunk_id(chunk_id):
        return VideoChunk.uuid_to_instance[chunk_id].size_in_byte

    def split_into_partial_chunks(self, ratio_list: list[int]):
        # based on the ratio of throughput, split the chunk into partial chunks
        # return a list of VideoChunkAVC
        total_throughput = sum(ratio_list)
        total_size = self.size_in_byte
        partial_chunk_size_list = [int(throughput / total_throughput * total_size) for throughput in ratio_list]
        partial_chunk_size_list[-1] = total_size - sum(partial_chunk_size_list[:-1])
        # if partial size is smaller  than 128 bytes, then just add to the previous partial chunk
        for i in range(len(partial_chunk_size_list), 0, -1):
            if partial_chunk_size_list[i - 1] < 128:
                partial_chunk_size_list[i - 2] += partial_chunk_size_list[i - 1]
                partial_chunk_size_list[i - 1] = 0
        # the last partial chunk may have a different size
        partial_chunk_list = []
        path_list = []
        starting_byte = 0
        for i, partial_chunk_size in enumerate(partial_chunk_size_list):
            if partial_chunk_size == 0:
                continue
            # get the range of the partial chunk
            chunk_range = (starting_byte, starting_byte + partial_chunk_size)
            partial_chunk = VideoPartialChunk(self, chunk_range)
            partial_chunk_list.append(partial_chunk)
            starting_byte += partial_chunk_size
            path_list.append(i)

        self.partial_chunk_id_list = [chunk.id for chunk in partial_chunk_list]
        return partial_chunk_list, path_list

    def __str__(self):
        return f"VideoChunk(chunk_id_in_time_dimension={self.chunk_id_in_time_dimension}, size_in_byte={self.size_in_byte}, quality_level={self.quality_level})"

    @classmethod
    def get_id_in_time_dimension_difference(cls, hard_ongoing_chunk_id, current_playing_chunk_id_in_time_dimension):
        chunk = cls.uuid_to_instance[hard_ongoing_chunk_id]
        chunk_id_in_time_dimension = chunk.chunk_id_in_time_dimension
        time_budget = chunk_id_in_time_dimension - current_playing_chunk_id_in_time_dimension
        # assert time_budget >= 0 # TODO FIX this
        return time_budget

    @classmethod
    def get_id_time_dimension(cls, chunk_id):
        return cls.uuid_to_instance[chunk_id].chunk_id_in_time_dimension




class VideoChunkSVC(VideoChunk):
    def __init__(self, chunk_id_in_time_dimension, size_in_byte, quality_level=0):
        super().__init__(chunk_id_in_time_dimension, size_in_byte, quality_level)

    def __str__(self):
        return f"VideoChunkSVC(chunk_id={self.chunk_id_in_time_dimension}, size_in_byte={self.size_in_byte}, quality_level={self.quality_level})"

    def __repr__(self):
        return str(self)

    def is_critical(self):
        return True if self.quality_level == 0 else False


class VideoChunkAVC(VideoChunk):
    def __init__(self, chunk_id_in_time_dimension, size_in_byte, quality_level=0):
        super().__init__(chunk_id_in_time_dimension, size_in_byte, quality_level)

    def __str__(self):
        return f"VideoChunkAVC(chunk_id={self.chunk_id_in_time_dimension}, size_in_byte={self.size_in_byte}), quality_level={self.quality_level}"

    def __repr__(self):
        return str(self)

    def is_critical(self):
        return True


class VideoPartialChunk(VideoChunk):
    def __init__(self, video_chunk: VideoChunk, chunk_range: tuple):
        super().__init__(video_chunk.chunk_id_in_time_dimension, video_chunk.size_in_byte, video_chunk.quality_level)
        self.partial_chunk_range = chunk_range
        self.partial_chunk_size = chunk_range[1] - chunk_range[0]
        self.corresponding_chunk_id_in_time_dimension = video_chunk.chunk_id_in_time_dimension
        self.corresponding_chunk_id = video_chunk.id
        self.partial_chunk = True
        self.corresponding_chunk = video_chunk

    def __str__(self):
        return (f"VideoPartialChunk(chunk_id_in_time_dimension={self.chunk_id_in_time_dimension}, "
                f"size_in_byte={self.size_in_byte}, "
                f"quality_level={self.quality_level}, "
                f"partial_chunk_range={self.partial_chunk_range})")

    def getr_size_in_byte(self):
        return self.partial_chunk_size

    @staticmethod
    def whether_complete(chunk_list: list["VideoPartialChunk"]):
        # assume the list has no full chunk
        # assume those partial chunks have the same corresponding chunk id
        # assume the list does not contain duplicate partial chunks
        # a list of partial chunks that have the same corresponding chunk id
        assert len(list(set([chunk.corresponding_chunk_id for chunk in chunk_list]))) == 1
        full_chunk = chunk_list[0].corresponding_chunk
        chunk_range = (0, full_chunk.size_in_byte)
        partial_chunk_range_list = [chunk.partial_chunk_range for chunk in chunk_list]
        partial_chunk_range_list.sort(key=lambda x: x[0])
        # check whether the list of partial chunks can cover the full chunk
        # if the partial chunks are continuous, then they can cover the full chunk
        # otherwise, they cannot cover the full chunk
        # if the partial chunks are continuous, then the range of the partial chunks should be continuous
        # if the partial chunks are continuous, then the range of the partial chunks should be the same as the full chunk
        if partial_chunk_range_list[0][0] != 0:
            return False
        for i in range(1, len(partial_chunk_range_list)):
            # the start of the next partial chunk <= the end of the previous partial chunk
            if partial_chunk_range_list[i][0] > partial_chunk_range_list[i - 1][1]:
                return False
        if partial_chunk_range_list[-1][1] != full_chunk.size_in_byte:
            return False

        return True

    def is_critical(self):
        return self.corresponding_chunk.is_critical()


class VideoChunkMDC(VideoChunk):
    def __init__(self, chunk_id_in_time_dimension, size_in_byte, quality_level=0, stream_id=0):
        super().__init__(chunk_id_in_time_dimension, size_in_byte, quality_level)
        self.stream_id = stream_id

    def split_into_partial_chunks(self, ratio_list: list[int]):
        # call the split_into_partial_chunks method of the parent class
        partial_chunk_list, path_list = super().split_into_partial_chunks(ratio_list)
        for chunk in partial_chunk_list:
            chunk.stream_id = self.stream_id
        return partial_chunk_list, path_list

    def is_critical(self):
        return False

    def __str__(self):
        return f"VideoChunkMDC(chunk_id_in_time_dimension={self.chunk_id_in_time_dimension}, size_in_byte={self.size_in_byte}, quality_level={self.quality_level}, stream_id={self.stream_id})"

    def __repr__(self):
        return str(self)
