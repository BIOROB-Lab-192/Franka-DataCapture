#!/usr/bin/env python3
"""
Simple Keypress Server
Listens for network commands and presses the F5 key.
Requires: pip install pyautogui
"""

import socket

import pyautogui


def start_server(host, port):
    """
    Start a simple server that presses F5 when it receives any message.

    Args:
        host (str): Host IP to bind to
        port (int): Port to listen on
    """
    # Enable failsafe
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
    start_server(host="0.0.0.0", port=5566)
