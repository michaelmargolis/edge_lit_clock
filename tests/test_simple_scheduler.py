"""Host-side regression tests for MicroPython's wrapping millisecond clock."""

import contextlib
import io
import sys
import traceback
import unittest
from unittest.mock import patch

import simple_scheduler as scheduler


class FakeTime:
    def __init__(self, period=1 << 30, now=0):
        self.period = period
        self.now = now

    def ticks_ms(self):
        return self.now % self.period

    def ticks_add(self, ticks, delta):
        return (ticks + delta) % self.period

    def ticks_diff(self, first, second):
        half = self.period // 2
        return (first - second + half) % self.period - half

    def time(self):
        return self.now // 1000

    def localtime(self, timestamp):
        return (2026, 1, 1, 0, 0, 0, 3, 1)


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeTime()
        clock_patch = patch.object(scheduler, "time", self.clock)
        clock_patch.start()
        self.addCleanup(clock_patch.stop)
        # CPython equivalent of MicroPython's sys.print_exception().
        exception_patch = patch.object(
            sys, "print_exception",
            lambda exc, stream=None: traceback.print_exception(
                type(exc), exc, exc.__traceback__, file=stream or sys.stdout
            ),
            create=True,
        )
        exception_patch.start()
        self.addCleanup(exception_patch.stop)

    def test_wrap_future_deadline_does_not_block_due_task(self):
        self.clock.now = self.clock.period - 100
        s = scheduler.SimpleScheduler()
        calls = []
        s.add(self.clock.ticks_add(self.clock.ticks_ms(), 150),
              lambda: calls.append("after wrap"))
        s.add(self.clock.ticks_add(self.clock.ticks_ms(), 20),
              lambda: calls.append("before wrap"))
        self.clock.now += 20
        s.run_due()
        self.assertEqual(calls, ["before wrap"])
        self.clock.now += 130
        s.run_due()
        self.assertEqual(calls, ["before wrap", "after wrap"])

    def test_read_pop_deadline_order_and_equal_deadline_fifo(self):
        self.clock.now = self.clock.period - 10
        s = scheduler.SimpleScheduler()
        def a():
            pass
        def b():
            pass
        def c():
            pass
        s.add(1, a)
        s.add(self.clock.period - 1, b)
        s.add(self.clock.period - 1, c)
        self.assertEqual(s.read(), (self.clock.period - 1, b))
        self.assertEqual(s.pop(), (self.clock.period - 1, b))
        self.assertEqual(s.pop(), (self.clock.period - 1, c))
        self.assertEqual(s.pop(), (1, a))
        self.assertIsNone(s.read())
        self.assertIsNone(s.pop())

    def assert_clock_tasks(self, period, start, duration):
        self.clock.period = period
        self.clock.now = start
        task_intervals = (20, 30000, 5000, 100, 1000, 1000, 1000, 500)
        s = scheduler.SimpleScheduler()
        calls = [[] for _ in task_intervals]
        for i, interval in enumerate(task_intervals):
            s.add_periodic(interval, lambda i=i: calls[i].append(self.clock.now))

        for elapsed in range(10, duration + 1, 10):
            self.clock.now = start + elapsed
            s.run_due()

        for interval, actual in zip(task_intervals, calls):
            expected = list(range(start + interval, start + duration + 1, interval))
            self.assertEqual(actual, expected, "interval {} ms".format(interval))
        self.assertIn("  Queued tasks: 8", s.status_lines())
        self.assertEqual(s.total_exceptions, 0)

    def test_real_30_bit_rollover_with_clock_task_intervals(self):
        self.assert_clock_tasks(1 << 30, (1 << 30) - 90000, 270000)

    def test_multiple_rollovers_and_different_start_phases(self):
        # 30 s Wi-Fi interval must be smaller than half the fake period.
        for phase in (0, 1230, 65000):
            with self.subTest(phase=phase):
                self.assert_clock_tasks(1 << 16, phase, 4 * (1 << 16) - 4)

    def test_overdue_tasks_oldest_first_across_wrap(self):
        self.clock.now = self.clock.period + 20
        s = scheduler.SimpleScheduler()
        calls = []
        for deadline, name in ((10, "new"), (self.clock.period - 10, "old"),
                               (30, "future"), (0, "middle")):
            s.add(deadline, lambda name=name: calls.append(name))
        s.run_due()
        self.assertEqual(calls, ["old", "middle", "new"])
        self.clock.now += 10
        s.run_due()
        self.assertEqual(calls, ["old", "middle", "new", "future"])

    def test_periodic_task_reschedules_from_completion_without_catch_up(self):
        self.clock.now = self.clock.period - 20
        s = scheduler.SimpleScheduler()
        calls = []
        def task():
            calls.append(self.clock.now)
            self.clock.now += 30
        s.add_periodic(10, task)
        self.clock.now += 10
        s.run_due()
        self.assertEqual(calls, [self.clock.period - 10])
        self.assertEqual(s.read()[0], 30)
        s.run_due()
        self.assertEqual(len(calls), 1)
        self.clock.now += 10
        s.run_due()
        self.assertEqual(calls, [self.clock.period - 10, self.clock.period + 30])

    def test_periodic_exception_is_cached_and_task_rescheduled(self):
        self.clock.now = self.clock.period - 15
        fatal = []
        s = scheduler.SimpleScheduler(max_exceptions=2, max_error_reports=1,
                                      on_fatal=lambda: fatal.append(True))
        def fail():
            raise ValueError("test error")
        s.add_periodic(10, fail)
        with contextlib.redirect_stdout(io.StringIO()):
            self.clock.now += 10
            s.run_due()
            self.clock.now += 10
            s.run_due()
        self.assertEqual(s.total_exceptions, 2)
        self.assertTrue(s.is_fatal())
        self.assertEqual(fatal, [True])
        self.assertEqual(len(s.error_reports), 1)
        self.assertIn("test error", s.exception_reports_text())
        self.assertIn("  Queued tasks: 1", s.status_lines())
        self.assertEqual(s.clear_exception_reports(), 1)


if __name__ == "__main__":
    unittest.main()
