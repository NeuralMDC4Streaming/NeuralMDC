import ast
import csv
import os

from Runtime.Actors.AppActors.VideoManifest import ManifestSVC, ManifestMDC, ManifestAVC


def read_config_file(logs_dir, folder):
    # read config.yaml in the folder
    config_file_path = os.path.join(logs_dir, folder, "config.yaml")
    import yaml
    with open(config_file_path, "r") as config_file:
        config = yaml.load(config_file, Loader=yaml.FullLoader)
    return config


def get_chunk_size(quality, chunk_id_in_time_dimension, chunk_second, codec):
    match codec:
        case "shvc":
            manifest = ManifestSVC()
            chunk_size = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                chunk_id_in_time_dimension, quality) * chunk_second
        case "mdc":
            manifest = ManifestMDC()
            chunk_size = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                chunk_id_in_time_dimension, quality) * chunk_second
        case _:
            raise ValueError("Unknown codec")
    return chunk_size


def get_video_length_in_time_dimension(codec, chunk_second):
    match codec:
        case "shvc":
            manifest = ManifestSVC(chunk_second, svc_codec="shvc")
            return manifest.get_n_chunks_in_time_dimension()
        case "mdc":
            manifest = ManifestMDC(chunk_second)
            return manifest.get_n_chunks_in_time_dimension()
        case "h265":
            manifest = ManifestAVC(chunk_second)
            return manifest.get_n_chunks_in_time_dimension()
        case "swift":
            manifest = ManifestSVC(chunk_second, "swift")
            return manifest.get_n_chunks_in_time_dimension()
        # extend if needed
        case _:
            print("unknown codec")


def get_request_history(content, folder, logs_dir):
    request_history_file_path = os.path.join(logs_dir, folder, "REQUEST.csv")
    with open(request_history_file_path, "r") as request_history_file:
        lines = request_history_file.readlines()
    request_history = [line.split("|") for line in lines]
    for entry in request_history:
        # example: 0.01|VideoPlayerSVC|0|REQUEST|{'chunk_id_in_time_dimension': 0, 'quality_level': 0}
        time = entry[0]
        playback_quality = entry[-1]
        # extract the dictionary
        playback_quality_dict = ast.literal_eval(playback_quality)
        chunk_id_in_time_dimension = playback_quality_dict["chunk_id_in_time_dimension"]
        quality_level = playback_quality_dict["quality_level"]
        content[chunk_id_in_time_dimension]['requested_quality'] = quality_level
        # get the requested chunk size
        # content[chunk_id_in_time_dimension]['requested_chunk_size'] = get_chunk_size( content[chunk_id_in_time_dimension]['requested_quality'], chunk_id_in_time_dimension, chunk_second, codec)
        content[chunk_id_in_time_dimension]['request_time'] = time


def output_chunk_level_analysis(content, folder, logs_dir):
    chunk_level_analysis_file_path = os.path.join(logs_dir, folder, "chunk_level_analysis.csv")
    with open(chunk_level_analysis_file_path, "w", newline='') as csvfile:
        # get the key for the dictionary
        assert len(content) > 0
        keys = content[0].keys()
        fieldnames = ["chunk_id_in_time_dimension"] + list(keys)
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        for chunk_id_in_time_dimension, features in content.items():
            row = {
                "chunk_id_in_time_dimension": chunk_id_in_time_dimension
            }
            row.update(features)
            writer.writerow(row)


def get_buffering_for_each_chunk(content, folder, logs_dir):
    ms_per_step = 10
    file_name = os.path.join(logs_dir, folder, "BUFFERING.csv")
    result = {}
    if os.path.exists(file_name):
        with open(file_name, "r") as file:
            lines = file.readlines()
        for line in lines:
            parts = line.split("|")
            chunk_id_in_time_dimension = int(parts[-1].split(":")[-1])
            if chunk_id_in_time_dimension not in result:
                result[chunk_id_in_time_dimension] = 0
            result[chunk_id_in_time_dimension] += ms_per_step / 1000

    for chunk_id_in_time_dimension in content:
        if chunk_id_in_time_dimension not in result:
            content[chunk_id_in_time_dimension]['buffering_time'] = 0
        else:
            content[chunk_id_in_time_dimension]['buffering_time'] = result[chunk_id_in_time_dimension]


def get_buffer_size_at_playing_time(buffer_size, content):
    for chunk_id_in_time_dimension in content:
        start_time = content[chunk_id_in_time_dimension]['start_playing_time']
        buffer_size_at_start_time = buffer_size[start_time]
        content[chunk_id_in_time_dimension]['buffer_size_at_start_time'] = buffer_size_at_start_time


