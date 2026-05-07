"""
CSV writing utilities for the data capture pipeline.

Provides a buffered CSV writer that flushes after every row,
ensuring data is persisted even if the program crashes midway.
"""

import csv


class CSVWRiter:
    """
    A buffered CSV writer that writes to a file immediately on every row.

    Designed for streaming sensor data where each merged row needs to be
    persisted to disk right away (no in-memory batching).
    """

    def __init__(self, filepath, fields):
        """
        Args:
            filepath (str | pathlib.Path): Path to the CSV file to create.
            fields (list[str]): Ordered list of column names for the header row.
        """
        self.filepath = filepath
        self.fields = fields

    def open_csv(self):
        """Open the CSV file and write the header row. Must be called before write_row()."""
        self.file = open(self.filepath, mode="w", newline="")
        self.writer = csv.DictWriter(self.file, fieldnames=self.fields)
        self.writer.writeheader()

    def write_row(self, row):
        """
        Write a single row as a dict and flush to disk immediately.

        Args:
            row (dict): A mapping of column names to values, matching self.fields.
        """
        self.writer.writerow(row)
        self.file.flush()

    def close(self):
        """Close the underlying CSV file."""
        self.file.close()
