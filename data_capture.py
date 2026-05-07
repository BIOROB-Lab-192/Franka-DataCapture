"""
Async sensor data capture and CSV writing framework.

Polls multiple sensors concurrently in an asyncio event loop, collects their
readings into a shared queue, and writes merged CSV rows in batches.

Every sensor must conform to the following interface::

    class MySensor:
        name: str                       # unique identifier used as CSV column prefix
        def read(self) -> dict:         # returns {"timestamp": float, "data": dict|scalar, "source": str}

The framework handles:
- Concurrent non-blocking polling of all sensors via ``asyncio.to_thread``
- Merging readings from different sensors into single timestamp-aligned CSV rows
- Batch writes: accumulates readings for ``batch_duration`` seconds before writing,
  keeping the CSV row count manageable at high sensor rates
- Error resilience: if a sensor fails, an error entry is enqueued and polling continues
"""

import asyncio
import time
from collections import defaultdict


class AsyncDataCapture:
    """
    Async framework that polls sensors and writes merged CSV rows in batches.

    Usage::

        capture = AsyncDataCapture(sensor_list, csv_writer, batch_duration=0.01)
        await capture.start()          # runs until stop() is called
        capture.stop()                 # signals all loops to exit
    """

    def __init__(self, sensors, csv_writer, batch_duration):
        """
        Args:
            sensors (list): List of sensor objects, each with a ``name`` attribute
                and a ``read() -> dict`` method.
            csv_writer (CSVWRiter): An instance of ``CSVWRiter`` (or compatible) used
                to write merged rows.
            batch_duration (float): Time window (seconds) for collecting readings
                before writing a single merged row. Lower values = higher temporal
                resolution but larger CSV files.
        """
        self.sensors = sensors
        self.csv_writer = csv_writer
        self.queue = asyncio.Queue(maxsize=200)
        self.last_values = defaultdict(dict)
        self.running = True
        self.batch_time = batch_duration

    async def start(self):
        """Start all sensor polling tasks and the writer task concurrently."""
        sensor_tasks = [asyncio.create_task(self._sensor_loop(s)) for s in self.sensors]
        writer_task = asyncio.create_task(self._writer_loop())
        await asyncio.gather(*sensor_tasks, writer_task)

    async def _sensor_loop(self, sensor):
        """
        Poll a single sensor continuously and push readings into the shared queue.

        Runs ``sensor.read()`` in a thread to avoid blocking the event loop.
        On failure, pushes an error dict and increments the failure counter
        (the counter is logged but currently not used for backoff).

        Args:
            sensor: Any object with a ``name`` attribute and a ``read() -> dict`` method.
        """
        failure_count = 0
        while self.running:
            try:
                # Run potentially blocking sensor.read() in a thread
                reading = await asyncio.to_thread(sensor.read)
                try:
                    self.queue.put_nowait(reading)
                except asyncio.QueueFull:
                    # If queue is full, discard the oldest item to keep data fresh
                    try:
                        _ = self.queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                    try:
                        self.queue.put_nowait(reading)
                    except asyncio.QueueFull:
                        pass
                failure_count = 0
            except Exception as e:
                failure_count += 1
                # Warn to console so unplug / failures are visible immediately
                print(f"[!] Sensor error ({sensor.name}):\n{e}")
                # Enqueue an error reading so the writer loop can react if desired
                await self.queue.put(
                    {
                        "timestamp": time.time(),
                        "data": {"error": str(e)},
                        "source": sensor.name,
                    }
                )
            # Yield control so other tasks can run
            await asyncio.sleep(0)

    async def _writer_loop(self):
        """
        Consume readings from the queue and write merged CSV rows in batches.

        The batch window works as follows:
        1. Wait for the first reading in a batch.
        2. Collect all readings arriving within the next ``batch_time`` seconds.
        3. Build a single merged row from the most recent value of each sensor.
        4. Write the row to CSV and flush.

        This keeps CSV output at a manageable rate even with high-frequency sensors.
        """
        while self.running:
            try:
                reading = await asyncio.wait_for(self.queue.get(), timeout=3)
            except asyncio.TimeoutError:
                # Timeout lets us re-check self.running and loop again
                continue

            # Record the first reading from this batch window
            src = reading["source"]
            ts = reading["timestamp"]
            self.last_values[src] = reading["data"]

            # Collect all readings within the batch window
            start_time = time.monotonic()
            end_time = start_time + self.batch_time
            while time.monotonic() < end_time:
                timeout = end_time - time.monotonic()
                if timeout <= 0:
                    break
                try:
                    next_reading = await asyncio.wait_for(
                        self.queue.get(), timeout=timeout
                    )
                    self.last_values[next_reading["source"]] = next_reading["data"]
                except asyncio.TimeoutError:
                    break

            # Build the merged row
            row = {"timestamp": ts}
            for s in self.sensors:
                val = self.last_values.get(s.name, {})
                if isinstance(val, dict):
                    for k, v in val.items():
                        row[f"{s.name}_{k}"] = v
                else:
                    row[s.name] = val

            self.csv_writer.write_row(row)

    def stop(self):
        """Signal all loops to exit on their next iteration."""
        self.running = False
