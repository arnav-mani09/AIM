"""Mock-logit prediction contracts, without loading a model or decoding images."""

import unittest
from unittest.mock import Mock, patch

import torch

try:
    from . import jersey_model
except ImportError:
    import jersey_model


class JerseyPredictionContractTest(unittest.TestCase):
    def predict(self, numbers, top=5):
        def forward(batch):
            logits = [torch.full((len(numbers), count), -30.0) for count in (2, 10, 10)]
            for index, number in enumerate(numbers):
                length, first, second = jersey_model.encode(number)
                logits[0][index, length] = 30
                logits[1][index, first] = 30
                logits[2][index, max(0, second)] = 30
            return tuple(logits)

        model = Mock(side_effect=forward)
        with patch.object(jersey_model, "to_tensor", return_value=torch.zeros((3, 1, 1))):
            result = jersey_model.predict(model, [b"synthetic"] * len(numbers), device="cpu", top=top)
        model.eval.assert_called_once()
        return result

    def test_double_zero_can_round_trip_through_existing_label_encoding(self):
        result = self.predict(["00"])
        self.assertEqual(result[0][0], ["00", 1.0])

    def test_single_zero_and_double_zero_remain_distinct(self):
        result = self.predict(["0", "00"])
        self.assertEqual([row[0] for row in result], [["0", 1.0], ["00", 1.0]])

    def test_existing_one_and_two_digit_numbers_keep_their_labels_and_scores(self):
        numbers = [str(number) for number in range(100)]
        result = self.predict(numbers)
        self.assertEqual([row[0] for row in result], [[number, 1.0] for number in numbers])

    def test_full_candidate_set_matches_training_label_vocabulary(self):
        result = self.predict(["00"], top=101)
        self.assertEqual({number for number, score in result[0]}, {str(number) for number in range(100)} | {"00"})


if __name__ == "__main__":
    unittest.main()
