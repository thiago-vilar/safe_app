import unittest, tempfile, time, threading, os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone
from devices import endpoint, Camera
from video import Feed, play_request
import av


class Simulator(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "video/MP2T")
        self.end_headers()
        self.wfile.write(self.server.movie)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        url = f"http://127.0.0.1:{self.server.server_port}/"
        answers = {
            "GetCapabilities": "".join(
                f"<{k}><XAddr>{url}</XAddr></{k}>"
                for k in ["Media", "Recording", "Replay"]
            ),
            "GetProfiles": '<Profiles token="1"><Name>Jardim</Name></Profiles>',
            "GetStreamUri": "<Uri>rtsp://0.0.0.0:554/live</Uri>",
            "GetRecordings": "<RecordingItem><RecordingToken>SD1</RecordingToken></RecordingItem>",
            "GetReplayUri": "<Uri>rtsp://127.0.0.1/replay</Uri>",
        }
        data = next(v for k, v in answers.items() if "<m:" + k + ">" in body)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f"<Envelope><Body>{data}</Body></Envelope>".encode())


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.TemporaryDirectory()
        cls.path = Path(cls.root.name)
        f = cls.path / "movie.ts"
        with av.open(str(f), "w", format="mpegts") as out:
            v = out.add_stream("libx264", rate=15)
            v.cctx.width = 320
            v.cctx.height = 180
            v.cctx.pix_fmt = "yuv420p"
            v.cctx.options = {"preset": "ultrafast", "bf": "0"}
            for _ in range(35):
                image = av.VideoFrame(320, 180, "yuv420p")
                for plane in image.planes:
                    plane.update(bytes([100]) * plane.buffer_size)
                out.mux(v.encode(image))
            out.mux(v.encode(None))
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Simulator)
        cls.server.movie = f.read_bytes()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.root.cleanup()

    def test_channels(self):
        cam = Camera(self.url, "local", "test")
        self.assertEqual(cam.list_sources()[0][1], "rtsp://127.0.0.1:554/live")
        self.assertEqual(cam.list_sources(True)[0][1], "rtsp://127.0.0.1/replay")

    def test_local(self):
        for bad in ["file:///abc", "rtsp://user:pw@192.168.1.5", "http://8.8.8.8/"]:
            with self.assertRaises(ValueError):
                endpoint(bad)

    def test_range(self):
        msg = play_request(
            b"PLAY rtsp://camera RTSP/1.0\r\nRange: npt=0-\r\n\r\n",
            datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        self.assertIn(b"Range: clock=20260101T000000Z-", msg)
        self.assertNotIn(b"npt", msg)

    def test_four(self):
        jobs = [
            Feed(dict(url=self.url, record=True), self.path / str(i)) for i in range(4)
        ]
        for j in jobs:
            j.start()
        try:
            for _ in range(50):
                if all(j.image for j in jobs):
                    break
                time.sleep(0.05)
        finally:
            for j in jobs:
                j.stop.set()
                j.join(3)
        for j in jobs:
            self.assertIsNotNone(j.image, j.state)
            self.assertFalse(j.error)
            p = next(j.folder.glob("*.mkv"))
            with av.open(str(p)) as movie:
                self.assertGreater(len(list(movie.decode(video=0))), 20)
        player = Feed(dict(url=str(p), file=True))
        player.start()
        player.join(6)
        self.assertIsNotNone(player.image, player.state)

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_vault(self):
        from storage import protect

        self.assertEqual(protect(protect(b"example", True), False), b"example")
