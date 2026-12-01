import os
import ast
from typing import Callable

from LogAnalysis import read_config_file, get_video_length_in_time_dimension, get_request_history, \
    output_chunk_level_analysis, get_buffering_for_each_chunk, get_buffer_size_at_playing_time, get_buffer_size_history, \
    get_start_time, get_transmission_done_time, get_playback_quality
from Runtime.Actors.AppActors.VideoManifest import ManifestMDC, ManifestSVC, ManifestAVC
from Runtime.TrafficManager import TrafficManager
from tabulate import tabulate

from generate_configurations import load_configuration_index, lookup_configuration

current_file_path = os.path.abspath(__file__)
logs_dir = os.path.join(os.path.dirname(current_file_path), "emulator_logs")


def filter_log(line, log_type):
    entries = line.split("|")
    log_type_in_line = entries[-2]
    return log_type == log_type_in_line


def get_log_type(line):
    entries = line.split("|")
    return entries[-2]


def get_log_type_from_lines(lines):
    result = []
    for line in lines:
        result.append(get_log_type(line))
    # remove duplicates
    result = list(set(result))
    # remove log_type
    result.remove("log_type")
    return result


def get_log_lines(lines, log_type):
    return [line for line in lines if filter_log(line, log_type)]


def preprocess_folders():
    # get the list of folders in the current directory
    folders = [f for f in os.listdir(logs_dir) if os.path.isdir(os.path.join(logs_dir, f))]
    for folder in folders:
        # read the log.csv in the folder
        preprocess_folder(folder)


def preprocess_folder(folder):
    log_file_path = os.path.join(logs_dir, folder, "log.csv")
    with open(log_file_path, "r") as log_file:
        lines = log_file.readlines()
    # get all the log types
    log_types = get_log_type_from_lines(lines)
    log_type_to_lines = {
        log_type: get_log_lines(lines, log_type)
        for log_type in log_types
    }
    # for each log type, output to the corresponding file named {log_type}.csv
    for log_type in log_types:
        log_file_path = os.path.join(logs_dir, folder, f"{log_type}.csv")
        with open(log_file_path, "w") as log_file:
            log_file.writelines(log_type_to_lines[log_type])


def count_log_lines(folder, log_type):
    log_file_path = os.path.join(logs_dir, folder, f"{log_type}.csv")
    # if file does not exist, return 0
    if not os.path.exists(log_file_path):
        return 0
    with open(log_file_path, "r") as log_file:
        lines = log_file.readlines()
    return len(lines)


def get_buffering_percentage(folder):
    buffer_count = count_log_lines(folder, 'BUFFERING')
    playing_count = count_log_lines(folder, 'PLAYING')
    buffering_percentage = buffer_count / (buffer_count + playing_count) * 100
    return buffering_percentage


def get_wasted_transmission_data(folder):
    # check if the folder has the WASTED_TRANSMISSION log
    wasted_transmission_count = count_log_lines(folder, 'WASTED_TRANSMISSION')
    if wasted_transmission_count == 0:
        return 0
    else:
        # read the WASTED_TRANSMISSION.csv
        wasted_transmission_file_path = os.path.join(logs_dir, folder, "WASTED_TRANSMISSION.csv")
        with open(wasted_transmission_file_path, "r") as wasted_transmission_file:
            lines = wasted_transmission_file.readlines()

        # for each line, extract size_in_byte=xxx
        # the line is like
        # 14.42|VideoPlayerSVC|0|WASTED_TRANSMISSION|{'chunk': 'VideoPartialChunk(chunk_id_in_time_dimension=13, size_in_byte=78997200, quality_level=7, partial_chunk_range=(0, 78997200))'}
        # first separate by ,
        # then get the one containing size_in_byte
        # then split by =
        # then get the second part
        total_bytes = 0
        for line in lines:
            parts = line.split(",")
            for part in parts:
                if "size_in_byte" in part:
                    size_in_byte = int(part.split("=")[1])
                    total_bytes += size_in_byte
        return total_bytes


def get_buffering_percentage_folders(folders):
    buffering_percentages = [get_buffering_percentage(folder) for folder in folders]
    return buffering_percentages


