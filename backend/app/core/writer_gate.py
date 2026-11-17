"""Bounded priority for short, durable printer writes without starving POS writes."""
import asyncio
from collections import deque


class SQLiteWriterGate:
    def __init__(self, priority_burst=4):
        self._locked = False
        self._normal = deque()
        self._priority = deque()
        self._priority_streak = 0
        self._priority_burst = priority_burst

    async def acquire(self, *, priority=False):
        if not self._locked:
            self._locked = True
            self._priority_streak = 0
            return True
        future = asyncio.get_running_loop().create_future()
        (self._priority if priority else self._normal).append(future)
        try:
            await future
            return True
        except BaseException:
            # Cancellation after a granted handoff must pass ownership onward.
            if future.done() and not future.cancelled():
                self.release()
            else:
                future.cancel()
            raise

    def release(self):
        if not self._locked:
            raise RuntimeError('Writer gate is not acquired')
        for queue in (self._normal, self._priority):
            while queue and queue[0].done():
                queue.popleft()
        if self._priority and (not self._normal or self._priority_streak < self._priority_burst):
            future = self._priority.popleft()
            self._priority_streak += 1
        elif self._normal:
            future = self._normal.popleft()
            self._priority_streak = 0
        else:
            self._locked = False
            self._priority_streak = 0
            return
        # Keep the gate reserved until this waiter resumes; no newcomer can barge.
        future.set_result(True)

    def locked(self):
        return self._locked
