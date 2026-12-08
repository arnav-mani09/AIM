"""Conservative joins between offline shot artifacts from the same film."""

import math
from collections import defaultdict


class ShotEvidenceIndex:
    def __init__(self, records, targets):
        self.by_time = defaultdict(list)
        self.targets_by_time = defaultdict(list)
        for target in targets:
            timestamp = target.get("t")
            if self.valid_time(timestamp):
                self.targets_by_time[timestamp].append(target)
        for record in records:
            timestamp = record.get("t")
            if self.valid_time(timestamp):
                self.by_time[timestamp].append(record)

    @staticmethod
    def valid_time(timestamp):
        return isinstance(timestamp, (int, float)) and not isinstance(timestamp, bool) and math.isfinite(timestamp)

    @staticmethod
    def compatible(record, shot):
        return all(field not in record or (type(record[field]) is type(shot.get(field))
                                          and record[field] == shot.get(field))
                   for field in ("team", "kind", "made"))

    def match(self, shot):
        timestamp = shot.get("t")
        if not self.valid_time(timestamp):
            return {}
        candidates = [record for record in self.by_time.get(timestamp, ())
                      if self.compatible(record, shot)]
        if len(candidates) != 1:
            return {}
        record = candidates[0]
        targets = [target for target in self.targets_by_time.get(timestamp, ())
                   if self.compatible(record, target)]
        if len(targets) != 1 or not all(type(targets[0].get(field)) is type(shot.get(field))
                                       and targets[0].get(field) == shot.get(field)
                                       for field in ("team", "kind", "made")):
            return {}
        return record
