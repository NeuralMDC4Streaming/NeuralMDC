from enum import Enum


class VideoPlayerPlaybackState(Enum):
    IDLE = 1  # No video loaded
    NOT_IDLE = 2  # Video loaded
    NOT_IDLE_PLAYING = 3  # Video is playing
    NOT_IDLE_BUFFERING = 4  # Video is buffering
    NOT_IDLE_DONE = 4  # Video is done playing


    def __str__(self):
        return self.name

    def __repr__(self):
        return self.name


class PathSelectionPolicy(Enum):
    OffloadToTransportLayer = 1
    SEQUENTIAL = 2
    PARALLEL = 3
    BEST_PATH = 4
    FIRST_PATH = 5

    def __str__(self):
        return self.name

    def __repr__(self):
        return self.name

    def to_string(self):
        match self:
            case PathSelectionPolicy.OffloadToTransportLayer:
                return "OffloadToTransportLayer"
            case PathSelectionPolicy.SEQUENTIAL:
                return "SEQUENTIAL"
            case PathSelectionPolicy.PARALLEL:
                return "PARALLEL"
            case PathSelectionPolicy.BEST_PATH:
                return "BEST_PATH"
            case PathSelectionPolicy.FIRST_PATH:
                return "FIRST_PATH"

    @staticmethod
    def from_string(policy: str):
        match policy:
            case "OffloadToTransportLayer":
                return PathSelectionPolicy.OffloadToTransportLayer
            case "SEQUENTIAL":
                return PathSelectionPolicy.SEQUENTIAL
            case "PARALLEL":
                return PathSelectionPolicy.PARALLEL
            case "BEST_PATH":
                return PathSelectionPolicy.BEST_PATH
            case "FIRST_PATH":
                return PathSelectionPolicy.FIRST_PATH


class ABRPolicy(Enum):
    BufferBased = 1
    MPC = 2

    def __str__(self):
        return self.name

    def __repr__(self):
        return self.name


class VideoPlayerNetworkingState(Enum):
    IDLE = 1
    NOT_IDLE_REQUESTING = 2
    NOT_IDLE_WAITING = 3

    def __str__(self):
        return self.name

    def __repr__(self):
        return self.name
