"""
Epoch marker writer — UNFINISHED.

Intended to log epoch metadata (start time, end time, label) to a separate
CSV file. This was planned but never fully integrated into the capture
pipeline.

.. note::
    This class is NOT currently imported or used anywhere. It is kept for
    future development.
"""

import CSV_writer


class EpochWriter(CSV_writer.CSVWRiter):
    """
    Writes epoch-boundary metadata to a CSV file.

    Extends ``CSVWRiter`` with columns:
        ``epoch_id``, ``start_time``, ``end_time``, ``label``

    To use, create an instance and call ``mark_epoch()`` at epoch boundaries::

        writer = EpochWriter("epochs.csv")
        writer.open_csv()
        writer.mark_epoch(1, t_start, t_end, "active")
    """

    def __init__(self, filepath):
        super().__init__(
            filepath, fields=["epoch_id", "start_time", "end_time", "label"]
        )

    def mark_epoch(self, epoch_id, start_time, end_time, label):
        """
        Record an epoch boundary.

        Args:
            epoch_id (int): Epoch number.
            start_time (float): Unix timestamp of epoch start.
            end_time (float): Unix timestamp of epoch end.
            label (str): Epoch label (e.g. ``"active"``, ``"rest"``).
        """
        self.write_row(
            {
                "epoch_id": epoch_id,
                "start_time": start_time,
                "end_time": end_time,
                "label": label,
            }
        )
        # TODO: send epoch signal to fNIRS
