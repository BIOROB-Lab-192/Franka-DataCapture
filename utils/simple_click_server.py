"""
Simple TCP keypress server.

Listens for incoming TCP connections and presses the F5 key whenever it
receives any data. The EMG sensor's ``send()`` method connects to this
server, so sending a marker triggers an F5 press on the EMG recording
machine (e.g. to sync the EMG acquisition timeline).

Run this on the EMG recording machine before starting ``main.py``.

Requires: ``pip install pyautogui``
"""

import socket

import pyautogui


def start_server(host, port):
    """
    Start a server that presses F5 when it receives any data.

    Listens on ``(host, port)``, accepts one client, and loops reading
    data from that client. On each message it presses F5 and replies
    with ``b"F5_PRESSED"``.

    Args:
        host (str): IP address to bind to (e.g. ``"0.0.0.0"``).
        port (int): Port to listen on.
    """
    # Keep the user from losing control if something goes wrong
    pyautogui.FAILSAFE = True

    # Create socket
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((host, port))
    server_socket.listen(5)

    print(f"[SERVER] Simple Keypress Server started on {host}:{port}")
    print(f"[SERVER] Waiting for keypress commands...")

    try:
        # Accept connection
        client_socket, address = server_socket.accept()
        print(f"[SERVER] Connection from {address}")
        try:
            while True:
                # Receive any data
                data = client_socket.recv(1024)

                if data:
                    # Press F5 key
                    pyautogui.press("f5")
                    print(f"[SERVER] ✓ Pressed F5")

                    # Send confirmation
                    client_socket.send(b"F5_PRESSED")
        except Exception as e:
            print(f"[SERVER] Error: {e}")
    except KeyboardInterrupt:
        print("\n[SERVER] Shutting down...")
    finally:
        server_socket.close()


if __name__ == "__main__":
    start_server(host="[IP_ADDRESS]", port=5566)