def analyze_playback_quality(folder, chunk_second):
    # get the PLAYING csv
    playing_file_path = os.path.join(logs_dir, folder, "PLAYING.csv")

    def extract_dict_from_line(line):
        # Split the line by '|'
        parts = line.split('|')

        # The dictionary is the last part
        dict_str = parts[-1]

        # Convert the string representation of the dictionary to an actual dictionary
        data_dict = ast.literal_eval(dict_str)

        return data_dict

    with open(playing_file_path, "r") as playing_file:
        lines = playing_file.readlines()

    # Extract the dictionary from each line
    data_dicts = [extract_dict_from_line(line) for line in lines]
    configuration = read_config_file(logs_dir, folder)
    codec = configuration['codec']
    match codec:
        case "shvc":
            manifest = ManifestSVC(chunk_second, "shvc")
            ms_per_step = configuration['ms_per_step']
            aggregate_bits = 0
            for data_dict in data_dicts:
                chunk_id_in_time_dimension = data_dict['chunk_id_in_time_dimension']
                # quality_to_playable_dict = data_dict['quality_to_playable_dict']
                current_playing_quality = data_dict['current_quality_level']
                bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, current_playing_quality)
                aggregate_bits += bitrate * ms_per_step / 1000
            total_time = manifest.video_length_in_second
            bitrate = aggregate_bits / total_time
            return bitrate
        case "swift":
            manifest = ManifestSVC(chunk_second, "swift")
            ms_per_step = configuration['ms_per_step']
            aggregate_bits = 0
            for data_dict in data_dicts:
                chunk_id_in_time_dimension = data_dict['chunk_id_in_time_dimension']
                # quality_to_playable_dict = data_dict['quality_to_playable_dict']
                current_playing_quality = data_dict['current_quality_level']
                bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, current_playing_quality)
                aggregate_bits += bitrate * ms_per_step / 1000
            total_time = manifest.video_length_in_second
            bitrate = aggregate_bits / total_time
            return bitrate
        case "mdc":
            manifest = ManifestMDC(chunk_second)
            ms_per_step = configuration['ms_per_step']
            aggregate_bits = 0
            # print(data_dicts)
            for data_dict in data_dicts:
                chunk_id_in_time_dimension = data_dict['chunk_id_in_time_dimension']
                quality_to_playable_dict = data_dict['quality_to_playable_dict']
                assert len(quality_to_playable_dict) == 1
                keys = quality_to_playable_dict.keys()
                quality = list(keys)[0]
                progress = quality_to_playable_dict[quality]
                bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, quality)
                aggregate_bits += bitrate * ms_per_step / 1000 * progress
            total_time = manifest.video_length_in_second
            bps = aggregate_bits / total_time
            return bps
        case "h265":
            manifest = ManifestAVC(chunk_second)
            ms_per_step = configuration['ms_per_step']
            aggregate_bits = 0
            for data_dict in data_dicts:
                chunk_id_in_time_dimension = data_dict['chunk_id_in_time_dimension']
                current_playing_quality = data_dict['current_quality_level']
                bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, current_playing_quality)
                aggregate_bits += bitrate * ms_per_step / 1000
            total_time = manifest.video_length_in_second
            bitrate = aggregate_bits / total_time
            return bitrate
        case _:
            print("unknown codec")


def get_total_time(folder):
    # get the PLAYING csv, see the last line
    playing_file_path = os.path.join(logs_dir, folder, "PLAYING.csv")
    with open(playing_file_path, "r") as playing_file:
        lines = playing_file.readlines()
    last_line = lines[-1]
    time = last_line.split("|")[0]
    return int(float(time))


def output_summary():
    folders = [f for f in os.listdir(logs_dir) if os.path.isdir(os.path.join(logs_dir, f))]

    results = []
    for folder in folders:
        config = read_config_file(logs_dir, folder)
        configuration_i = lookup_configuration(config)
        buffering_percentage = get_buffering_percentage(folder)
        wasted_data = get_wasted_transmission_data(folder)
        bps = analyze_playback_quality(folder, config["chunk_second"])
        total_time = get_total_time(folder)

        traffic_manager = TrafficManager(config["scaling_factor"], config["ms_per_step"], config["trace_id"])
        trace_id = config["trace_id"]
        throughput_in_mbps_list = traffic_manager.get_average_throughput_from_beginning_to_end(0, total_time)
        for i in range(len(throughput_in_mbps_list)):
            throughput_in_mbps_list[i] = round(throughput_in_mbps_list[i], 2)

        result = {
            "config": config,
            "trace_id": trace_id,
            "buffering_percentage": round(buffering_percentage, 2),
            "average_wasted_data_in_mb": round(wasted_data / 1e6 / total_time, 2),
            "bitrate_mbps": round(bps / 1e6, 2),
            "throughput_in_mbps": throughput_in_mbps_list
        }
        results.append(result)

        # read configurations.csv and add columns to the csv file
        # then add the result to the configuration_i row
        import csv
        with open('configurations.csv', mode='r') as infile:
            reader = csv.reader(infile)
            rows = [row for row in reader]
        with open('configurations.csv', mode='w') as outfile:
            writer = csv.writer(outfile)
            for i, row in enumerate(rows):
                if i == 0:
                    if "buffering_percentage" not in row:
                        row.append("buffering_percentage")
                        row.append("average_wasted_data_in_mb")
                        row.append("bitrate_mbps")
                        row.append("throughput_in_mbps")
                else:
                    if i == configuration_i + 1:
                        row.append(round(buffering_percentage, 2))
                        row.append(round(wasted_data / 1e6 / total_time, 2))
                        row.append(round(bps / 1e6, 2))
                        row.append(throughput_in_mbps_list)
                writer.writerow(row)

    results.sort(key=lambda x: (x["config"]["trace_id"], x["config"]["codec"], x["config"]["path_scheduling_policy"]))

    headers = ["trace_id", "Codec", "Path Scheduling Policy", "Chunk Second", "Buffer Threshold",
               "Buffering Percentage", "Bitrate (Mbps)",
               "Throughput (Mbps)", "Wasted Data (Mb)", "mdc_request_threshold"]
    table = [
        [
            result["trace_id"],
            result["config"]["codec"],
            result["config"]["path_scheduling_policy"],
            result['config']["chunk_second"],
            result['config']["buffer_threshold"],
            result["buffering_percentage"],
            result["bitrate_mbps"],
            result["throughput_in_mbps"],
            result["average_wasted_data_in_mb"],
            result['config']['mdc_request_threshold']
        ]
        for result in results
    ]

    print(tabulate(table, headers=headers, tablefmt="grid"))


