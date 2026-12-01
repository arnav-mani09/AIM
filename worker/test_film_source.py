"""Offline source-binding contracts; run with python3 -m unittest worker.test_film_source -v."""

import ast
import gzip
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


def worker_functions():
    path = Path(__file__).with_name("film_worker.py")
    tree = ast.parse(path.read_text(), filename=str(path))
    names = {"_find_film", "_make_events", "make_events"}
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            node.decorator_list = []
            nodes.append(node)
        elif isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "VIDEO_EXTENSIONS"
            for target in node.targets
        ):
            nodes.append(node)
    namespace = dict(Path=Path, json=json, os=os, tempfile=tempfile, time=time)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return namespace


def listing(*keys, **metadata):
    return {"Contents": [{"Key": key} for key in keys], **metadata}


class FilmDiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.worker = worker_functions()
        self.r2 = Mock()

    def discover(self, tracks, pages):
        self.r2.list_objects_v2.side_effect = pages
        return self.worker["_find_film"](self.r2, "films", tracks)

    def test_modern_and_legacy_tracks(self):
        for tracks in ("team/game.tracks-model.v2-fast.json.gz", "team/game.tracks.json"):
            with self.subTest(tracks=tracks):
                self.assertEqual(self.discover(tracks, [listing("team/game.mp4")]), "team/game.mp4")
                self.r2.list_objects_v2.assert_called_with(Bucket="films", Prefix="team/game.")

    def test_last_tracks_suffix_preserves_source_dots_and_hyphens(self):
        stem = "team.tracks-old/game.tracks-archive.v1-final"
        for suffix in (".tracks-model.v2-fast.json.gz", ".tracks.json"):
            with self.subTest(suffix=suffix):
                self.assertEqual(self.discover(stem + suffix, [listing(stem + ".MOV")]), stem + ".MOV")
                self.r2.list_objects_v2.assert_called_with(Bucket="films", Prefix=stem + ".")

    def test_only_exact_stem_and_supported_extensions(self):
        for extension in self.worker["VIDEO_EXTENSIONS"]:
            with self.subTest(extension=extension):
                source = "team/game" + extension.upper()
                self.assertEqual(self.discover("team/game.tracks-v1.json.gz", [listing(
                    "team/game.other.mp4", "team/game.mp4.backup.mov", "team/game.webm", source,
                )]), source)

    def test_proxy_marker_in_source_name_is_not_an_exclusion(self):
        source = "team/game.proxy-archive.mp4"
        self.assertEqual(self.discover("team/game.proxy-archive.tracks-v1.json.gz", [listing(source)]), source)

    def test_similar_prefixes_do_not_count_as_originals_or_proxies(self):
        keys = ("team/game.extra.mp4", "team/game.proxy-other.mp4", "team/game.extra.proxy-720p.mp4")
        self.assertIsNone(self.discover("team/game.tracks-v1.json.gz", [listing(*keys)]))

    def test_exact_proxy_is_fallback_only(self):
        proxy = "team/game.proxy-720p.mp4"
        tracks = "team/game.tracks-v1.json.gz"
        self.assertEqual(self.discover(tracks, [listing("team/game.other.mp4", proxy)]), proxy)
        self.assertEqual(self.discover(tracks, [listing(proxy, "team/game.mov")]), "team/game.mov")

    def test_unsupported_track_names_abstain_without_listing(self):
        for tracks in ("team/game.json", "team/game.tracks-v1.json", "team/game.tracks.json.gz",
                       "team/game.tracks-.json.gz", ".tracks-v1.json.gz", ".tracks.json"):
            with self.subTest(tracks=tracks):
                self.assertIsNone(self.discover(tracks, [listing("team/game.mp4")]))
        self.r2.list_objects_v2.assert_not_called()

    def test_empty_or_missing_contents(self):
        for page in ({}, listing()):
            with self.subTest(page=page):
                self.assertIsNone(self.discover("team/game.tracks-v1.json.gz", [page]))

    def test_later_page_original_beats_early_proxy(self):
        pages = [listing("team/game.proxy-720p.mp4", IsTruncated=True, NextContinuationToken="next"),
                 listing(IsTruncated=True, NextContinuationToken="last"), listing("team/game.mp4")]
        self.assertEqual(self.discover("team/game.tracks-v1.json.gz", pages), "team/game.mp4")
        self.assertEqual(self.r2.list_objects_v2.call_args_list, [
            unittest.mock.call(Bucket="films", Prefix="team/game."),
            unittest.mock.call(Bucket="films", Prefix="team/game.", ContinuationToken="next"),
            unittest.mock.call(Bucket="films", Prefix="team/game.", ContinuationToken="last"),
        ])

    def test_multiple_originals_abstain_even_with_proxy_and_across_pages(self):
        for pages in ([listing("team/game.mp4", "team/game.MOV", "team/game.proxy-720p.mp4")],
                      [listing("team/game.mp4", IsTruncated=True, NextContinuationToken="next"),
                       listing("team/game.MOV", "team/game.proxy-720p.mp4")]):
            with self.subTest(pages=pages):
                self.assertIsNone(self.discover("team/game.tracks-v1.json.gz", pages))

    def test_incomplete_or_repeated_pagination_abstains(self):
        for pages in ([listing("team/game.mp4", IsTruncated=True)],
                      [listing("team/game.mp4", IsTruncated=True, NextContinuationToken="next"),
                       listing(IsTruncated=True, NextContinuationToken="next")]):
            with self.subTest(pages=pages):
                self.assertIsNone(self.discover("team/game.tracks-v1.json.gz", pages))

    def test_proxy_on_later_page_and_duplicate_original_keys(self):
        for pages, expected in (([listing(IsTruncated=True, NextContinuationToken="next"),
                                  listing("team/game.proxy-720p.mp4")], "team/game.proxy-720p.mp4"),
                                ([listing("team/game.mp4", IsTruncated=True, NextContinuationToken="next"),
                                  listing("team/game.mp4")], "team/game.mp4")):
            with self.subTest(pages=pages):
                self.assertEqual(self.discover("team/game.tracks-v1.json.gz", pages), expected)


