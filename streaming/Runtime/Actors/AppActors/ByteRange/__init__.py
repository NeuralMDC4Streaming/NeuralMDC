class InclusiveByteRange:
    def __init__(self, start, end):
        self.start = start
        self.end = end

    def __repr__(self):
        return f"ByteRange({self.start}, {self.end})"

    def __eq__(self, other):
        return isinstance(other, InclusiveByteRange) and self.start == other.start and self.end == other.end


class InclusiveByteRangeCollection:
    def __init__(self):
        self.byte_ranges = []

    def add_byte_range(self, byte_range):
        new_start, new_end = byte_range.start, byte_range.end

        updated_ranges = []
        merged = False

        for current_range in self.byte_ranges:
            if new_end < current_range.start - 1:
                updated_ranges.append(InclusiveByteRange(new_start, new_end))
                updated_ranges.extend(self.byte_ranges[self.byte_ranges.index(current_range):])
                merged = True
                break
            elif new_start > current_range.end + 1:
                updated_ranges.append(current_range)
            else:
                new_start = min(new_start, current_range.start)
                new_end = max(new_end, current_range.end)

        if not merged:
            updated_ranges.append(InclusiveByteRange(new_start, new_end))

        self.byte_ranges = updated_ranges

    def get_size(self):
        return sum([byte_range.end - byte_range.start + 1 for byte_range in self.byte_ranges])

    @staticmethod
    def subtract(first_collection, second_collection):
        # Ensure that the first collection covers the second one
        InclusiveByteRangeCollection.covers(first_collection, second_collection)

        # Perform subtraction
        result = InclusiveByteRangeCollection()
        for range_a in first_collection.byte_ranges:
            remaining_ranges = [range_a]
            for range_b in second_collection.byte_ranges:
                new_remaining = []
                for remaining in remaining_ranges:
                    if range_b.start > remaining.end or range_b.end < remaining.start:
                        # No overlap
                        new_remaining.append(remaining)
                    else:
                        # Partial overlap
                        if range_b.start > remaining.start:
                            new_remaining.append(InclusiveByteRange(remaining.start, range_b.start - 1))
                        if range_b.end < remaining.end:
                            new_remaining.append(InclusiveByteRange(range_b.end + 1, remaining.end))
                remaining_ranges = new_remaining
            result.byte_ranges.extend(remaining_ranges)
        return result

    @staticmethod
    def covers(first_collection, second_collection):
        for range_b in second_collection.byte_ranges:
            covered = False
            for range_a in first_collection.byte_ranges:
                if range_a.start <= range_b.start and range_a.end >= range_b.end:
                    covered = True
                    break
            if not covered:
                raise ValueError("The first collection does not fully cover the second collection.")
        return True


# Test cases
if __name__ == "__main__":
    agr = InclusiveByteRangeCollection()
    agr.add_byte_range(InclusiveByteRange(0, 5))
    agr.add_byte_range(InclusiveByteRange(10, 15))
    print(agr.byte_ranges)  # [ByteRange(1, 5), ByteRange(10, 15)]
    agr.add_byte_range(InclusiveByteRange(6, 8))
    print(agr.byte_ranges)
    print(agr.get_size())  # 15
