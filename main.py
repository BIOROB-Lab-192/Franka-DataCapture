"""
Data capture pipeline entry point.

Orchestrates all sensors, the async capture loop, marker sending, and video
recording. Run this on the main recording machine.

Flow
----
1. Initialise all sensors (robot, fNIRS, EMG, expression, hand tracking, webcam).
2. Build the output directory and open the CSV file.
3. Start three concurrent asyncio tasks:
   - ``capture.start()`` — polls all sensors at ``tick_rate`` and writes merged CSV rows.
   - ``send_markers()`` — waits for keyboard input to send experiment markers.
   - ``process_frames()`` — reads webcam frames and writes them to the video file.
4. On ``quit`` or ``Ctrl+C``, gracefully shut down all sensors and close files.

Marker system
-------------
The program alternates between sending an *active* marker (1, 2, 3, ...) and
a *rest* marker (0). Each press of Enter sends the next marker in the sequence.

Both the EMG (via TCP → ``simple_click_server.py`` → F5 press) and the fNIRS
(via pylsl StreamOutlet) receive the marker simultaneously.
"""

import asyncio
import signal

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

# Shared queue between webcam and expression sensor (asyncio safe)
frame_queue = asyncio.Queue(maxsize=1)

# ── Initialise sensors ──────────────────────────────────────────────────────────

brain = fNIRS()
emg = EMG(c.emg_ip, c.emg_port)

hand = HandSensor()

franka = Franka(IP=c.hostname)
franka.connect()

expression = Expression(c.model_path, frame_queue)

sensor_list = [franka, brain, expression, hand]
sensor_names = [s.name for s in sensor_list]

# Build CSV field list from sensor outputs
csv_fields = ["timestamp"]
for sensor in sensor_list:
    sample = sensor.read()
    if isinstance(sample["data"], dict):
        for key in sample["data"].keys():
            csv_fields.append(f"{sensor.name}_{key}")
    else:
        csv_fields.append(sensor.name)

# ── Output setup ────────────────────────────────────────────────────────────────

out_build = OutputBuilder(c.output_dir, c.save_dir, c.identity)
out_build.make_directory()
out_build.make_csv()

cam = Camera(f"{c.output_dir}/{c.save_dir}/{c.vid_out}", 0)

csv_writer = CSVWRiter(filepath=out_build.csv_path, fields=csv_fields)
csv_writer.open_csv()


# ── Async tasks ─────────────────────────────────────────────────────────────────


async def send_markers(brain_sensor, stop_event, emg):
    """
    Wait for keyboard input and send experiment markers.

    Each Enter press alternates between an incrementing marker (1, 2, 3, ...)
    and zero (rest marker). Both fNIRS (via pylsl) and EMG (via TCP) are
    sent simultaneously with no delay.

    Type ``quit`` to stop the program.

    Args:
        brain_sensor (fNIRS): fNIRS sensor whose ``send_markers()`` pushes over LSL.
        stop_event (asyncio.Event): Set this event to signal shutdown.
        emg (EMG): EMG sensor whose ``send()`` triggers F5 on the recording machine.
    """
    active_counter = 1
    send_zero_next = False

    while not stop_event.is_set():
        user_input = await asyncio.to_thread(
            input,
            "Press Enter to send next marker or type 'quit' to end the program: \n",
        )

        if user_input.strip().lower() == "quit":
            print("Quitting...")
            stop_event.set()
            break
        elif user_input.strip().lower() != "":
            print("Invalid Input...")
            continue

        # Alternate between active (1,2,3) and rest (0) markers
        if send_zero_next:
            marker = 0
            send_zero_next = False
        else:
            marker = active_counter
            active_counter += 1
            send_zero_next = True

        try:
            print(f"Sending marker: {marker}")
            # Send EMG and fNIRS markers simultaneously — no delay
            emg.send(marker)
            brain_sensor.send_markers(marker)
        except Exception as e:
            print(f"Error sending marker {marker}: \n {e}")
            break


async def process_frames(camera, capture, stop_event):
    """
    Read webcam frames and feed them to the video file and expression sensor.

    Each frame is:
    1. Written to the output MP4 with a timestamp overlay.
    2. Put into the shared ``frame_queue`` for the expression sensor.

    Args:
        camera (Camera): Webcam wrapper.
        capture (AsyncDataCapture): Data capture framework (not directly used
            here — included for potential future coordination).
        stop_event (asyncio.Event): Set this event to signal shutdown.
    """
    while not stop_event.is_set():
        try:
            frame = await asyncio.to_thread(camera.get_and_write)
            if frame is not None:
                # Keep the queue fresh — discard old frames if the expression
                # sensor hasn't consumed them yet
                if frame_queue.full():
                    try:
                        frame_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                await frame_queue.put(frame)
        except Exception as e:
            print(f"[!] Frame processing error: {e}")
    print("[!] Frame processing has stopped")


async def main():
    """
    Set up the event loop, start all tasks, and handle graceful shutdown.

    Creates three main tasks:
    - Sensor capture + CSV writing (``AsyncDataCapture.start()``)
    - Marker input (``send_markers()``)
    - Video frame processing (``process_frames()``)

    Shuts down cleanly on ``quit`` or ``Ctrl+C``.
    """
    loop = asyncio.get_running_loop()

    stop_event = asyncio.Event()

    capture = AsyncDataCapture(sensor_list, csv_writer, c.tick_rate)

    # Handle SIGINT (Ctrl+C)
    def shutdown():
        print("\n[!] Ctrl+C detected, shutting down gracefully...")
        stop_event.set()

    loop.add_signal_handler(signal.SIGINT, shutdown)

    task_capture = asyncio.create_task(capture.start())
    task_markers = asyncio.create_task(send_markers(brain, stop_event, emg))
    task_frames = asyncio.create_task(process_frames(cam, capture, stop_event))

    # Wait for shutdown event
    await stop_event.wait()

    # Graceful stop
    capture.stop()
    await asyncio.sleep(1)
    task_capture.cancel()
    task_markers.cancel()
    task_frames.cancel()

    await asyncio.gather(
        task_capture, task_markers, task_frames, return_exceptions=True
    )

    franka.stop()
    hand.stop()
    cam.release()
    csv_writer.close()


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
