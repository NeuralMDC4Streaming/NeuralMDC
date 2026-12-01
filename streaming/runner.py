import argparse

from Runtime.Actors.AppActors.VideoPlayerMaker import video_player_maker
from Runtime.Actors.TransportActors.TransportActor import TransportActor
from Runtime.configuration import Configuration
from Runtime.runtime import Runtime


def main(config_index=0, *, config_path=None):
    config = Configuration.from_yaml(config_path) if config_path else Configuration.deserialize(config_index)
    print(config)
    runtime = Runtime(config)
    video_player = video_player_maker(codec=config.codec, path_scheduling_policy=config.path_scheduling_policy,
                                      chunk_second=config.chunk_second, mdc_request_threshold=config.mdc_request_threshold,buffer_threshold=config.buffer_threshold)
    transport_actor_0 = TransportActor()
    transport_actor_1 = TransportActor()
    runtime.install_actor(video_player)
    runtime.install_actor(transport_actor_0)
    runtime.install_actor(transport_actor_1)
    runtime.colocate_actors(video_player, transport_actor_0)
    runtime.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the configuration runner.")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("config_index", type=int, nargs="?",
                        help="Index in the generated Configurations directory (default: 0)")
    inputs.add_argument("--config", metavar="YAML", help="Path to a single simulation configuration")
    args = parser.parse_args()
    main(args.config_index or 0, config_path=args.config)
