import asyncio
import signal
import time

import config_file as c
from data_capture import AsyncDataCapture
from source.EMG import EMG
from source.expression import Expression
from source.fNIRS import fNIRS
from source.hand_tracking import HandSensor
from source.robot import Franka
from source.webcam import Camera
from utils.CSV_writer import CSVWRiter
from utils.output_meta import OutputBuilder

frame_queue = asyncio.Queue(maxsize=1)

brain = fNIRS()
emg = EMG(c.emg_ip, c.emg_port)
hand = HandSensor()

franka = Franka(IP=c.hostname)
franka.connect()

expression = Expression(c.model_path, frame_queue)

sensor_list = [franka, brain, expression, hand]
sensor_names = [s.name for s in sensor_list]

csv_fields = ["timestamp"]
for sensor in sensor_list:
    sample = sensor.read()
    if isinstance(sample["data"], dict):
        for key in sample["data"].keys():
            csv_fields.append(f"{sensor.name}_{key}")
    else:
        csv_fields.append(sensor.name)

out_build = OutputBuilder(c.output_dir, c.save_dir, c.identity)
out_build.make_directory()
out_build.make_csv()

cam = Camera(f"{c.output_dir}/{c.save_dir}/{c.vid_out}", 0)

csv_writer = CSVWRiter(filepath=out_build.csv_path, fields=csv_fields)
csv_writer.open_csv()


HOST = "127.0.0.1"
PORT = 50007


async def send_markers(brain_sensor, stop_event, emg, command_queue):
    active_counter = 1
    send_zero_next = False

    while not stop_event.is_set():
        try:
            command = await command_queue.get()
        except asyncio.CancelledError:
            break

        if command is None:
            continue

        command = command.strip().lower()

        if command in ("quit", "quiet"):
            print("Quitting...")
            stop_event.set()
            break

        elif command in ("next", "enter", ""):
            if send_zero_next:
                marker = 0
                send_zero_next = False
            else:
                marker = active_counter
                active_counter += 1
                send_zero_next = True

            try:
                print(f"Sending marker: {marker}")
                if marker != 0:
                    # NOTE: this blocks the event loop.
                    # For now I am keeping your behavior exactly the same.

                    emg.send(marker)
                    await asyncio.sleep(5)
                    brain_sensor.send_markers(marker)

            except Exception as e:
                print(f"Error sending marker {marker}: {e}")
                stop_event.set()
                break

        else:
            print(f"Invalid command: {command}")


async def process_frames(camera, capture, stop_event):
    while not stop_event.is_set():
        try:
            frame = await asyncio.to_thread(camera.get_and_write)
            if frame is not None:
                if frame_queue.full():
                    try:
                        frame_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                await frame_queue.put(frame)
        except Exception as e:
            print(f"[!] Frame processing error: {e}")
    print("Frame processing has stopped")


async def handle_client(reader, writer, command_queue, stop_event):
    addr = writer.get_extra_info("peername")
    print(f"Client connected: {addr}")

    try:
        while not stop_event.is_set():
            data = await reader.readline()
            if not data:
                break

            command = data.decode("utf-8").rstrip("\r\n")
            print(f"Received command from {addr}: {command!r}")

            cmd_lower = command.strip().lower()

            if cmd_lower == "ping":
                writer.write(b"pong\n")
                await writer.drain()
                continue

            elif cmd_lower in ("next", "enter", "", "quit", "quiet"):
                await command_queue.put(command)
                writer.write(b"OK\n")
                await writer.drain()

                if cmd_lower in ("quit", "quiet"):
                    break
            else:
                writer.write(b"ERR unknown command\n")
                await writer.drain()

    except Exception as e:
        print(f"Client error {addr}: {e}")
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass
        print(f"Client disconnected: {addr}")


async def start_command_server(command_queue, stop_event):
    server = await asyncio.start_server(
        lambda r, w: handle_client(r, w, command_queue, stop_event),
        HOST,
        PORT,
    )

    sockets = server.sockets or []
    for sock in sockets:
        print(f"Command server listening on {sock.getsockname()}")

    return server


async def main():
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    command_queue = asyncio.Queue()

    capture = AsyncDataCapture(sensor_list, csv_writer, c.tick_rate)

    def shutdown():
        print("\n[!] Ctrl+C detected, shutting down gracefully...")
        stop_event.set()

    try:
        loop.add_signal_handler(signal.SIGINT, shutdown)
    except NotImplementedError:
        # Needed on some platforms, especially Windows
        pass

    server = await start_command_server(command_queue, stop_event)

    task_capture = asyncio.create_task(capture.start())
    task_markers = asyncio.create_task(
        send_markers(brain, stop_event, emg, command_queue)
    )
    task_frames = asyncio.create_task(process_frames(cam, capture, stop_event))

    await stop_event.wait()

    print("[!] Shutdown initiated...")

    capture.stop()

    server.close()
    await server.wait_closed()

    await asyncio.sleep(1)

    task_capture.cancel()
    task_markers.cancel()
    task_frames.cancel()

    await asyncio.gather(
        task_capture, task_markers, task_frames, return_exceptions=True
    )

    try:
        franka.stop()
    except Exception as e:
        print(e)

    try:
        hand.stop()
    except Exception as e:
        print(e)

    try:
        cam.release()
    except Exception as e:
        print(e)

    try:
        csv_writer.close()
    except Exception as e:
        print(e)

    try:
        emg.close()
    except Exception as e:
        print(e)


if __name__ == "__main__":
    try:
        print("Start")
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    finally:
        try:
            franka.stop()
        except Exception as e:
            print(e)

        try:
            csv_writer.close()
        except Exception as e:
            print(e)

        try:
            hand.stop()
        except Exception as e:
            print(e)

        try:
            cam.release()
        except Exception as e:
            print(e)

        try:
            emg.close()
        except Exception as e:
            print(e)

    print("Shutdown")
