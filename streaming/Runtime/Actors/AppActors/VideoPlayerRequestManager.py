from Runtime.Actors.AppActors.VideoChunk import VideoChunk


class RequestManager:
    def __init__(self):
        self.chunk_id_to_app_transport_task_id_list = {
            # chunk_id -> [app_transport_task_id]
        }
        self.app_transport_task_id_to_chunk_id = {
            # app_transport_task_id -> chunk_uuid
        }
        self.hard_ongoing_task = []  # critical tasks that we need to keep track of, for example base layer for SVC
        # self.hard_ongoing_task_to_deadline = {
        #     # app_transport_task_id -> deadline
        # }

        # switch to the best path if the deadline is approached
        self.soft_ongoing_task = []  # uncritical tasks that we do not care exactly when they finish

        self.finished_task_id_list = []
        self.finished_chunk_id_list = []

        # added for MDC, because we want to remove related tasks when the chunk is done
        self.chunk_id_in_time_dimension_to_related_tasks_list = {
            # chunk_id -> [app_task_id]
        }
        # task_id -> chunk_id_in_time_dimension
        # used for MDC to remove related tasks when the chunk is done
        self.app_task_id_to_chunk_id_in_time_dimension = {
            # app_task_id -> chunk_id_in_time_dimension
        }

    def get_obsolete_tasks(self, time):
        if time not in self.chunk_id_in_time_dimension_to_related_tasks_list:
            return []
        tasks = self.chunk_id_in_time_dimension_to_related_tasks_list[time]
        return tasks

    def get_chunk_id_by_app_transport_task_id(self, app_transport_task_id):
        assert app_transport_task_id in self.app_transport_task_id_to_chunk_id, "Task not found"
        return self.app_transport_task_id_to_chunk_id[app_transport_task_id]

    def add_hard_ongoing_task(self, chunk_id, app_transport_task_id, chunk_id_in_time_dimension):
        self.hard_ongoing_task.append(app_transport_task_id)
        self.app_transport_task_id_to_chunk_id[app_transport_task_id] = chunk_id
        if chunk_id not in self.chunk_id_to_app_transport_task_id_list:
            self.chunk_id_to_app_transport_task_id_list[chunk_id] = []
        self.chunk_id_to_app_transport_task_id_list[chunk_id].append(app_transport_task_id)

        if chunk_id_in_time_dimension not in self.chunk_id_in_time_dimension_to_related_tasks_list:
            self.chunk_id_in_time_dimension_to_related_tasks_list[chunk_id_in_time_dimension] = []
        self.chunk_id_in_time_dimension_to_related_tasks_list[chunk_id_in_time_dimension].append(app_transport_task_id)
        self.app_task_id_to_chunk_id_in_time_dimension[app_transport_task_id] = chunk_id_in_time_dimension

    def add_soft_ongoing_task(self, chunk_id, app_transport_task_id, chunk_id_in_time_dimension):
        self.soft_ongoing_task.append(app_transport_task_id)
        self.app_transport_task_id_to_chunk_id[app_transport_task_id] = chunk_id
        if chunk_id not in self.chunk_id_to_app_transport_task_id_list:
            self.chunk_id_to_app_transport_task_id_list[chunk_id] = []
        self.chunk_id_to_app_transport_task_id_list[chunk_id].append(app_transport_task_id)
        self.app_task_id_to_chunk_id_in_time_dimension[app_transport_task_id] = chunk_id_in_time_dimension

        if chunk_id_in_time_dimension not in self.chunk_id_in_time_dimension_to_related_tasks_list:
            self.chunk_id_in_time_dimension_to_related_tasks_list[chunk_id_in_time_dimension] = []
        self.chunk_id_in_time_dimension_to_related_tasks_list[chunk_id_in_time_dimension].append(app_transport_task_id)

    def is_there_chunk_under_request(self):
        return len(self.hard_ongoing_task) > 0

    def to_soft_task(self, app_transport_task_id):
        # get related task id corresponding to the time dimension
        chunk_id_in_time_dimension = self.app_task_id_to_chunk_id_in_time_dimension[app_transport_task_id]
        related_task_list = self.chunk_id_in_time_dimension_to_related_tasks_list[chunk_id_in_time_dimension]
        for task_id in related_task_list:
            if task_id in self.hard_ongoing_task:
                self.hard_ongoing_task.remove(task_id)
                self.soft_ongoing_task.append(task_id)

    def finish_task(self, task_id):
        if task_id in self.hard_ongoing_task:
            self.hard_ongoing_task.remove(task_id)
        elif task_id in self.soft_ongoing_task:
            self.soft_ongoing_task.remove(task_id)
        else:
            raise Exception("Task not found")
        self.finished_task_id_list.append(task_id)

    def get_hard_ongoing_tasks(self):
        return self.hard_ongoing_task

    def get_hard_ongoing_chunk_id_list(self):
        chunk_ids = []
        for task_id in self.hard_ongoing_task:
            chunk_ids.append(self.app_transport_task_id_to_chunk_id[task_id])
        return chunk_ids

    def get_ongoing_hard_app_task_id_list_by_chunk_id(self, hard_ongoing_chunk_id):
        app_task_id_list = self.chunk_id_to_app_transport_task_id_list[hard_ongoing_chunk_id]
        result = []
        for app_task_id in app_task_id_list:
            if app_task_id in self.hard_ongoing_task:
                result.append(app_task_id)
        return result
