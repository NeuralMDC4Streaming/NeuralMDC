from Runtime.Event.Task import Task


class Event:
    uuid = 0
    uuid_to_instance = {}

    def __init__(self, src, dest):
        self.src = src
        self.dest = dest
        self.metrics = None  # store the metrics of the environment that is globally accessible to all actors
        self.id = Event.uuid
        Event.uuid_to_instance[self.id] = self
        Event.uuid += 1

    def __str__(self):
        return f"Event: {self.src} -> {self.dest}"

    def __hash__(self):
        return hash(self.id)


class TimerEvent(Event):
    def __init__(self):
        super().__init__(None, None)


class ControlEvent(Event):
    def __init__(self, src, dst, task: Task):
        super().__init__(src, dst)
        self.task: Task = task

    def __str__(self):
        return f"ControlEvent: {self.src} -> {self.dest} : {self.task}"


class RuntimeEvent(Event):
    def __init__(self, command):
        super().__init__(None, None)
        self.command = command

    def __str__(self):
        return f"RuntimeEvent: {self.command}"
