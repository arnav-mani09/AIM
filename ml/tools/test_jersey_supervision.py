"""Human visual labels stay separate from roster-based identity assumptions."""

import copy
import unittest

from ml.tools.jersey_supervision import number_supervision


class JerseySupervisionTest(unittest.TestCase):
    def setUp(self):
        self.record = {'readability': 'readable', 'human_approved': True, 'number': '0'}

    def test_single_zero_remains_valid_digit_supervision_despite_roster_conflict(self):
        result = number_supervision(self.record, {'00', '5'})
        self.assertTrue(result['number_training_eligible'])
        self.assertEqual(result['number_target'], '0')
        self.assertTrue(result['roster_conflict'])
        self.assertFalse(result['identity_verified'])

    def test_double_zero_is_not_collapsed_or_inferred(self):
        self.record['number'] = '00'
        result = number_supervision(self.record, {'0'})
        self.assertEqual(result['number_target'], '00')
        self.assertTrue(result['roster_conflict'])

    def test_matching_roster_number_never_verifies_identity(self):
        result = number_supervision(self.record, {'0'})
        self.assertFalse(result['roster_conflict'])
        self.assertFalse(result['identity_verified'])

    def test_missing_roster_does_not_block_visual_label(self):
        result = number_supervision(self.record)
        self.assertTrue(result['number_training_eligible'])
        self.assertIsNone(result['roster_conflict'])

    def test_empty_roster_does_not_rewrite_or_block_visual_label(self):
        result = number_supervision(self.record, set())
        self.assertEqual(result['number_target'], '0')
        self.assertTrue(result['roster_conflict'])

    def test_unreadable_and_uncertain_are_not_number_classes(self):
        for readability in ('unreadable', 'uncertain'):
            with self.subTest(readability=readability):
                result = number_supervision({'readability': readability, 'human_approved': True, 'number': None})
                self.assertFalse(result['number_training_eligible'])
                self.assertIsNone(result['number_target'])

    def test_tentative_or_unapproved_proposals_never_train(self):
        for readability, approved in [('unreviewed', False), ('unreviewed', True), ('readable', False)]:
            with self.subTest(readability=readability, approved=approved):
                result = number_supervision({'readability': readability, 'human_approved': approved, 'number': '1'})
                self.assertFalse(result['number_training_eligible'])

    def test_uncertain_number_in_main_target_is_rejected(self):
        for readability in ('uncertain', 'unreadable'):
            with self.subTest(readability=readability), self.assertRaises(ValueError):
                number_supervision({'readability': readability, 'human_approved': True, 'number': '1'})

    def test_invalid_approved_number_rejected(self):
        for number in [None, True, 0, '01', '', '100', '０']:
            with self.subTest(number=number), self.assertRaises(ValueError):
                number_supervision({**self.record, 'number': number})

    def test_invalid_review_and_roster_shapes_rejected(self):
        for record in [None, [], {}, {**self.record, 'human_approved': 1}, {**self.record, 'readability': []}]:
            with self.subTest(record=record), self.assertRaises(ValueError):
                number_supervision(record)
        for roster in [[], ['0'], {'05'}, {0}, {'00', True}]:
            with self.subTest(roster=roster), self.assertRaises(ValueError):
                number_supervision(self.record, roster)

    def test_review_inputs_are_unchanged(self):
        original = copy.deepcopy(self.record)
        roster = {'00', '5'}
        number_supervision(self.record, roster)
        self.assertEqual(self.record, original)
        self.assertEqual(roster, {'00', '5'})


if __name__ == '__main__':
    unittest.main()
