# simple_scheduler.py

import sys
import time

try:
    import io
except ImportError:
    import uio as io


class SimpleScheduler:
    def __init__(self, max_exceptions=5, on_fatal=None, register_reporter=None,
                 max_error_reports=10):
        self._tasks = []

        self.max_exceptions = max_exceptions
        self.total_exceptions = 0
        self.consecutive_exceptions = 0
        self.fatal_active = False
        self.on_fatal = on_fatal

        self.last_error = ""
        self.last_error_time = None
        self.max_error_reports = max(1, int(max_error_reports))
        self.error_reports = []

        if register_reporter is not None:
            register_reporter("Scheduler", self.status_lines, self.error_lines)

    def add(self, run_at_ms, callback):
        self._tasks.append((run_at_ms, callback))

    def add_periodic(self, interval_ms, callback):
        def wrapper():
            try:
                callback()
                self.consecutive_exceptions = 0
            except Exception as e:
                self._record_exception(callback, e)
            finally:
                self.add(time.ticks_add(time.ticks_ms(), interval_ms), wrapper)

        self.add(time.ticks_add(time.ticks_ms(), interval_ms), wrapper)

    def _next_index(self, now_ms):
        # Raw tick values cannot be sorted numerically: they wrap at
        # TICKS_PERIOD. Compare signed ages relative to the same reference.
        # The largest age is the earliest deadline; equal ages retain FIFO.
        index = 0
        oldest_age = time.ticks_diff(now_ms, self._tasks[0][0])
        for i in range(1, len(self._tasks)):
            age = time.ticks_diff(now_ms, self._tasks[i][0])
            if age > oldest_age:
                index = i
                oldest_age = age
        return index

    def read(self):
        if not self._tasks:
            return None
        return self._tasks[self._next_index(time.ticks_ms())]

    def pop(self):
        if not self._tasks:
            return None
        return self._tasks.pop(self._next_index(time.ticks_ms()))

    def run_due(self):
        now_ms = time.ticks_ms()
        while self._tasks:
            index = self._next_index(now_ms)
            run_at_ms, callback = self._tasks[index]
            if time.ticks_diff(now_ms, run_at_ms) < 0:
                break

            self._tasks.pop(index)
            self._run_callback(callback)

    def _run_callback(self, callback):
        try:
            callback()
        except Exception as e:
            self._record_exception(callback, e)

    def _record_exception(self, callback, error):
        self.total_exceptions += 1
        self.consecutive_exceptions += 1
        name = getattr(callback, "__name__", "callback")
        self.last_error = "{} failed: {}".format(name, error)
        self.last_error_time = int(time.time())
        self._cache_exception(name, error, self.last_error_time)

        print(
            "Scheduler exception {} consecutive, {} total: {}".format(
                self.consecutive_exceptions,
                self.total_exceptions,
                self.last_error,
            )
        )
        sys.print_exception(error)

        if self.consecutive_exceptions >= self.max_exceptions:
            self.fatal_active = True
            if self.on_fatal is not None:
                try:
                    self.on_fatal()
                except Exception as fatal_e:
                    print("Scheduler fatal callback failed:", fatal_e)

    def _cache_exception(self, name, error, timestamp):
        try:
            output = io.StringIO()
            try:
                sys.print_exception(error, output)
                traceback_text = output.getvalue().rstrip()
            finally:
                output.close()

            report = "{}\nTask: {}\n{}".format(
                self._format_time(timestamp), name, traceback_text
            )
            self.error_reports.append(report)

            if len(self.error_reports) > self.max_error_reports:
                self.error_reports.pop(0)
        except Exception as cache_e:
            print("Scheduler exception cache failed:", cache_e)

    def exception_reports_text(self):
        if not self.error_reports:
            return "No cached scheduler exception reports."

        lines = [
            "Cached scheduler exception reports: {}".format(
                len(self.error_reports)
            )
        ]

        for index, report in enumerate(self.error_reports):
            lines.append("")
            lines.append(
                "--- Exception {} of {} ---".format(
                    index + 1, len(self.error_reports)
                )
            )
            lines.append(report)

        return "\r\n".join(lines)

    def clear_exception_reports(self):
        count = len(self.error_reports)
        self.error_reports = []
        return count

    def is_fatal(self):
        return self.fatal_active

    def _format_time(self, timestamp):
        if timestamp is None:
            return ""
        try:
            t = time.localtime(timestamp)
            return "{:04d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d}".format(
                t[0], t[1], t[2], t[3], t[4], t[5]
            )
        except Exception:
            return str(timestamp)

    def status_lines(self):
        return [
            "  Queued tasks: {}".format(len(self._tasks)),
            "  Fatal active: {}".format(self.fatal_active),
            "  Consecutive exceptions: {}".format(self.consecutive_exceptions),
            "  Max consecutive exceptions: {}".format(self.max_exceptions),
            "  Cached exception reports: {} of {}".format(
                len(self.error_reports), self.max_error_reports
            ),
        ]

    def error_lines(self):
        return [
            "  Total exceptions: {}".format(self.total_exceptions),
            "  Consecutive exceptions: {}".format(self.consecutive_exceptions),
            "  Last: {}".format(self.last_error),
            "  Last time: @ts:{}".format(self.last_error_time),
            "  Cached reports: {} of {}".format(
                len(self.error_reports), self.max_error_reports
            ),
        ]
