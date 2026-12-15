"""Synthetic transitive team-boundary contracts for offline stitching."""

from copy import deepcopy
import unittest

try:
    from . import stitch_tracks
except ImportError:
    import stitch_tracks


def chain_document(groups, starts=(0.0, 1.5, 3.0)):
    frames, tracks = [], {}
    for track_id, group, start in zip(range(1, len(groups) + 1), groups, starts):
        for timestamp in (start, start + 0.1):
            frames.append([timestamp, [[1, 10, 10, 30, 70, 0.95, track_id]]])
        tracks[str(track_id)] = {
            "start": start, "end": start + 0.1, "frames": 2,
            "group": group, "color_lab": [100, 120, 130],
        }
    return {"fps": 10, "frames": frames, "tracks": tracks}


class StitchTeamIntegrityTest(unittest.TestCase):
    def assert_consistent_groups(self, doc, mapping):
        for new_id in set(mapping.values()):
            groups = {doc["tracks"][str(track_id)]["group"] for track_id, target in mapping.items()
                      if target == new_id} - {"unsure"}
            self.assertLessEqual(len(groups), 1)

    def test_unsure_track_cannot_bridge_opposing_teams_in_either_cost_order(self):
        for starts in ((0.0, 1.0, 2.0), (0.0, 1.0, 1.8)):
            with self.subTest(starts=starts):
                doc = chain_document((0, "unsure", 1), starts)
                mapping, _, links = stitch_tracks.stitch(doc)
                self.assert_consistent_groups(doc, mapping)
                self.assertNotEqual(mapping[1], mapping[3])
                self.assertEqual(len(links), 1)

    def test_opposing_components_cannot_join_through_two_unsure_endpoints(self):
        doc = chain_document((0, "unsure", "unsure", 1), (0.0, 0.6, 2.6, 3.2))
        mapping, _, links = stitch_tracks.stitch(doc)
        self.assert_consistent_groups(doc, mapping)
        self.assertEqual(len(links), 2)

    def test_same_team_can_still_join_through_unsure(self):
        doc = chain_document((0, "unsure", 0))
        original = deepcopy(doc)
        mapping, _, links = stitch_tracks.stitch(doc)
        self.assertEqual(len(set(mapping.values())), 1)
        self.assertEqual(len(links), 2)
        rebuilt = stitch_tracks.rebuild(doc, mapping)
        self.assertEqual(rebuilt["tracks"]["1"]["group"], 0)
        self.assertEqual(rebuilt["tracks"]["1"]["frames"], 6)
        self.assertEqual(doc, original)

    def test_all_unsure_chain_remains_joinable(self):
        doc = chain_document(("unsure", "unsure", "unsure"))
        mapping, _, links = stitch_tracks.stitch(doc)
        self.assertEqual(len(set(mapping.values())), 1)
        self.assertEqual(len(links), 2)
        self.assertEqual(stitch_tracks.rebuild(doc, mapping)["tracks"]["1"]["group"], "unsure")

    def test_direct_opposing_teams_remain_separate(self):
        doc = chain_document((0, 1))
        mapping, _, links = stitch_tracks.stitch(doc)
        self.assertEqual(len(set(mapping.values())), 2)
        self.assertEqual(links, [])

    def test_rebuild_rejects_preexisting_conflicting_map_without_mutating_input(self):
        doc = chain_document((0, "unsure", 1))
        original = deepcopy(doc)
        with self.assertRaisesRegex(ValueError, "conflicting known team"):
            stitch_tracks.rebuild(doc, {1: 1, 2: 1, 3: 1})
        self.assertEqual(doc, original)


if __name__ == "__main__":
    unittest.main()
