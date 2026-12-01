import copy

from Data.DataPreparation import get_trace_with_type


class NetworkStatistics:
    def __init__(self, path_to_throughput: list[int], path_to_latency: list[int]):
        self.path_to_throughput_in_b = []
        self.path_to_latency_in_ms = []
        for i in range(len(path_to_throughput)):
            self.path_to_throughput_in_b.append(path_to_throughput[i])
            self.path_to_latency_in_ms.append(path_to_latency[i])
        assert len(path_to_throughput) == len(path_to_latency), "Throughput and latency lists must be the same length."

    def get_throughput_with_path(self, path_id):
        return self.path_to_throughput_in_b[path_id]

    def get_latency_with_path(self, path_id):
        return self.path_to_latency_in_ms[path_id]

    def get_throughput_ratio(self):
        return [x / sum(self.path_to_throughput_in_b) for x in self.path_to_throughput_in_b]

    def get_path_to_throughput_in_b(self):
        return self.path_to_throughput_in_b

    def get_path_to_throughput_in_mb(self):
        return [x / 1000000 for x in self.path_to_throughput_in_b]

    def get_path_to_latency_in_ms(self):
        return self.path_to_latency_in_ms

    def get_path_id_with_minimal_latency(self) -> int:
        return self.path_to_latency_in_ms.index(min(self.path_to_latency_in_ms))

    def get_path_count(self):
        return len(self.path_to_throughput_in_b)

    def __str__(self):
        return f"Throughput: {self.path_to_throughput_in_b}, Latency: {self.path_to_latency_in_ms}"

    def __repr__(self):
        return str(self)


class NetworkQuota:
    def __init__(self, path_to_throughput: list[int], path_to_latency: list[int]):
        self.path_to_throughput_in_bps = []
        self.path_to_latency_in_ms = []
        assert len(path_to_throughput) == len(path_to_latency), "Throughput and latency lists must be the same length."
        # scale the throughput and latency by 1/scale
        for i in range(len(path_to_throughput)):
            self.path_to_throughput_in_bps.append(path_to_throughput[i])
            self.path_to_latency_in_ms.append(path_to_latency[i])

    def get_throughput_with_path(self, path_id):
        return self.path_to_throughput_in_bps[path_id]

    def get_latency_with_path(self, path_id):
        return self.path_to_latency_in_ms[path_id] / 2

    def consume_throughput_in_bps_with_path(self, path_id: int, amount: int) -> int:
        assert isinstance(amount, int), "Amount must be an integer"
        if self.path_to_throughput_in_bps[path_id] < amount:
            consumed = self.path_to_throughput_in_bps[path_id]
            self.path_to_throughput_in_bps[path_id] = 0
            return consumed  # Return the amount that was actually consumed
        self.path_to_throughput_in_bps[path_id] -= amount
        return amount

    def get_path_to_throughput_in_bps(self):
        return self.path_to_throughput_in_bps

    def get_path_to_latency_in_ms(self):
        return self.path_to_latency_in_ms

    def get_path_count(self):
        return len(self.path_to_throughput_in_bps)

    def __str__(self):
        return f"Throughput: {self.path_to_throughput_in_bps}, Latency: {self.path_to_latency_in_ms}"

    def __repr__(self):
        return str(self)