def chunk_level_analysis(folder: str) -> None:
    """
    Analyzes the given folder at the chunk level.

    Args:
        folder (str): The folder to analyze.
    """
    print(f"Analyzing folder {folder}")
    files = os.listdir(os.path.join(logs_dir, folder))
    content = {
        # chunk_id_in_time_dimension -> feature name -> feature value
    }

    # get the configuration
    config = read_config_file(logs_dir, folder)
    codec = config['codec']
    chunk_second = config['chunk_second']

    length_in_time_dimension = get_video_length_in_time_dimension(codec, chunk_second)
    for chunk_id_in_time_dimension in range(length_in_time_dimension):
        content[chunk_id_in_time_dimension] = {
        }

    # get the request history
    get_request_history(content, folder, logs_dir)

    # get the transmission done history
    get_transmission_done_time(content, folder, logs_dir)
    # get the start playing time for each chunk
    get_start_time(content, folder, logs_dir)
    # get the buffer size for each time
    buffer_size = get_buffer_size_history(folder, logs_dir)
    # for each chunk, for its start time, get the corresponding buffer size
    get_buffer_size_at_playing_time(buffer_size, content)

    # get the buffering time for each chunk
    # if the chunk is not played, the result is {}
    get_buffering_for_each_chunk(content, folder, logs_dir)

    # for each chunk, get the corresponding bitrate
    match codec:
        case "shvc":
            manifest = ManifestSVC(chunk_second, "shvc")
            for chunk_id_in_time_dimension in range(length_in_time_dimension):
                requested_bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, content[chunk_id_in_time_dimension]['requested_quality'])
                content[chunk_id_in_time_dimension]['requested chunk size'] = requested_bitrate
        case "mdc":
            manifest = ManifestMDC(chunk_second)
            for chunk_id_in_time_dimension in range(length_in_time_dimension):
                requested_bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, content[chunk_id_in_time_dimension]['requested_quality'])
                content[chunk_id_in_time_dimension]['requested chunk size'] = requested_bitrate
        case "h265":
            manifest = ManifestAVC(chunk_second)
            for chunk_id_in_time_dimension in range(length_in_time_dimension):
                requested_bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, content[chunk_id_in_time_dimension]['requested_quality'])
                content[chunk_id_in_time_dimension]['requested chunk size'] = requested_bitrate
        case "swift":
            manifest = ManifestSVC(chunk_second, "swift")
            for chunk_id_in_time_dimension in range(length_in_time_dimension):
                requested_bitrate = manifest.get_bitrate_for_chunk_id_in_time_dimension_for_quality_level(
                    chunk_id_in_time_dimension, content[chunk_id_in_time_dimension]['requested_quality'])
                content[chunk_id_in_time_dimension]['requested chunk size'] = requested_bitrate
        # extend if needed
        case _:
            raise ValueError("Unknown codec")

    get_playback_quality(content, folder, logs_dir)

    # output a csv file called chunk_level_analysis.csv and output into the folder
    output_chunk_level_analysis(content, folder, logs_dir)


def apply_operation_to_folders_test(operation: Callable[[str], None]) -> None:
    # only call the operation on the first folder
    folders = [f for f in os.listdir(logs_dir) if os.path.isdir(os.path.join(logs_dir, f))]
    operation(folders[10])


def apply_operation_to_folders(operation: Callable[[str], None]) -> None:
    """
    Applies the given operation to each folder in the emulator_logs directory.

    Args:
        operation (Callable[[str], None]): The operation to apply to each folder.
    """
    print("Getting chunk level emulator_logs")
    import concurrent.futures

    folders = [f for f in os.listdir(logs_dir) if os.path.isdir(os.path.join(logs_dir, f))]

    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = [executor.submit(operation, folder) for folder in folders]
        for future in concurrent.futures.as_completed(futures):
            try:
                future.result()
            except Exception as e:
                print(f"An error occurred: {e}")


if __name__ == "__main__":
    preprocess_folders()
    apply_operation_to_folders(chunk_level_analysis)
