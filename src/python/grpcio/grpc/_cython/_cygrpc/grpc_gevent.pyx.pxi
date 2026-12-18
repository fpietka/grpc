# Copyright 2018 gRPC authors.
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
# distutils: language=c++

from libc cimport string
from cython.operator cimport dereference

from cpython cimport Py_INCREF, Py_DECREF

import errno
import sys

gevent_hub = None
g_gevent_hub = None
g_gevent_pool = None
g_gevent_threadpool = None
g_gevent_activated = False


def _spawn_greenlet_threadsafe(cb, args):
  # Called from gRPC core threads (e.g. for call credentials plugins). Hand the
  # callback to the hub's loop directly: going through the hub threadpool would
  # deadlock once every threadpool thread is waiting on a call result.
  g_gevent_hub.loop.run_callback_threadsafe(g_gevent_pool.spawn, cb, *args)


def init_grpc_gevent():
  # Lazily import gevent
  global gevent_hub
  global g_gevent_hub
  global g_gevent_threadpool
  global g_gevent_activated
  global g_interrupt_check_period_ms
  global g_gevent_pool

  import gevent
  import gevent.pool

  gevent_hub = gevent.hub
  g_gevent_hub = gevent_hub.get_hub()
  g_gevent_threadpool = g_gevent_hub.threadpool

  g_gevent_activated = True
  g_interrupt_check_period_ms = 2000

  g_gevent_pool = gevent.pool.Group()

  set_async_callback_func(_spawn_greenlet_threadsafe)