class TrafficManager:

    def __init__(self, scaling_factor=1, ms_per_step=100, trace_id=0):
        self.channel_to_throughput_list_along_time_dimension = get_trace_with_type(trace_id, "throughput")
        # self.latency_list_list_for_each_second_in_ms = get_trace_with_type(trace_id, "rtt")
        self.trace_length = len(self.channel_to_throughput_list_along_time_dimension[0])
        self.num_channel = len(self.channel_to_throughput_list_along_time_dimension)
        self.scaling_factor = scaling_factor
        self.ms_per_step = ms_per_step

        # scale the throughput by the scaling factor
        for i in range(self.num_channel):
            self.channel_to_throughput_list_along_time_dimension[i] = [x * self.scaling_factor for x in
                                                                       self.channel_to_throughput_list_along_time_dimension[
                                                                          i]]

        self.path_to_throughput_list_along_time_dimension = {
            0: [],
            1: [],
        }
        # path 0 is the first 4 channels and path 1 is the last 4 channels
        for i in range(self.trace_length):
            self.path_to_throughput_list_along_time_dimension[0].append(
                sum(
                    [
                        self.channel_to_throughput_list_along_time_dimension[0][i],
                        self.channel_to_throughput_list_along_time_dimension[1][i],
                        self.channel_to_throughput_list_along_time_dimension[2][i],
                        self.channel_to_throughput_list_along_time_dimension[3][i],
                    ]
                )
            )
            if trace_id< 1000:
                self.path_to_throughput_list_along_time_dimension[1].append(0)
            else:
                self.path_to_throughput_list_along_time_dimension[1].append(
                    sum(
                        [
                            self.channel_to_throughput_list_along_time_dimension[4][i],
                            self.channel_to_throughput_list_along_time_dimension[5][i],
                            self.channel_to_throughput_list_along_time_dimension[6][i],
                            self.channel_to_throughput_list_along_time_dimension[7][i],
                        ]
                    )
            )

        self.num_path = 2
        # calculate the sum of throughput of first 4 paths for each second
        # statistics, not used
        # self.average_throughput_in_mbps_list = [sum(x) / self.trace_length / 1000000 for x in
        #                                         self.channel_to_throughput_list_along_time_dimension]
        self.metrics_cache = {}

    def get_average_throughput_from_beginning_to_end(self, start_time_in_s, end_time_in_s):
        throughput_list_list = []
        for i in range(self.num_path):
            throughput_sum = 0
            for j in range(start_time_in_s, end_time_in_s):
                actual_time = j % self.trace_length
                throughput = self.path_to_throughput_list_along_time_dimension[i][actual_time]
                throughput_sum += throughput
            throughput_list_list.append(throughput_sum / (end_time_in_s - start_time_in_s) / 1000000)
        return throughput_list_list

    def get_average_throughput_in_time(self, start_time_in_ms, end_time_in_ms):
        throughput_list_list = []
        for i in range(self.num_path):
            throughput_sum = 0
            for j in range(start_time_in_ms, end_time_in_ms, self.ms_per_step):
                time_in_seconds = j // 1000
                time_in_seconds = time_in_seconds % self.trace_length
                throughput = self.path_to_throughput_list_along_time_dimension[i][time_in_seconds]
                throughput_sum += throughput * self.ms_per_step / 1000
            throughput_list_list.append(throughput_sum / (end_time_in_ms - start_time_in_ms) / 1000000 * 1000)
        return throughput_list_list

    def get_metrics(self, step_num) -> NetworkStatistics:
        sequence_no_in_seconds = step_num * self.ms_per_step // 1000
        sequence_no_in_seconds = sequence_no_in_seconds % self.trace_length
        if sequence_no_in_seconds in self.metrics_cache:
            return self.metrics_cache[sequence_no_in_seconds]
        path_num = self.num_path
        output_throughput_list = []
        output_latency_list = []
        for i in range(path_num):
            throughput = self.path_to_throughput_list_along_time_dimension[i][
                             sequence_no_in_seconds] * self.ms_per_step / 1000
            # latency = self.latency_list_list_for_each_second_in_ms[i][sequence_no_in_seconds]
            latency = 30 # hardcoded latency
            output_throughput_list.append(int(throughput))
            output_latency_list.append(latency)
        self.metrics_cache[sequence_no_in_seconds] = NetworkStatistics(output_throughput_list, output_latency_list)
        return NetworkStatistics(output_throughput_list, output_latency_list)

    def get_quota(self, step_num) -> NetworkQuota:
        sequence_no_in_seconds = step_num * self.ms_per_step // 1000
        sequence_no_in_seconds = sequence_no_in_seconds % self.trace_length
        path_num = self.num_path
        output_throughput_list = []
        output_latency_list = []
        for i in range(path_num):
            throughput = copy.deepcopy(self.path_to_throughput_list_along_time_dimension[i][
                                           sequence_no_in_seconds]) * self.ms_per_step / 1000
            # latency = copy.deepcopy(self.latency_list_list_for_each_second_in_ms[i][sequence_no_in_seconds])
            latency = 30 # hardcoded latency
            output_throughput_list.append(int(throughput))
            output_latency_list.append(int(latency))
        return NetworkQuota(output_throughput_list, output_latency_list)

    def get_throughput_prediction_in_bps(self, current_step):
        throughput_list_list = []
        temp_step = current_step
        for i in range(1): # just get previous second throughput
            temp_step -= int(1000 / self.ms_per_step)
            metrics = self.get_metrics(temp_step)
            throughput_list_list.append(metrics.get_path_to_throughput_in_b())
        throughput_list = [int(sum(x) // len(x)) for x in zip(*throughput_list_list)]
        return throughput_list
