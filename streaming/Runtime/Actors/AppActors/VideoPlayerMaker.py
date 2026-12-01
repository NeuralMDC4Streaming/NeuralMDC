import sys

from Runtime.Actors.AppActors.VideoManifest import ManifestAVC, ManifestSVC, ManifestMDC
from Runtime.Actors.AppActors.VideoPlayerAVC import VideoPlayerAVC
from Runtime.Actors.AppActors.VideoPlayerMDC import VideoPlayerMDC
from Runtime.Actors.AppActors.VideoPlayerSVC import VideoPlayerSVC
from loguru import logger

# Remove the default logger
logger.remove()
# Add a new logger with the desired log level
logger.add(sys.stderr, level="INFO")


def video_player_maker(codec, path_scheduling_policy, chunk_second, mdc_request_threshold, buffer_threshold):
    match codec:
        case "h265":
            manifest = ManifestAVC(chunk_second=chunk_second)
            video_player = VideoPlayerAVC(manifest, buffer_threshold)
            video_player.path_scheduling_policy = path_scheduling_policy
            return video_player

        case "shvc":
            manifest = ManifestSVC(chunk_second=chunk_second, svc_codec="shvc")
            video_player = VideoPlayerSVC(manifest, buffer_threshold)
            video_player.path_scheduling_policy = path_scheduling_policy
            return video_player

        case "mdc":
            manifest = ManifestMDC(chunk_second=chunk_second)
            video_player = VideoPlayerMDC(manifest, mdc_request_threshold, buffer_threshold)
            video_player.path_scheduling_policy = path_scheduling_policy
            return video_player

        case "swift":
            manifest = ManifestSVC(chunk_second=chunk_second, svc_codec="swift")
            video_player = VideoPlayerSVC(manifest, buffer_threshold)
            video_player.path_scheduling_policy = path_scheduling_policy
            return video_player

    raise ValueError("Unknown codec")


if __name__ == "__main__":
    video_payer = video_player_maker("mdc", None, 1)
    # for i in video_payer.manifest.chunk_id_in_time_dimension_to_quality_to_list_of_chunks:
    #     for quality in video_payer.manifest.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[i]:
    #         for chunk in video_payer.manifest.chunk_id_in_time_dimension_to_quality_to_list_of_chunks[i][quality]:
    #             print(chunk)
    #     break
