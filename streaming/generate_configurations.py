from Runtime.Actors.AppActors.VideoPlayerEnum import PathSelectionPolicy
from Runtime.configuration import ConfigurationSpace


def load_configurations():
    import yaml

    with open("configurations.yaml", "r") as f:
        configurations = yaml.load(f, Loader=yaml.FullLoader)
    return configurations


def lookup_configuration(configuration_dict):
    configurations = load_configurations()
    for i, configuration_index in enumerate(configurations):
        keys = configuration_dict.keys()
        if all(configurations[configuration_index][key] == configuration_dict[key] for key in keys):
            return i
    raise ValueError("Configuration not found")


def load_configuration_index():
    import yaml

    with open("configurations.yaml", "r") as f:
        configurations = yaml.load(f, Loader=yaml.FullLoader)
    index_structure = {}
    for i, configuration in enumerate(configurations):
        index_structure[configuration] = i
    return index_structure


def generate_configuration_case_study_2():
    configuration_space = ConfigurationSpace()
    # configuration_space.add_configuration("trace_id", [1001, 1002, 1004, 1009, 1010, 1012, 1013, 1015, 1016, 1017])
    configuration_space.add_configuration("trace_id", [1000])
    configuration_space.add_configuration("codec", ["h265", "shvc", "mdc"])
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.BEST_PATH,
                                           PathSelectionPolicy.SEQUENTIAL,
                                           PathSelectionPolicy.PARALLEL,
                                           ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id >= 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [
                                              PathSelectionPolicy.PARALLEL, PathSelectionPolicy.BEST_PATH
                                          ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id < 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.SEQUENTIAL],
                                          condition=lambda x: x.codec == "h265"
                                          )
    configuration_space.add_configuration("debug", [False])
    configuration_space.add_configuration("mdc_request_threshold", [0.1], condition=lambda x: x.codec == "mdc")
    configuration_space.serialize()


def generate_configuration_impact_chunk_size():
    configuration_space = ConfigurationSpace()
    configuration_space.add_configuration("trace_id", [1001, 1002, 1004, 1009, 1010, 1012, 1013, 1015, 1016, 1017])
    configuration_space.add_configuration("codec", ["mdc", "shvc"])
    configuration_space.add_configuration("path_scheduling_policy",
                                          [
                                              PathSelectionPolicy.SEQUENTIAL,
                                              PathSelectionPolicy.PARALLEL,
                                          ]
                                          )
    configuration_space.add_configuration("debug", [False])
    # configuration_space.add_configuration("mdc_request_threshold", [0.4], condition=lambda x: x.codec == "mdc")
    configuration_space.add_configuration("chunk_second", [1, 2, 4])
    configuration_space.add_configuration("mdc_request_threshold", [0.1], condition=lambda x: x.codec == "mdc")
    configuration_space.serialize()


def generate_configuration_mdc_request_threshold():
    configuration_space = ConfigurationSpace()
    configuration_space.add_configuration("trace_id", [1001, 1002, 1003, 1004, 1005, 1006, 1007, 1008, 1009, 1010])
    configuration_space.add_configuration("codec", ["mdc"])
    configuration_space.add_configuration("path_scheduling_policy",
                                          [
                                              PathSelectionPolicy.SEQUENTIAL,
                                              PathSelectionPolicy.PARALLEL,
                                          ]
                                          )
    configuration_space.add_configuration("debug", [False])
    configuration_space.add_configuration("chunk_second", [1])
    configuration_space.add_configuration("mdc_request_threshold", [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
                                          condition=lambda x: x.codec == "mdc")
    configuration_space.add_configuration("buffer_threshold", [30])
    configuration_space.serialize()


def generate_configuration_dominant_path():
    # generate_configuration_without_dominant_path
    configuration_space = ConfigurationSpace()
    configuration_space.add_configuration("trace_id", [1001, 1002, 1004, 1009, 1010, 1012, 1013, 1015, 1016, 1017])
    configuration_space.add_configuration("codec", ["h265", "shvc", "mdc"])
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.BEST_PATH,
                                           PathSelectionPolicy.SEQUENTIAL,
                                           PathSelectionPolicy.PARALLEL,
                                           ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id >= 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [
                                              PathSelectionPolicy.PARALLEL, PathSelectionPolicy.BEST_PATH
                                          ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id < 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.SEQUENTIAL],
                                          condition=lambda x: x.codec == "h265"
                                          )
    configuration_space.add_configuration("debug", [False])
    configuration_space.add_configuration("mdc_request_threshold", [0.4], condition=lambda x: x.codec == "mdc")
    configuration_space.serialize()


