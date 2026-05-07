"""
Facial expression recognition using a pre-trained PyTorch model.

Reads frames from a shared asyncio queue (populated by the webcam), detects
faces via OpenCV Haar cascades, resizes to 100×100, and runs inference with
a exported torch model.

The model returns a binary happy/not-happy classification. When no face is
detected or no frame is available, returns -1.
"""

import asyncio
import time

import cv2
import torch
from torch.export import load
from torchvision import transforms


class Expression:
    """
    Face detection + expression classifier using a pre-trained torch model.

    Designed to be polled at a regular interval by ``AsyncDataCapture``.
    """

    def __init__(self, model_path, frame_queue, device="cpu"):
        """
        Args:
            model_path (str): Path to the exported torch model (``.pt2`` file).
            frame_queue (asyncio.Queue): Queue shared with the webcam; contains
                OpenCV frames (numpy arrays in BGR order).
            device (str): Torch device — ``"cpu"`` or ``"cuda"``.
        """
        self.name = "expression"
        self.device = device
        self.frame_queue = frame_queue
        self.program = load(model_path)
        self.model = self.program.module().to(self.device)
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        self.preprocess = transforms.Compose(
            [
                transforms.ToTensor(),
            ]
        )

    def read_image(self):
        """
        Try to retrieve the latest frame from the shared queue.

        Returns:
            np.ndarray | None: The frame in BGR format, or ``None`` if no new
            frame is available.
        """
        try:
            image = self.frame_queue.get_nowait()
        except asyncio.QueueEmpty:
            return None

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)
        )

        if len(faces) == 0:
            return None

        # Crop to the first detected face
        x, y, w, h = faces[0]
        image = image[y : y + h, x : x + w]
        image = cv2.resize(image, (100, 100))
        return image

    def load_image(self, image):
        """
        Convert a BGR face crop to a torch tensor ready for inference.

        Args:
            image (np.ndarray): Face crop in BGR format, 100×100.

        Returns:
            torch.Tensor: Shape ``(1, 3, 100, 100)`` on the configured device.
        """
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        input_tensor = self.preprocess(image)
        input_batch = input_tensor.unsqueeze(0)
        return input_batch.to(self.device)

    @torch.no_grad()
    def predict(self, image):
        """
        Run the model on a face crop and return the prediction.

        Args:
            image (np.ndarray): Face crop in BGR format.

        Returns:
            tuple: (predicted_class_index, probabilities_tensor) where
            probabilities_tensor has shape ``(n_classes,)``.
        """
        x = self.load_image(image)
        logits = self.model(x)
        probs = torch.softmax(logits, dim=1)
        pred = probs.argmax(dim=1).item()
        return pred, probs.squeeze().cpu()

    def read(self):
        """
        Return a sensor reading with the current expression prediction.

        Called periodically by ``AsyncDataCapture._sensor_loop()``.

        Returns:
            dict: With keys ``timestamp``, ``data`` (containing ``happy_index``),
            and ``source``. ``happy_index`` is -1 (no face), 0 (not happy),
            or 1 (happy).
        """
        time.sleep(0.2)
        image = self.read_image()

        if image is not None:
            prediction, probs = self.predict(image)
        else:
            prediction = -1

        return {
            "timestamp": time.time(),
            "data": {"happy_index": prediction},
            "source": self.name,
        }
