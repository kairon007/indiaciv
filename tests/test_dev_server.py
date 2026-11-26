"""The dev server: a burst of parallel requests must all be answered, and idle sockets must not pin threads.

Nothing else in the suite starts the dev server, so the fix that made it survive a burst (a deeper listen queue)
could revert silently. These tests start the real server on an ephemeral port and drive it over real sockets.
"""

import http.client
import socket
import threading
import time
import unittest

from pipeline.__main__ import _DevHandler, dev_server

BURST = 30
PATHS = ("/index.html", "/js/main.js")


class _QuietHandler(_DevHandler):
    """The shipped handler with the per-request log silenced, so the suite's output stays readable."""

    def log_message(self, fmt, *args):  # noqa: A003 - the name is the stdlib's
        pass


class _FastTimeoutHandler(_QuietHandler):
    """The shipped handler with a one-second idle timeout: the same code path, fast enough for a test."""

    timeout = 1


class DevServerTest(unittest.TestCase):
    def setUp(self):
        self.srv = self._start(dev_server(port=0, handler=_QuietHandler))
        self.port = self.srv.server_address[1]

    def tearDown(self):
        self._stop(self.srv)

    # --- helpers -----------------------------------------------------------------------------------------------

    def _start(self, srv):
        # block_on_close would make server_close() wait for every handler thread: an idle keep-alive connection
        # would hold the test open. The threads are daemons, so letting them go is safe here.
        srv.block_on_close = False
        thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        srv._test_thread = thread
        return srv

    def _stop(self, srv):
        if getattr(srv, "_test_stopped", False):
            return
        srv._test_stopped = True
        srv.shutdown()
        srv._test_thread.join(timeout=5)
        srv.server_close()

    def _get(self, path="/index.html"):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            resp.read()
            return resp.status
        finally:
            conn.close()

    # --- tests -------------------------------------------------------------------------------------------------

    def test_a_burst_of_parallel_requests_is_answered(self):
        """30 simultaneous requests (a page's worth of modules): every one of them must get a 200."""
        results = [None] * BURST
        barrier = threading.Barrier(BURST)

        def hit(i):
            barrier.wait(timeout=10)  # all the connections go out at once, like a browser's module burst
            try:
                results[i] = self._get(PATHS[i % len(PATHS)])
            except Exception as exc:  # noqa: BLE001 - the failure is the assertion's business
                results[i] = repr(exc)

        threads = [threading.Thread(target=hit, args=(i,)) for i in range(BURST)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20)
        self.assertFalse([t for t in threads if t.is_alive()], "a request thread hung")
        bad = [(i, r) for i, r in enumerate(results) if r != 200]
        self.assertEqual(bad, [], "every request in the burst must be answered with 200")

    def test_the_server_still_answers_after_the_burst(self):
        """A burst must not leave the server wedged."""
        for i in range(BURST):
            self._get(PATHS[i % len(PATHS)])
        self.assertEqual(self._get("/index.html"), 200)

    def test_keep_alive_serves_a_second_request_on_the_same_connection(self):
        """The idle timeout must not cut a connection the browser is still using."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(conn.close)
        for _ in range(2):
            conn.request("GET", "/index.html")
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 200)

    def test_an_idle_keep_alive_connection_is_closed(self):
        """An idle connection is closed by the handler's timeout, so its thread is released."""
        srv = self._start(dev_server(port=0, handler=_FastTimeoutHandler))
        port = srv.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request("GET", "/index.html")
            resp = conn.getresponse()
            resp.read()
            self.assertEqual(resp.status, 200)
            # The server keeps the socket open (HTTP/1.1), but not forever: recv() sees the close as EOF.
            conn.sock.settimeout(10)
            self.assertEqual(conn.sock.recv(1), b"", "the server must close an idle keep-alive connection")
        finally:
            conn.close()
            self._stop(srv)

    def test_the_shipped_handler_has_an_idle_timeout(self):
        """The idle timeout is the fix: without it every idle connection pins a thread."""
        self.assertGreater(_DevHandler.timeout, 0, "the dev handler needs an idle timeout")

    def test_stopping_the_server_frees_the_port(self):
        """Nothing is left listening once the server is stopped."""
        port = self.port
        self._stop(self.srv)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=2).close()
        # And the port is free again right away, not after a lingering timeout.
        time.sleep(0.1)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=2).close()


if __name__ == "__main__":
    unittest.main()
