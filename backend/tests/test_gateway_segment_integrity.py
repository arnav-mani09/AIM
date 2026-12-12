from unittest.mock import Mock, patch

from tests.test_film_processing import ProcessingFixture
from app.models import FilmSegment, GameUpload


class GatewaySegmentIntegrityTest(ProcessingFixture):
    def service(self, db=None):
        service = super().service(db)
        service.settings.model_gateway_url = "https://example.invalid/segments"
        service.settings.model_gateway_token = "synthetic"
        return service

    def fetch(self, payload):
        response = Mock()
        response.json.return_value = payload
        with patch("app.services.film_processing.httpx.post", return_value=response):
            return self.service()._fetch_model_segments(self.db.get(GameUpload, self.upload_id))

    def test_malformed_response_uses_empty_optional_result(self):
        for payload in (None, [], "private-gateway-payload", {"segments": None},
                        {"segments": {}}, {"segments": [None]}, {"segments": ["invalid"]},
                        {"segments": [{"start": 0, "end": "invalid"}]}):
            with self.subTest(payload=payload), \
                    patch("app.services.film_processing.sentry_sdk.capture_message") as capture, \
                    patch("builtins.print"):
                self.assertEqual(self.fetch(payload), [])
                self.assertNotIn("private-gateway-payload", str(capture.call_args_list))

    def test_invalid_bounds_and_metadata_reject_entire_batch(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.duration_seconds = 30
        self.db.commit()
        invalid = [{"end": 10}, {"start": 0}, {"start": -1, "end": 10}, {"start": -0.5, "end": 10},
                   {"start": 0, "end": 31}, {"start": 10, "end": 5},
                   {"start": True, "end": 10}, {"start": 0, "end": float("inf")},
                   {"start": float("nan"), "end": 10}, {"start": 0, "end": 10, "label": {}},
                   {"start": 0, "end": 10, "notes": ["invalid"]}]
        for segment in invalid:
            with self.subTest(segment=segment), patch("builtins.print"), \
                    patch("app.services.film_processing.sentry_sdk.capture_message"):
                self.assertEqual(self.fetch({"segments": [{"start": 0, "end": 5}, segment]}), [])

    def test_unknown_duration_still_enforces_database_integer_range(self):
        with patch("builtins.print"), patch("app.services.film_processing.sentry_sdk.capture_message"):
            self.assertEqual(self.fetch({"segments": [{"start": 0, "end": 2 ** 31}]}), [])

    def test_valid_aliases_integer_strings_and_fractional_truncation_preserved(self):
        result = self.fetch({"segments": [{"start_second": 1.8, "end_second": 10.9, "label": "Opening"},
                                          {"start": "12", "end": "20", "notes": "Review"}]})
        self.assertEqual(result, [{"start": 1, "end": 10, "label": "Opening", "notes": None},
                                  {"start": 12, "end": 20, "label": None, "notes": "Review"}])

    def test_malformed_optional_gateway_does_not_break_finished_film(self):
        service = self.service()
        response = Mock()
        response.json.return_value = {"segments": [{"start": 0, "end": "private-invalid-value"}]}
        with patch("app.services.film_processing.httpx.post", return_value=response), \
                patch("app.services.film_processing.sentry_sdk.capture_message"), patch("builtins.print"):
            service._finish(self.db.get(GameUpload, self.upload_id), 30)
        upload = self.db.get(GameUpload, self.upload_id)
        self.assertEqual(upload.status, "ready")
        self.assertEqual(upload.duration_seconds, 30)
        segments = self.db.query(FilmSegment).all()
        self.assertGreater(len(segments), 0)
        self.assertTrue(all(0 <= segment.start_second < segment.end_second <= 30 for segment in segments))

    def test_existing_coach_segments_are_preserved(self):
        self.db.add(FilmSegment(upload_id=self.upload_id, start_second=4, end_second=15, label="Coach segment"))
        self.db.commit()
        service = self.service()
        with patch.object(service, "_fetch_model_segments") as gateway:
            service._finish(self.db.get(GameUpload, self.upload_id), 30)
        gateway.assert_not_called()
        segment = self.db.query(FilmSegment).one()
        self.assertEqual((segment.start_second, segment.end_second, segment.label), (4, 15, "Coach segment"))
