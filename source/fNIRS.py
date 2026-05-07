"""
fNIRS marker stream via Lab Streaming Layer (LSL / pylsl).

Creates a ``"Trigger"`` StreamOutlet that can push integer markers to any
LSL-connected receiver (e.g. the NIRx Aurora / NIRStar software). The last
sent marker is cached so that the CSV pipeline can log the current epoch label.
"""

import time

from pylsl import StreamInfo, StreamOutlet


class fNIRS:
    """
    Pushes integer marker values over LSL and caches the current marker for CSV logging.

    Usage::

        fnirs = fNIRS()
        fnirs.send_markers(1)   # pushes 1 over LSL
        reading = fnirs.read()  # returns {"data": {"epoch": 1}, ...}
    """

    def __init__(self):
        """Create an LSL StreamOutlet named ``"Trigger"`` with a single int32 channel."""
        self.name = "fnirs"
        self.info = StreamInfo(
            name="Trigger",
            type="Markers",
            channel_count=1,
            channel_format="int32",
            source_id="Example",
        )
        self.outlet = StreamOutlet(self.info)
        self.current_marker = None

    def send_markers(self, marker):
        """
        Push a marker value over LSL and cache it locally.

        Args:
            marker (int): The marker to send (e.g. 1, 2, ... for active epochs, 0 for rest).
        """
        self.outlet.push_sample(x=[marker])
        self.current_marker = marker

    def read(self):
        """
        Return the last sent marker as a sensor reading for CSV logging.

        Returns:
            dict: With keys ``timestamp``, ``data`` (containing ``epoch``), and ``source``.
            Returns epoch=0 if no marker has been sent yet.
        """
        epoch_marker = self.current_marker if self.current_marker is not None else 0
        return {
            "timestamp": time.time(),
            "data": {"epoch": epoch_marker},
            "source": self.name,
        }


if __name__ == "__main__":
    f = fNIRS()
    while True:
        entered = input("press enter to send marker or exit to exit: ")
        if entered == "exit":
            break
        else:
            f.send_markers(0)
