def assign_resource(taskList: list[int], resourceList: list[int]):
    allocation = {
        # task id -> resource_index -> size
    }  # To store the allocation result {task_id: [resource_index]}
    resourceIndex = 0  # Pointer to current resource

    for task_id, task in enumerate(taskList):
        allocation[task_id] = []  # Initialize the task_id in the allocation dictionary

        while task > 0:  # While there's some task left to allocate
            if resourceIndex >= len(resourceList):  # No more resources left
                return allocation

            availableResource = resourceList[resourceIndex]

            if task <= availableResource:
                allocation[task_id].append(resourceIndex)  # Allocate task to resource
                resourceList[resourceIndex] -= task  # Deduct resource
                task = 0  # Task is fully allocated
            else:
                allocation[task_id].append(resourceIndex)  # Allocate portion of task
                task -= availableResource  # Reduce the task by the allocated amount
                resourceList[resourceIndex] = 0  # Current resource is fully used
                resourceIndex += 1  # Move to the next resource

    return allocation

if __name__ == "__main__":
    pass
