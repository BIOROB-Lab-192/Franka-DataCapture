import socket
import time

HOST = "0.0.0.0"
PORT = 50007


class MarkerClient:
    def __init__(self):
        self.sock = socket.create_connection((HOST, PORT), timeout=2)

    def send(self, marker: int):
        self.sock.sendall((str(marker) + "\n").encode("utf-8"))
        reply = self.sock.recv(1024).decode("utf-8").strip()
        print(f"Marker {marker} reply: {reply}")

    def close(self):
        try:
            self.sock.sendall(b"quit\n")
            self.sock.recv(1024)
        except Exception:
            pass
        self.sock.close()


client = MarkerClient()

client.send(1)
time.sleep(2)
client.send(0)
time.sleep(1)
client.close()
