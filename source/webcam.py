"""
Webcam recording utilities using vidgear (CamGear + WriteGear).

Captures frames from a local camera, overlays Unix and local timestamps,
and writes them to an MP4 file. Also provides a read() method so the
camera can be polled as a sensor in the AsyncDataCapture pipeline.
"""

import time
from datetime import datetime

import cv2
from vidgear.gears import CamGear, WriteGear


class Camera:
    """
    Webcam capture + video writer with timestamp overlay.

    Uses vidgear's CamGear for efficient frame capture and WriteGear for
    hardware-accelerated H.264 encoding.
    """

    def __init__(self, outpath, camera_id, resolution=(1920, 1080), fps=30):
        """
        Args:
            outpath (str): Path for the output MP4 video file.
            camera_id (int): Camera device index (0 = default webcam).
            resolution (tuple): Desired capture resolution ``(width, height)``.
            fps (int): Target frame rate for the output video.
        """
        self.outpath = outpath
        self.camera_id = camera_id
        self.resolution = resolution
        self.fps = fps

        self.name = "webcam"

        options = {
            "CAP_PROP_FRAME_WIDTH": self.resolution[0],
            "CAP_PROP_FRAME_HEIGHT": self.resolution[1],
            "CAP_PROP_FPS": self.fps,
        }

        self.cam = CamGear(source=camera_id, logging=False, **options).start()
        self.writer = WriteGear(
            output=self.outpath,
            compression_mode=True,
            logging=False,
            **{
                "-input_framerate": self.fps,
                "-r": self.fps,
                "-vcodec": "libx264",
                "-preset": "fast",
                "-pix_fmt": "yuv420p",
            },
        )

    def _overlay_timestamp(self, frame):
        """
        Overlay Unix and local timestamps on the top-left of the frame.

        Args:
            frame (np.ndarray): The original BGR frame.

        Returns:
            np.ndarray: Frame with timestamp text drawn on it.
        """
        unix_time = time.time()
        local_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cv2.putText(
            frame,
            f"Unix: {unix_time:.3f}",
            (10, 15),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 0),
            1,
        )
        cv2.putText(
            frame,
            f"Local: {local_time}",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 0),
            1,
        )

        return frame

    def get_image(self):
        """
        Grab a single frame from the camera.

        Returns:
            np.ndarray | None: BGR frame, or ``None`` if capture failed.
        """
        frame = self.cam.read()
        if frame is None:
            return None
        return frame

    def get_and_write(self):
        """
        Grab a frame, overlay the timestamp, and write it to the output file.

        This is the main method called from the async frame processing task.

        Returns:
            np.ndarray | None: The raw (un-overlaid) frame, or ``None`` if
            capture failed. The overlaid version is written to the video file.
        """
        frame = self.get_image()
        if frame is not None:
            frame_overlay = self._overlay_timestamp(frame)
            self.writer.write(frame_overlay)
        return frame

    def read(self):
        """
        Return a placeholder sensor reading (used by AsyncDataCapture).

        The webcam does not produce per-row CSV data for the fusion loop;
        its output is purely the video file. This method signals that the
        sensor is alive.

        Returns:
            dict: With keys ``timestamp``, ``data`` (``frame_captured``),
            and ``source``.
        """
        return {
            "timestamp": time.time(),
            "data": {"frame_captured": False},
            "source": self.name,
        }

    def release(self):
        """Stop the camera and close the video writer."""
        self.cam.stop()
        self.writer.close()


if __name__ == "__main__":
    frames = 0
    start = time.time()
    cam = Camera("test.mp4", 0)
    while time.time() - start < 5:
        frame = cam.get_and_write()
        print("here")

    actual_fps = frames / (time.time() - start)
    print("Actual FPS:", actual_fps)
