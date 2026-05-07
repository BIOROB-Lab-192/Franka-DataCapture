"""
Franka robot torque control interface.

Connects to a Franka Emika Panda robot via ``pylibfranka``, runs a
zero-torque (gravity-compensated) control loop in a child process, and
streams robot state (end-effector pose, joint positions, velocities,
torques) back to the main process via a multiprocessing.Queue.

.. warning::
    Ensure all safety mechanisms (e-stop, collision thresholds) are tested
    before running with the real robot.
"""

import multiprocessing
import queue
import time

from pylibfranka import Robot, Torques


class Franka:
    """
    Franka robot interface that streams state data via multiprocessing.

    Starts a background process running zero-torque gravity compensation.
    The main async loop can poll ``read()`` to get the latest joint and
    end-effector data.
    """

    def __init__(self, IP):
        """
        Args:
            IP (str): IP address of the Franka robot's FCI interface.
        """
        self.name = "Franka"
        self.IP = IP
        self.data_queue = multiprocessing.Queue(maxsize=1)
        self.stop_signal = multiprocessing.Event()

    def connect(self):
        """Start the torque control loop in a daemon child process."""
        self.process = multiprocessing.Process(
            target=self._control_loop,
            args=(self.data_queue, self.stop_signal),
            daemon=True,
        )
        self.process.start()

    def _control_loop(self, data_queue, stop_signal):
        """
        Continuous zero-torque control loop running in a child process.

        Reads robot state at each control tick and pushes the data dict
        into the shared queue.
        """
        try:
            robot = Robot(self.IP)
            robot.set_collision_behavior([1e6] * 7, [1e6] * 7, [1e6] * 6, [1e6] * 6)

            zero_torque = Torques([0.0] * 7)
            active_control = robot.start_torque_control()

            print("[ROBOT] Control started (zero-torque / gravity comp mode)...")

            while not stop_signal.is_set():
                state, _ = active_control.readOnce()
                active_control.writeOnce(zero_torque)

                data = self.extract_data(state)

                try:
                    data_queue.put_nowait(data)
                except queue.Full:
                    # If the main process isn't consuming fast enough,
                    # discard the oldest sample and keep the latest.
                    try:
                        data_queue.get_nowait()
                        data_queue.put_nowait(data)
                    except queue.Empty:
                        pass

        except Exception as e:
            print(f"[ROBOT] Control loop error: {e}")
        finally:
            print("[ROBOT] Control loop exiting...")

    def extract_data(self, state):
        """
        Extract relevant robot state fields from a libfranka RobotState.

        Modify this method to add or remove fields as needed.

        Returns:
            dict: With keys:
                - ``ee``: 16-element end-effector pose (4×4 matrix, row-major).
                - ``q``: 7 joint positions (rad).
                - ``dq``: 7 joint velocities (rad/s).
                - ``tau_J``: 7 joint torques (Nm).
        """
        return {
            "ee": list(state.O_T_EE),
            "q": list(state.q),
            "dq": list(state.dq),
            "tau_J": list(state.tau_J),
        }

    def read(self):
        """
        Return the latest robot state reading.

        Blocks until a new reading is available from the child process.

        Returns:
            dict: With keys ``timestamp``, ``data`` (containing ``ee``, ``q``,
            ``dq``, ``tau_J``), and ``source``.
        """
        data = self.data_queue.get()
        return {
            "timestamp": time.time(),
            "data": data,
            "source": self.name,
        }

    def stop(self):
        """
        Signal the control loop to stop and join the child process.

        Falls back to ``process.terminate()`` if the process doesn't exit
        within 1 second.
        """
        print("[ROBOT] Stopping Franka...")
        self.stop_signal.set()
        if hasattr(self, "process"):
            self.process.join(timeout=1)
            if self.process.is_alive():
                self.process.terminate()


if __name__ == "__main__":
    robot = Franka(IP="[IP_ADDRESS]")
    robot.connect()

    try:
        for _ in range(20):
            sample = robot.read()
            if sample:
                print(
                    f"Time: {sample['timestamp']} | Q[0]: {sample['data']['q'][0]:.3f}"
                )
            time.sleep(0.5)
    finally:
        robot.stop()