class EventSourceContractTest(unittest.TestCase):
    def setUp(self):
        self.worker = worker_functions()
        self.r2 = Mock()
        self.worker["_r2"] = lambda: self.r2
        self.discovery = Mock(return_value=None)
        self.worker["_find_film"] = self.discovery
        self.doc = {"frames": [[0.0]], "frame_size": [1920, 1080]}
        self.build = Mock(side_effect=self.build_events)
        self.shot_events = SimpleNamespace(build_events=self.build)
        self.video_bytes = None
        self.video_path = None
        self.r2.download_file.side_effect = self.download

    def download(self, bucket, key, destination):
        Path(destination).write_bytes(b"synthetic film placeholder")
        self.video_path = Path(destination)

    def build_events(self, doc, valley, opponent, video):
        self.assertEqual((doc, valley, opponent), (self.doc, "white", "blue"))
        if video:
            self.video_bytes = Path(video).read_bytes()
        return {"events": [], "box_score": {"unchanged": True}}

    def run_events(self, tracks="team/game.tracks-v1.json.gz", film_key=None):
        body = json.dumps(self.doc).encode()
        self.r2.get_object.return_value = {"Body": io.BytesIO(gzip.compress(body) if tracks.endswith(".gz") else body)}
        with patch.dict(os.environ, {"R2_BUCKET": "films"}), patch.dict(sys.modules, {"shot_events": self.shot_events}), patch.object(sys, "path", list(sys.path)):
            return self.worker["_make_events"](tracks, "white", "blue", film_key=film_key)

    def test_explicit_source_skips_discovery_and_reaches_builder(self):
        source = "other/authoritative.source.MOV"
        result = self.run_events(film_key=source)
        self.discovery.assert_not_called()
        self.r2.list_objects_v2.assert_not_called()
        self.r2.download_file.assert_called_once_with("films", source, str(self.video_path))
        self.assertEqual(self.video_path.name, "film.MOV")
        self.assertEqual(self.build.call_args.args[3], str(self.video_path))
        self.assertEqual(self.video_bytes, b"synthetic film placeholder")
        self.assertEqual(result["film_key"], source)
        self.assertFalse(self.video_path.exists())
        upload = self.r2.put_object.call_args.kwargs
        self.assertEqual((upload["Bucket"], upload["Key"], upload["ContentType"]),
                         ("films", "team/game.tracks-v1.events.json", "application/json"))
        self.assertEqual(json.loads(upload["Body"])["film_key"], source)

    def test_no_film_keeps_legacy_and_modern_output_contracts(self):
        for tracks, events_key in (("team/game.tracks-v1.json.gz", "team/game.tracks-v1.events.json"),
                                   ("team/game.tracks.json", "team/game.tracks.events.json")):
            with self.subTest(tracks=tracks):
                result = self.run_events(tracks=tracks)
                self.discovery.assert_called_with(self.r2, "films", tracks)
                self.assertIsNone(self.build.call_args.args[3])
                self.assertIsNone(result["film_key"])
                self.assertEqual(result["events_key"], events_key)
                self.assertEqual(result["box_score"], {"unchanged": True})
                self.assertEqual(set(result["timings_seconds"]), {"film_download", "total"})
        self.r2.download_file.assert_not_called()

    def test_discovered_source_reaches_download_and_builder(self):
        self.discovery.return_value = "team/game.mp4"
        result = self.run_events()
        self.r2.download_file.assert_called_once_with("films", "team/game.mp4", str(self.video_path))
        self.assertEqual(self.build.call_args.args[3], str(self.video_path))
        self.assertEqual(result["film_key"], "team/game.mp4")

    def test_partial_download_failure_never_reaches_builder_or_rediscovery(self):
        def fail_download(bucket, key, destination):
            self.download(bucket, key, destination)
            raise OSError("synthetic interrupted download")

        self.r2.download_file.side_effect = fail_download
        result = self.run_events(film_key="explicit.mp4")
        self.discovery.assert_not_called()
        self.assertIsNone(self.build.call_args.args[3])
        self.assertIsNone(result["film_key"])
        self.assertFalse(self.video_path.exists())
        self.r2.put_object.assert_called_once()

    def test_discovery_failure_keeps_no_film_fallback(self):
        self.discovery.side_effect = OSError("synthetic listing failure")
        result = self.run_events()
        self.assertIsNone(self.build.call_args.args[3])
        self.assertIsNone(result["film_key"])
        self.r2.download_file.assert_not_called()

    def test_actual_discovery_abstentions_keep_no_film_fallback(self):
        self.worker["_find_film"] = worker_functions()["_find_film"]
        cases = (
            ("team/game.tracks.json", [listing("team/game.extra.mp4")]),
            ("team/game.tracks-v1.json.gz", [listing("team/game.mp4", "team/game.MOV", "team/game.proxy-720p.mp4")]),
            ("team/game.tracks-v1.json.gz", [listing("team/game.mp4", IsTruncated=True)]),
            ("team/game.tracks-v1.json.gz", [listing("team/game.mp4", IsTruncated=True, NextContinuationToken="next"),
                                            OSError("synthetic later-page failure")]),
        )
        for tracks, pages in cases:
            with self.subTest(tracks=tracks, pages=pages):
                self.r2.list_objects_v2.side_effect = pages
                result = self.run_events(tracks=tracks)
                self.assertIsNone(self.build.call_args.args[3])
                self.assertIsNone(result["film_key"])
        self.r2.download_file.assert_not_called()

    def test_actual_discovery_downloads_original_from_later_page(self):
        self.worker["_find_film"] = worker_functions()["_find_film"]
        self.r2.list_objects_v2.side_effect = [
            listing("team/game.proxy-720p.mp4", IsTruncated=True, NextContinuationToken="next"),
            listing("team/game.MOV"),
        ]
        result = self.run_events()
        self.r2.download_file.assert_called_once_with("films", "team/game.MOV", str(self.video_path))
        self.assertEqual(self.build.call_args.args[3], str(self.video_path))
        self.assertEqual(result["film_key"], "team/game.MOV")

    def test_public_worker_forwards_explicit_keyword(self):
        make = Mock(return_value={"events": []})
        init = Mock()
        sentry = Mock()
        self.worker.update(_make_events=make, _init_sentry=init)
        with patch.dict(sys.modules, {"sentry_sdk": sentry}):
            result = self.worker["make_events"]("tracks", "white", "blue", environment="test", film_key="source")
        init.assert_called_once_with("test")
        make.assert_called_once_with("tracks", "white", "blue", "source")
        self.assertEqual(result, {"events": []})


if __name__ == "__main__":
    unittest.main()
