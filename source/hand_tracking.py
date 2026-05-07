"""
Hand tracking with Intel RealSense depth camera + MediaPipe.

Runs the RealSense camera and MediaPipe hand landmark detection in a
separate process to avoid blocking the main async loop. The 21 hand
landmarks (x, y, z in meters) are communicated back via a
multiprocessing.Queue.

Falls back to NaN for all landmarks if no tracking data is available
(e.g. no hand in frame, camera disconnected).
"""

import multiprocessing as mp
import time
from pprint import pprint

from realsense_mediapipe_tracking.camera import realsenseCamera
from realsense_mediapipe_tracking.hand_tracking import handTrack


class HandSensor:
    """
    Intel RealSense hand landmark tracker running in a child process.

    Each call to ``read()`` returns the most recently detected 21 landmarks,
    or NaN-filled values if no hand is visible.
    """

    # Number of hand landmarks tracked by MediaPipe
    NUM_LANDMARKS = 21

    def __init__(self):
        """Start the RealSense + MediaPipe capture loop in a daemon process."""
        self.name = "hand_landmarks"
        self.queue = mp.Queue(maxsize=1)
        self.stop_event = mp.Event()
        self.process = mp.Process(target=self._capture_loop, daemon=True)
        self.process.start()

    def _capture_loop(self):
        """
        Continuous capture loop running in a child process.

        Reads RGB + depth frames, runs MediaPipe hand tracking, and puts
        a dict of ``{mark_0: (x,y,z), mark_1: ...}`` into the shared queue.
        """
        cam = realsenseCamera()
        tracker = handTrack(cam)

        while not self.stop_event.is_set():
            color_image, depth_image, depth_frame = tracker.cam.get_frames()
            if color_image is None or depth_image is None:
                time.sleep(0.005)
                continue

            landmarks_xyz, results = tracker.tracking(color_image, depth_frame)

            landmark_dict = {}
            for i, v in enumerate(landmarks_xyz):
                for j, xyz in enumerate(v):
                    landmark_dict[f"mark_{j}"] = xyz

            # Keep only the latest frame in the queue (discard stale ones)
            if not self.queue.empty():
                try:
                    self.queue.get_nowait()
                except Exception:
                    pass
            self.queue.put(landmark_dict)
        cam.pipe.stop()

    def stop(self):
        """Terminate the child process cleanly."""
        if self.process.is_alive():
            self.process.terminate()
            self.process.join()

    def read(self):
        """
        Return the most recent hand landmark reading.

        If no data is available (hand not detected, queue empty, etc.), all
        21 landmarks are filled with NaN.

        Returns:
            dict: With keys ``timestamp``, ``data`` (containing ``mark_0``
            through ``mark_20``, each a 3-tuple of floats), and ``source``.
        """
        data = {}
        try:
            data = self.queue.get_nowait()
            if data == {}:
                for i in range(self.NUM_LANDMARKS):
                    data[f"mark_{i}"] = (float("nan"), float("nan"), float("nan"))
        except Exception:
            for i in range(self.NUM_LANDMARKS):
                data[f"mark_{i}"] = (float("nan"), float("nan"), float("nan"))
        return {
            "timestamp": time.time(),
            "data": data,
            "source": self.name,
        }


if __name__ == "__main__":
    hand_sensor = HandSensor()
    try:
        while True:
            data = hand_sensor.read()
            pprint(data, indent=2)
            time.sleep(0.1)
    except KeyboardInterrupt:
        hand_sensor.stop()
    finally:
        hand_sensor.stop()
