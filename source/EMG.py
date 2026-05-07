"""
EMG sensor interface.

Connects to a remote EMG TCP server (simple_click_server.py) to send marker
values, and returns placeholder data for CSV logging.

The EMG sensor itself streams raw data independently; this module acts as a
trigger sender (pressing F5 on the EMG recording machine) and a placeholder
data provider for the CSV pipeline. Replace the placeholder ``random.random()``
values with real sensor reads once the EMG API is available.
"""

import random
import socket
import time


class EMG:
    """TCP client for sending EMG marker triggers and providing placeholder readings."""

    def __init__(self, ip, port=5566):
        """
        Args:
            ip (str): IP address of the remote machine running simple_click_server.py.
            port (int): Port of the remote click server. Default 5566.
        """
        self.name = "emg"
        self.ip = ip
        self.port = port

        self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.client.connect((ip, port))

    def send(self, ping_string):
        """
        Send a marker value to the remote click server (triggers an F5 press).

        Args:
            ping_string (int | str): The marker value to send. Converted to utf-8 bytes.
        """
        self.client.send(str(ping_string).encode("utf-8"))

    def close(self):
        """Close the TCP socket to the remote server."""
        self.client.close()

    def read(self):
        """
        Return a placeholder sensor reading for CSV logging.

        .. note::
            Replace ``random.random()`` with ``self.client.recv()`` or a proper
            sensor API call once available.

        Returns:
            dict: With keys ``timestamp``, ``data`` (containing ``node1``, ``node2``,
            ``node3``), and ``source``.
        """
        return {
            "timestamp": time.time(),
            "data": {
                "node1": random.random(),
                "node2": random.random(),
                "node3": random.random(),
            },
            "source": self.name,
        }


if __name__ == "__main__":
    emg_test = EMG(ip="[IP_ADDRESS]", port=5555)
    try:
        while True:
            print("ping")
            emg_test.send("ping")
            time.sleep(3)
    except Exception as E:
        print(E)
    finally:
        emg_test.close()
