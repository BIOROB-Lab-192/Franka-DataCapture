import socket

HOST = "127.0.0.1"
PORT = 50007


def send_command(command):
    with socket.create_connection((HOST, PORT), timeout=2) as sock:
        sock.sendall((command + "\n").encode("utf-8"))
        reply = sock.recv(1024).decode("utf-8").strip()
        print("Reply:", reply)


send_command("next")
send_command("next")
send_command("quit")
