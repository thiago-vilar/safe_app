"""Check preview size, memory ownership and opt-in mobile encoding offline."""

import unittest
from pathlib import Path
from unittest.mock import patch

import av
from PySide6.QtGui import QImage

from video import Feed, preview_image


def video_frame(w, h, value=64):
    frame = av.VideoFrame(w, h, "rgb24")
    for plane in frame.planes:
        plane.update(bytes([value]) * plane.buffer_size)
    return frame


class PreviewTests(unittest.TestCase):
    def test_aspect_no_upscale_and_ownership(self):
        for w, h, expected in (
            (900, 1600, (450, 800)),
            (1600, 900, (800, 450)),
            (157, 97, (157, 97)),
        ):
            frame = video_frame(w, h)
            image = preview_image(frame, 800)
            self.assertEqual((image.width(), image.height()), expected)
            frame.planes[0].update(bytes(frame.planes[0].buffer_size))
            self.assertEqual(image.pixelColor(0, 0).red(), 64)

    def test_expanded_and_mosaic(self):
        feed = Feed({}, Path("."))
        frame = video_frame(1920, 1080)
        with patch("video.preview_time", side_effect=[1.0, 1.04, 1.2, 1.3]):
            feed._publish(frame)
            self.assertEqual(feed.image.width(), 800)
            feed.expanded.set()
            feed._publish(frame)
            self.assertEqual(feed.image.width(), 800)
            feed._publish(frame)
            self.assertEqual(feed.image.width(), 1280)
            feed.expanded.clear()
            feed._publish(frame)
            self.assertEqual(feed.image.width(), 800)
            self.assertEqual(feed.state, "1920 × 1080")

    def test_mobile_jpeg_and_opt_in(self):
        feed = Feed({}, Path("."))
        frame = video_frame(900, 1600)
        with patch("video.preview_time", side_effect=[1, 1.2, 1.35, 1.5, 1.55]):
            feed._publish(frame)
            self.assertIsNone(feed.mobile_jpeg)
            feed.mobile_enabled.set()
            feed._publish(frame)
            jpeg = feed.mobile_jpeg
            self.assertIsInstance(jpeg, bytes)
            decoded = QImage.fromData(jpeg, "JPEG")
            self.assertEqual((decoded.width(), decoded.height()), (360, 640))
            feed._publish(frame)
            self.assertIs(feed.mobile_jpeg, jpeg)
            feed._publish(frame)
            self.assertIsNot(feed.mobile_jpeg, jpeg)
            feed.mobile_enabled.clear()
            feed._publish(frame)
            self.assertIsNone(feed.mobile_jpeg)

    def test_mobile_failure_does_not_stop_desktop(self):
        feed = Feed({}, Path("."))
        feed.mobile_enabled.set()
        with patch("video.encode_mobile", side_effect=RuntimeError("JPEG unavailable")):
            feed._publish(video_frame(320, 240))
        self.assertTrue(feed.active)
        self.assertIsNotNone(feed.image)
        self.assertIsNone(feed.mobile_jpeg)
