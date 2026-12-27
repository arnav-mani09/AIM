import unittest

from pydantic import ValidationError

from app.schemas.shot_event import ShotEventCreate, ShotEventPatch
from app.schemas.worker_events import WorkerEvent


class PlayerNumberBoundariesTest(unittest.TestCase):
    def create(self, number):
        return ShotEventCreate(t=12, team="valley", shot_type="ft", made=True, player_number=number)

    def worker(self, number):
        return WorkerEvent(t=12, team="valley", shot_type="ft", made=True, confidence=0.8, player_number=number)

    def test_out_of_storage_range_is_rejected_at_all_input_boundaries(self):
        factories = (self.create, self.worker, lambda number: ShotEventPatch(player_number=number))
        for factory in factories:
            for number in (2 ** 31, -(2 ** 31) - 1, 2 ** 63, -(2 ** 63) - 1):
                with self.subTest(factory=factory, number=number):
                    with self.assertRaises(ValidationError):
                        factory(number)

    def test_storage_limits_ordinary_numbers_and_unknown_remain_compatible(self):
        factories = (self.create, self.worker, lambda number: ShotEventPatch(player_number=number))
        for factory in factories:
            for number in (None, 0, 23, 99, -(2 ** 31), 2 ** 31 - 1):
                with self.subTest(factory=factory, number=number):
                    self.assertEqual(factory(number).player_number, number)

    def test_worker_numbers_remain_strict_integers(self):
        for number in (True, "23", 23.5):
            with self.subTest(number=number):
                with self.assertRaises(ValidationError):
                    self.worker(number)


if __name__ == "__main__":
    unittest.main()