def generate_configuration_overall():
    # generate_configuration_without_dominant_path
    configuration_space = ConfigurationSpace()
    configuration_space.add_configuration("trace_id", [i for i in range(1000, 1018)])
    configuration_space.add_configuration("codec", ["h265", "shvc", "mdc"])
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.BEST_PATH,
                                           PathSelectionPolicy.SEQUENTIAL,
                                           PathSelectionPolicy.PARALLEL,
                                           ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id >= 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [
                                              PathSelectionPolicy.PARALLEL, PathSelectionPolicy.BEST_PATH
                                          ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id < 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.SEQUENTIAL],
                                          condition=lambda x: x.codec == "h265"
                                          )
    configuration_space.add_configuration("debug", [False])
    configuration_space.add_configuration("mdc_request_threshold", [0.4], condition=lambda x: x.codec == "mdc")
    configuration_space.serialize()


def generate_configuration_case_study_3():
    configuration_space = ConfigurationSpace()
    configuration_space.add_configuration("trace_id", [1012])
    configuration_space.add_configuration("codec", ["h265", "shvc", "mdc"])
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.BEST_PATH,
                                           PathSelectionPolicy.SEQUENTIAL,
                                           PathSelectionPolicy.PARALLEL,
                                           ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id >= 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [
                                              PathSelectionPolicy.PARALLEL, PathSelectionPolicy.BEST_PATH
                                          ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id < 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.SEQUENTIAL],
                                          condition=lambda x: x.codec == "h265"
                                          )
    configuration_space.add_configuration("debug", [False])
    configuration_space.add_configuration("mdc_request_threshold", [0.2], condition=lambda x: x.codec == "mdc")
    configuration_space.serialize()


def generate_configuration_implicit_multi_path():
    configuration_space = ConfigurationSpace()
    configuration_space.add_configuration("trace_id", [i for i in range(0, 100)])
    configuration_space.add_configuration("codec", ["h265", "shvc", "mdc"])
    configuration_space.add_configuration("path_scheduling_policy",
                                          [
                                              PathSelectionPolicy.PARALLEL,
                                              PathSelectionPolicy.BEST_PATH
                                          ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id < 1000
                                          )
    configuration_space.add_configuration("debug", [False])
    configuration_space.add_configuration("mdc_request_threshold", [0.1], condition=lambda x: x.codec == "mdc")
    configuration_space.serialize()


def generate_configuration_prefetching_impact():
    configuration_space = ConfigurationSpace()
    configuration_space.add_configuration("trace_id", [1003, 1004, 1005, 1006, 1007, 1008, 1009, 1010])
    configuration_space.add_configuration("codec", ["mdc"])
    configuration_space.add_configuration("path_scheduling_policy",
                                          [
                                              PathSelectionPolicy.PARALLEL,
                                          ]
                                          )
    configuration_space.add_configuration("debug", [False])
    configuration_space.add_configuration("chunk_second", [1])
    configuration_space.add_configuration("mdc_request_threshold",
                                          [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],
                                          condition=lambda x: x.codec == "mdc")
    configuration_space.add_configuration("buffer_threshold", [30])
    configuration_space.serialize()




def generate_configuration_case_study_add_swift():
    configuration_space = ConfigurationSpace()
    configuration_space.add_configuration("trace_id", [1000])
    configuration_space.add_configuration("codec", ["h265", "shvc", "mdc", "swift"])
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.BEST_PATH,
                                           PathSelectionPolicy.SEQUENTIAL,
                                           PathSelectionPolicy.PARALLEL,
                                           ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id >= 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [
                                              PathSelectionPolicy.PARALLEL, PathSelectionPolicy.BEST_PATH
                                          ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id < 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.SEQUENTIAL],
                                          condition=lambda x: x.codec == "h265"
                                          )
    configuration_space.add_configuration("debug", [False])
    configuration_space.add_configuration("mdc_request_threshold", [0.1], condition=lambda x: x.codec == "mdc")
    configuration_space.serialize()


def generate_configuration():
    # generate_configuration_without_dominant_path
    configuration_space = ConfigurationSpace()
    configuration_space.add_configuration("trace_id", [i for i in range(1000, 1018)])
    configuration_space.add_configuration("codec", ["h265", "shvc", "mdc", "swift"])
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.BEST_PATH,
                                           PathSelectionPolicy.SEQUENTIAL,
                                           PathSelectionPolicy.PARALLEL,
                                           ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id >= 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [
                                              PathSelectionPolicy.PARALLEL, PathSelectionPolicy.BEST_PATH
                                          ]
                                          , condition=lambda x: x.codec != "h265" and x.trace_id < 1000
                                          )
    configuration_space.add_configuration("path_scheduling_policy",
                                          [PathSelectionPolicy.SEQUENTIAL],
                                          condition=lambda x: x.codec == "h265"
                                          )
    configuration_space.add_configuration("debug", [False])
    configuration_space.add_configuration("mdc_request_threshold", [0.4], condition=lambda x: x.codec == "mdc")
    configuration_space.serialize()

if __name__ == "__main__":
    generate_configuration()
