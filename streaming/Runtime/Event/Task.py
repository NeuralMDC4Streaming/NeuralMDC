class Task:
    uuid = 0
    uuid_to_instance = {}

    def __init__(self):
        self.id = Task.uuid
        Task.uuid += 1
        Task.uuid_to_instance[self.id] = self

    def __hash__(self):
        return hash(self.id)
