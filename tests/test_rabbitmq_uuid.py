"""Regression test for UUID values in RabbitMQ additional metadata.

Kombu JSON-encodes uuid.UUID objects with a tagged form and restores them as
UUID instances on consume. The S3 upload path must write those UUIDs as plain
strings so the backend can parse the file with a standard JSON parser.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

from kombu.serialization import dumps, loads

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# The alignment stack is not needed for this path and must not be imported.
for _name in ("requests", "torch", "pydub", "ctc_forced_aligner"):
    if importlib.util.find_spec(_name) is None:
        sys.modules[_name] = MagicMock()

from modes.rabbitmq import QueueInfo, S3Config, callback  # noqa: E402


USER_ID = "01a2a761-2c9f-74ce-bf89-038eaff9e01e"
WORD_IDS = [
    "01a2a765-6a84-7090-ae7f-5fb5f7fdad29",
    "01a2a765-6a84-7090-ae7f-5fb5f7fdad30",
]
ALIGNMENT_RESULTS = [
    {"word": "بسم", "start": 0.12, "end": 0.45, "score": 0.98},
    {"word": "الله", "start": 0.46, "end": 0.91, "score": 0.97},
]


def _celery_body(additional):
    return [
        ["https://example.com/audio.mp3", "بسم الله", additional],
        {},
        {"callbacks": None, "errbacks": None, "chain": None, "chord": None},
    ]


def _kombu_round_trip(body):
    content_type, encoding, data = dumps(body, serializer="json")
    return loads(data, content_type, encoding), data


class RabbitMQUuidSerializationTest(unittest.TestCase):
    def setUp(self):
        self.task_queue = QueueInfo(
            name="forced_alignment_result",
            exchange="forced_alignment_result",
            routing_key="forcedalignment_result.processing",
            celery_task_name="forced-alignment-result",
        )
        self.s3_config = S3Config(
            bucket="forced-alignment",
            prefix="",
            region="us-east-1",
        )
        self.additional = {
            "recitation_id": "01a2a771-0dd8-7030-907c-95786793cc02",
            "surah_id": "01a2a765-682e-730e-b2ab-3fdad573051b",
            "file_s3_id": "b178285d-da73-49f6-8882-af196fc688ea",
            "word_ids": list(WORD_IDS),
            "user_id": uuid.UUID(USER_ID),
        }

    def test_uuid_user_id_survives_kombu_round_trip_and_uploads_plain_json(self):
        decoded, encoded = _kombu_round_trip(_celery_body(self.additional))
        encoded_text = encoded if isinstance(encoded, str) else encoded.decode("utf-8")

        self.assertIn('"__type__": "uuid"', encoded_text)
        self.assertIsInstance(decoded[0][2]["user_id"], uuid.UUID)
        self.assertEqual(str(decoded[0][2]["user_id"]), USER_ID)

        uploaded = {}
        s3_client = MagicMock()

        def capture_put_object(**kwargs):
            uploaded.update(kwargs)

        s3_client.put_object.side_effect = capture_put_object
        producer = MagicMock()
        message = MagicMock()

        with (
            patch("modes.rabbitmq.align_audio", return_value=ALIGNMENT_RESULTS) as align,
            patch("modes.rabbitmq._get_s3_client", return_value=s3_client),
        ):
            callback(producer, decoded, message, self.task_queue, self.s3_config)

        align.assert_called_once_with("https://example.com/audio.mp3", "بسم الله")
        message.ack.assert_called_once_with()
        message.reject.assert_not_called()
        s3_client.put_object.assert_called_once()
        self.assertEqual(uploaded["ACL"], "public-read")
        self.assertEqual(uploaded["ContentType"], "application/json")

        body = uploaded["Body"]
        if isinstance(body, bytes):
            body = body.decode("utf-8")
        payload = json.loads(body)

        self.assertEqual(set(payload), {"results", "additional"})
        self.assertEqual(payload["results"], ALIGNMENT_RESULTS)
        self.assertEqual(len(payload["results"]), len(WORD_IDS))
        for item in payload["results"]:
            self.assertIsInstance(item["start"], (int, float))
            self.assertIsInstance(item["end"], (int, float))
            self.assertNotIsInstance(item["start"], bool)
            self.assertNotIsInstance(item["end"], bool)

        additional = payload["additional"]
        self.assertEqual(
            list(additional),
            ["recitation_id", "surah_id", "file_s3_id", "word_ids", "user_id"],
        )
        self.assertEqual(additional["word_ids"], WORD_IDS)
        self.assertEqual(additional["user_id"], USER_ID)
        self.assertIsInstance(additional["user_id"], str)
        self.assertNotIn("__type__", body)
        self.assertNotIn("__value__", body)

        producer.publish.assert_called_once()
        published_body = producer.publish.call_args[0][0]
        self.assertEqual(len(published_body[0]), 1)
        s3_url = published_body[0][0]
        self.assertIsInstance(s3_url, str)
        self.assertTrue(
            s3_url.startswith("https://forced-alignment.s3.us-east-1.amazonaws.com/")
        )
        self.assertTrue(s3_url.endswith(".json"))

    def test_unsupported_additional_types_still_fail(self):
        additional = dict(self.additional)
        additional["user_id"] = USER_ID
        decoded, _ = _kombu_round_trip(_celery_body(additional))
        decoded[0][2]["unsupported"] = object()

        producer = MagicMock()
        message = MagicMock()
        s3_client = MagicMock()

        with (
            patch("modes.rabbitmq.align_audio", return_value=ALIGNMENT_RESULTS),
            patch("modes.rabbitmq._get_s3_client", return_value=s3_client),
        ):
            callback(producer, decoded, message, self.task_queue, self.s3_config)

        s3_client.put_object.assert_not_called()
        message.ack.assert_not_called()
        message.reject.assert_called_once_with(requeue=False)
        producer.publish.assert_not_called()


if __name__ == "__main__":
    unittest.main()
