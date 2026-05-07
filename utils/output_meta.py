"""
Output directory and file management for data capture sessions.

Ensures a consistent directory structure for each recording session
and prevents accidental overwrites of existing data.
"""

import pathlib


class OutputBuilder:
    """
    Creates and validates the output directory structure for a session.

    The resulting layout is::

        <output_dir>/<save_dir>/<identity>.csv
        <output_dir>/<save_dir>/<vid_out>
    """

    def __init__(self, output_dir, save_dir, identity):
        """
        Args:
            output_dir (str): Parent directory for all saved runs.
            save_dir (str): Sub-directory name for this specific session.
            identity (str): Participant or experiment label — used as the CSV filename stem.
        """
        self.output_dir = pathlib.Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.save_dir = self.output_dir / pathlib.Path(save_dir)

        self.csv_path = self.save_dir / f"{pathlib.Path(identity)}.csv"

    def make_directory(self):
        """
        Create the session sub-directory.

        Raises:
            FileExistsError: If the directory already exists, to prevent overwriting
                             an earlier session with the same name.
        """
        self.save_dir.mkdir(exist_ok=False)

    def make_csv(self):
        """
        Create an empty CSV file for this session.

        Raises:
            FileExistsError: If the CSV file already exists, to prevent data loss.
        """
        if self.csv_path.exists():
            raise FileExistsError(f"File already exists: {self.csv_path}")
        else:
            self.csv_path.touch()


def test():
    """Quick smoke test for OutputBuilder."""
    build = OutputBuilder("output", "run1", "experiment1")
    build.make_directory()
    build.make_csv()


if __name__ == "__main__":
    test()
