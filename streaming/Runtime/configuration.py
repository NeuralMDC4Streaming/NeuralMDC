from dataclasses import dataclass
import copy
import yaml

from Runtime.Actors.AppActors.VideoPlayerEnum import PathSelectionPolicy


@dataclass
class Configuration:
    scaling_factor: int = 1000000
    chunk_second: int = 1
    ms_per_step: int = 10
    trace_id: int = 0
    codec: str = "shvc"
    path_scheduling_policy: PathSelectionPolicy = PathSelectionPolicy.BEST_PATH
    debug: bool = True
    mdc_request_threshold: float = 0.2
    buffer_threshold: int = 30

    def to_dict(self):
        return {
            "scaling_factor": self.scaling_factor,
            "chunk_second": self.chunk_second,
            "ms_per_step": self.ms_per_step,
            "trace_id": self.trace_id,
            "codec": self.codec,
            "path_scheduling_policy": self.path_scheduling_policy.to_string(),
            "mdc_request_threshold": self.mdc_request_threshold,
            "debug": self.debug,
            "buffer_threshold": self.buffer_threshold
        }

    def __hash__(self):
        return hash((self.scaling_factor, self.chunk_second, self.ms_per_step, self.trace_id, self.codec,
                     self.path_scheduling_policy, self.debug, self.mdc_request_threshold, self.buffer_threshold))

    @staticmethod
    def deserialize(id):
        return Configuration.from_yaml(f"Configurations/{id}.yaml")

    @staticmethod
    def from_yaml(path):
        with open(path, "r") as f:
            configuration_dict = yaml.safe_load(f)
            temp = Configuration(**configuration_dict)
            temp.path_scheduling_policy = PathSelectionPolicy.from_string(configuration_dict["path_scheduling_policy"])
            return temp


class ConfigurationSpace:
    def __init__(self):
        self.configuration_list: list[Configuration] = []
        self.configuration_list.append(Configuration())  # always have a default configuration

    def add_configuration(self, attribute: str, value_list, condition=None):
        if condition is None:
            filtered_configurations = self.configuration_list
        else:
            filtered_configurations = [config for config in self.configuration_list if condition(config)]

        number_values = len(value_list)
        total_number_configuration = len(filtered_configurations) * number_values
        groups = [filtered_configurations]
        for i in range(1, number_values):
            temp_configurations = []
            # copy the configurations
            for configuration in filtered_configurations:
                temp_configurations.append(copy.deepcopy(configuration))
            groups.append(temp_configurations)

        # for each group, set the value for corresponding attribute
        for i in range(len(groups)):
            group = groups[i]
            for configuration in group:
                setattr(configuration, attribute, value_list[i])

        # Collect all configurations ions
        new_configurations = []
        for group in groups:
            new_configurations.extend(group)

        # Append unfiltered configurations at the end
        if condition is not None:
            unfiltered_configurations = [config for config in self.configuration_list if not condition(config)]
            new_configurations.extend(unfiltered_configurations)

        self.configuration_list = new_configurations

    def get_configuration_list(self):
        return self.configuration_list

    def serialize(self):
        import yaml
        import os
        import shutil
        if os.path.exists("Configurations"):
            shutil.rmtree("Configurations")
        os.makedirs("Configurations")
        number_configuration = len(self.configuration_list)
        result = {}
        # remove all the existing configurations

        # for each configuration, serialize as id.yaml
        for i in range(number_configuration):
            configuration = self.configuration_list[i]
            configuration_dict = configuration.to_dict()
            with open(f"Configurations/{i}.yaml", "w") as f:
                yaml.dump(configuration_dict, f)
            result[i] = configuration_dict

        # save the result as configurations.yaml
        with open("configurations.yaml", "w") as f:
            yaml.dump(result, f)

        # also save as csv
        import csv
        with open("configurations.csv", mode='w') as f:
            fieldnames = result[0].keys()
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for i in range(number_configuration):
                writer.writerow(result[i])


if __name__ == "__main__":
    configuration_space = ConfigurationSpace()
    configuration_space.add_configuration("codec", ["avc", "svc", "mdc"])
    print(configuration_space.get_configuration_list())