def get_buffer_size_history(folder, logs_dir):
    buffer_size_file_path = os.path.join(logs_dir, folder, "BUFFER_SIZE.csv")
    with open(buffer_size_file_path, "r") as buffer_size_file:
        lines = buffer_size_file.readlines()
    buffer_size = {
        # time -> buffer size
    }
    for line in lines:
        # 0.08|VideoPlayerMDC|0|BUFFER_SIZE|buffer_size: 0
        time = float(line.split("|")[0])
        size = int(line.split("|")[-1].split(":")[-1])
        buffer_size[time] = size
    return buffer_size


def get_start_time(content, folder, logs_dir):
    start_playing_file_path = os.path.join(logs_dir, folder, "START_PLAYING.csv")
    with open(start_playing_file_path, "r") as start_playing_file:
        lines = start_playing_file.readlines()
    for line in lines:
        # example line: 0.08|VideoPlayerMDC|0|START_PLAYING|chunk_id_in_time_dimension: 0
        start_time = float(line.split("|")[0])
        chunk_id_in_time_dimension = int(line.split("|")[-1].split(":")[-1])
        content[chunk_id_in_time_dimension]['start_playing_time'] = start_time


def get_transmission_done_time(content, folder, logs_dir):
    transmission_done_file_path = os.path.join(logs_dir, folder, "TRANSMISSION_DONE.csv")
    with open(transmission_done_file_path, "r") as transmission_done_file:
        lines = transmission_done_file.readlines()
    result = {
        # chunk_id_in_time_dimension -> [size_in_byte, arrival_time]
    }
    for line in lines:
        # 0.07|VideoPlayerMDC|0|TRANSMISSION_DONE|chunk_id_in_time_dimension: 0,chunk_size: 67376
        parts = line.split("|")
        chunk_id_in_time_dimension = int(parts[-1].split(",")[0].split(":")[1])
        size_in_byte = float(parts[-1].split(",")[1].split(":")[1])
        arrival_time = float(parts[0])
        if chunk_id_in_time_dimension not in result:
            result[chunk_id_in_time_dimension] = [0, 0]
        result[chunk_id_in_time_dimension][0] += size_in_byte
        current_arrival_time = result[chunk_id_in_time_dimension][1]
        if arrival_time > current_arrival_time:
            result[chunk_id_in_time_dimension][1] = arrival_time
    # put the result into the content with size in byte and arrival time
    for chunk_id_in_time_dimension in result:
        # content[chunk_id_in_time_dimension]['size_in_byte'] = result[chunk_id_in_time_dimension][0]
        # content[chunk_id_in_time_dimension]['playable_time'] = result[chunk_id_in_time_dimension][1]
        pass


def get_playback_quality(content, folder, logs_dir):
    playing_file_path = os.path.join(logs_dir, folder, "PLAYING.csv")
    configuration = read_config_file(logs_dir, folder)
    codec = configuration['codec']
    ms_per_step = configuration['ms_per_step']
    with open(playing_file_path, "r") as playing_file:
        lines = playing_file.readlines()

    match codec:
        case "shvc":
            manifest = ManifestSVC()
        case "mdc":
            manifest = ManifestMDC()
        case "h265":
            manifest = ManifestAVC()
        case "swift":
            manifest = ManifestSVC(svc_codec="swift")
        # extend if needed
        case _:
            raise ValueError("Unknown codec")

    for line in lines:
        time = float(line.split("|")[0])
        playback_quality = line.split("|")[-1]
        # extract the dictionary
        playback_quality_dict = ast.literal_eval(playback_quality)
        chunk_id_in_time_dimension = playback_quality_dict["chunk_id_in_time_dimension"]
        quality_level = playback_quality_dict["current_quality_level"]
        content[chunk_id_in_time_dimension]['playback_quality'] = quality_level
        # get the bitrate
        match codec:
            case "shvc":
                bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, quality_level) * ms_per_step / 1000
            case "mdc":
                bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, quality_level)
                progress = playback_quality_dict['quality_to_playable_dict'][quality_level]
                bitrate = bitrate * progress / 1000 * ms_per_step
            case "h265":
                bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, quality_level) * ms_per_step / 1000
                bitrate = bitrate / 1000 * ms_per_step
            # extend if needed
            case "swift":
                bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, quality_level) * ms_per_step / 1000
            case _:
                raise ValueError("Unknown codec")
        if "playback_bitrate" not in content[chunk_id_in_time_dimension]:
            content[chunk_id_in_time_dimension]['playback_bitrate'] = 0
        content[chunk_id_in_time_dimension]['playback_bitrate'] += bitrate
