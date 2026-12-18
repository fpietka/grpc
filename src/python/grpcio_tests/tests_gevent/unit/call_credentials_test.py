# Copyright 2026 The gRPC Authors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import subprocess
import sys
import unittest

import gevent
import grpc

_ECHO_METHOD = "/grpc.testing.Echo/Echo"
_THREADPOOL_SIZE = 4

# The server runs in its own process so that it does not compete with the
# client for gevent threadpool threads.
_SERVER_SCRIPT = """
from concurrent import futures
import sys

import grpc

server = grpc.server(futures.ThreadPoolExecutor(max_workers=32))
echo = grpc.unary_unary_rpc_method_handler(lambda request, context: request)
server.add_generic_rpc_handlers(
    (grpc.method_handlers_generic_handler("grpc.testing.Echo", {"Echo": echo}),)
)
port = server.add_secure_port("localhost:0", grpc.local_server_credentials())
server.start()
print(port, flush=True)
server.wait_for_termination()
"""


class _StaticTokenPlugin(grpc.AuthMetadataPlugin):
    def __call__(self, context, callback):
        callback((("authorization", "Bearer token"),), None)


class CallCredentialsTest(unittest.TestCase):
    def setUp(self):
        self._server = subprocess.Popen(
            [sys.executable, "-c", _SERVER_SCRIPT],
            stdout=subprocess.PIPE,
            text=True,
        )
        port = int(self._server.stdout.readline())
        credentials = grpc.composite_channel_credentials(
            grpc.local_channel_credentials(),
            grpc.metadata_call_credentials(_StaticTokenPlugin()),
        )
        self._channel = grpc.secure_channel(f"localhost:{port}", credentials)
        self._echo = self._channel.unary_unary(_ECHO_METHOD)
        self._echo(b"warm-up", timeout=10, wait_for_ready=True)

        threadpool = gevent.get_hub().threadpool
        self._original_threadpool_maxsize = threadpool.maxsize
        threadpool.maxsize = _THREADPOOL_SIZE

    def tearDown(self):
        gevent.get_hub().threadpool.maxsize = self._original_threadpool_maxsize
        self._channel.close()
        self._server.kill()
        self._server.wait()

    def test_concurrent_calls_exceeding_threadpool_size(self):
        calls = [
            gevent.spawn(self._echo, b"ping", timeout=5)
            for _ in range(3 * _THREADPOOL_SIZE)
        ]
        gevent.joinall(calls)

        self.assertEqual([b"ping"] * len(calls), [call.get() for call in calls])


if __name__ == "__main__":
    unittest.main(verbosity=2)
