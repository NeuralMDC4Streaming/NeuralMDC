class ControlState:
    log = {
        # type -> list[state_name, value]
    }
    def __init__(self, state_name: str, value: int):
        self.state_name = state_name
        self.value = value
