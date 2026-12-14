"""Face detection (SCRFD) + recognition (ArcFace) running on ONNX Runtime (CPU/GPU).

Models come from the InsightFace "buffalo_l" pack:
  det_10g.onnx   - SCRFD-10G detector with 5 facial landmarks
  w600k_r50.onnx - ArcFace ResNet-50 trained on WebFace600K (512-d embedding)
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field

import cv2
import numpy as np
import onnxruntime as ort

# Reference 5-point landmarks for a 112x112 ArcFace crop
ARCFACE_DST = np.array(
    [[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
     [41.5493, 92.3655], [70.7299, 92.2041]], dtype=np.float32)


def _providers():
    avail = ort.get_available_providers()
    order = ["CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider",
             "CPUExecutionProvider"]
    return [p for p in order if p in avail] or avail


def _session(path: str, threads: int = 0) -> ort.InferenceSession:
    so = ort.SessionOptions()
    if threads:
        so.intra_op_num_threads = threads
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.log_severity_level = 3
    return ort.InferenceSession(path, sess_options=so, providers=_providers())


@dataclass
class Face:
    bbox: np.ndarray            # x1, y1, x2, y2
    score: float
    kps: np.ndarray             # 5x2 landmarks
    embedding: np.ndarray | None = None
    quality: dict = field(default_factory=dict)

    @property
    def width(self) -> float:
        return float(self.bbox[2] - self.bbox[0])

    @property
    def height(self) -> float:
        return float(self.bbox[3] - self.bbox[1])


def _distance2bbox(points, distance):
    x1 = points[:, 0] - distance[:, 0]
    y1 = points[:, 1] - distance[:, 1]
    x2 = points[:, 0] + distance[:, 2]
    y2 = points[:, 1] + distance[:, 3]
    return np.stack([x1, y1, x2, y2], axis=-1)


def _distance2kps(points, distance):
    preds = []
    for i in range(0, distance.shape[1], 2):
        preds.append(points[:, i % 2] + distance[:, i])
        preds.append(points[:, i % 2 + 1] + distance[:, i + 1])
    return np.stack(preds, axis=-1)


def _nms(dets: np.ndarray, thresh: float) -> list[int]:
    x1, y1, x2, y2, scores = dets[:, 0], dets[:, 1], dets[:, 2], dets[:, 3], dets[:, 4]
    areas = (x2 - x1 + 1) * (y2 - y1 + 1)
    order = scores.argsort()[::-1]
    keep = []
    while order.size > 0:
        i = order[0]
        keep.append(int(i))
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2 - xx1 + 1)
        h = np.maximum(0.0, yy2 - yy1 + 1)
        ovr = (w * h) / (areas[i] + areas[order[1:]] - w * h)
        order = order[np.where(ovr <= thresh)[0] + 1]
    return keep


class SCRFD:
    def __init__(self, path: str, threads: int = 0):
        self.session = _session(path, threads)
        inp = self.session.get_inputs()[0]
        self.input_name = inp.name
        self.output_names = [o.name for o in self.session.get_outputs()]
        shape = inp.shape
        self.fixed_size = None
        if isinstance(shape[2], int) and isinstance(shape[3], int):
            self.fixed_size = (shape[3], shape[2])
        n = len(self.output_names)
        self.fmc = 3 if n in (6, 9) else 5
        self.strides = [8, 16, 32] if self.fmc == 3 else [8, 16, 32, 64, 128]
        self.use_kps = n in (9, 15)
        self.num_anchors = 2
        self._centers: dict = {}
        self._lock = threading.Lock()

    def detect(self, img: np.ndarray, size: int = 640, thresh: float = 0.5,
               max_num: int = 0) -> list[Face]:
        input_size = self.fixed_size or (size, size)
        h, w = img.shape[:2]
        im_ratio = h / w
        model_ratio = input_size[1] / input_size[0]
        if im_ratio > model_ratio:
            new_h = input_size[1]
            new_w = int(new_h / im_ratio)
        else:
            new_w = input_size[0]
            new_h = int(new_w * im_ratio)
        scale = new_h / h
        resized = cv2.resize(img, (new_w, new_h))
        det_img = np.zeros((input_size[1], input_size[0], 3), dtype=np.uint8)
        det_img[:new_h, :new_w] = resized
        blob = cv2.dnn.blobFromImage(det_img, 1.0 / 128, input_size,
                                     (127.5, 127.5, 127.5), swapRB=True)
        with self._lock:
            outs = self.session.run(self.output_names, {self.input_name: blob})

        scores_l, boxes_l, kps_l = [], [], []
        ih, iw = blob.shape[2], blob.shape[3]
        for idx, stride in enumerate(self.strides):
            scores = outs[idx].reshape(-1)
            bbox_preds = outs[idx + self.fmc].reshape(-1, 4) * stride
            fh, fw = ih // stride, iw // stride
            key = (fh, fw, stride)
            centers = self._centers.get(key)
            if centers is None:
                centers = np.stack(np.mgrid[:fh, :fw][::-1], axis=-1).astype(np.float32)
                centers = (centers * stride).reshape(-1, 2)
                centers = np.stack([centers] * self.num_anchors, axis=1).reshape(-1, 2)
                self._centers[key] = centers
            pos = np.where(scores >= thresh)[0]
            if pos.size == 0:
                continue
            boxes = _distance2bbox(centers, bbox_preds)
            scores_l.append(scores[pos])
            boxes_l.append(boxes[pos])
            if self.use_kps:
                kps_preds = outs[idx + self.fmc * 2].reshape(-1, 10) * stride
                kps = _distance2kps(centers, kps_preds).reshape(-1, 5, 2)
                kps_l.append(kps[pos])
        if not scores_l:
            return []
        scores = np.concatenate(scores_l)
        boxes = np.concatenate(boxes_l) / scale
        kpss = np.concatenate(kps_l) / scale if self.use_kps else None
        order = scores.argsort()[::-1]
        dets = np.hstack([boxes, scores[:, None]]).astype(np.float32)[order]
        keep = _nms(dets, 0.4)
        dets = dets[keep]
        if kpss is not None:
            kpss = kpss[order][keep]
        faces = []
        for i in range(dets.shape[0]):
            b = dets[i, :4]
            b[[0, 2]] = np.clip(b[[0, 2]], 0, w - 1)
            b[[1, 3]] = np.clip(b[[1, 3]], 0, h - 1)
            k = kpss[i] if kpss is not None else _fake_kps(b)
            faces.append(Face(bbox=b, score=float(dets[i, 4]), kps=k))
        if max_num and len(faces) > max_num:
            faces.sort(key=lambda f: f.width * f.height, reverse=True)
            faces = faces[:max_num]
        return faces


def _fake_kps(b):
    x1, y1, x2, y2 = b
    w, h = x2 - x1, y2 - y1
    return np.array([[x1 + .3 * w, y1 + .4 * h], [x1 + .7 * w, y1 + .4 * h],
                     [x1 + .5 * w, y1 + .6 * h], [x1 + .35 * w, y1 + .8 * h],
                     [x1 + .65 * w, y1 + .8 * h]], dtype=np.float32)


def imwrite(path: str, img: np.ndarray, quality: int = 88) -> bool:
    """Unicode-safe image write (cv2.imwrite fails on Windows paths with Thai characters)."""
    ok, buf = cv2.imencode(os.path.splitext(path)[1] or ".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if ok:
        with open(path, "wb") as fh:
            fh.write(buf.tobytes())
    return ok


def align_face(img: np.ndarray, kps: np.ndarray, size: int = 112) -> np.ndarray:
    dst = ARCFACE_DST * (size / 112.0)
    M, _ = cv2.estimateAffinePartial2D(kps.astype(np.float32), dst, method=cv2.LMEDS)
    if M is None:
        M = cv2.getAffineTransform(kps[:3].astype(np.float32), dst[:3])
    return cv2.warpAffine(img, M, (size, size), borderValue=0.0)


class ArcFace:
    def __init__(self, path: str):
        self.session = _session(path)
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name
        self._lock = threading.Lock()

    def embed_aligned(self, crops: list[np.ndarray], flip: bool = True) -> np.ndarray:
        """Return L2-normalised embeddings (N, 512). Uses flip-test averaging."""
        if not crops:
            return np.zeros((0, 512), np.float32)
        batch = list(crops)
        if flip:
            batch += [cv2.flip(c, 1) for c in crops]
        blob = cv2.dnn.blobFromImages(batch, 1.0 / 127.5, (112, 112),
                                      (127.5, 127.5, 127.5), swapRB=True)
        with self._lock:
            feats = self.session.run([self.output_name], {self.input_name: blob})[0]
        if flip:
            n = len(crops)
            feats = feats[:n] + feats[n:]
        feats /= np.linalg.norm(feats, axis=1, keepdims=True) + 1e-9
        return feats.astype(np.float32)


def face_quality(img: np.ndarray, face: Face) -> dict:
    """Cheap quality metrics used to decide whether a face is worth recognising."""
    x1, y1, x2, y2 = face.bbox.astype(int)
    crop = img[max(y1, 0):y2, max(x1, 0):x2]
    if crop.size == 0:
        return {"ok": False, "size": 0, "sharp": 0, "frontal": 0, "bright": 0}
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    if gray.shape[0] > 120:
        gray = cv2.resize(gray, (int(gray.shape[1] * 120 / gray.shape[0]), 120))
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    bright = float(gray.mean())
    k = face.kps
    eye_dist = np.linalg.norm(k[1] - k[0]) + 1e-6
    eye_mid = (k[0] + k[1]) / 2
    # nose horizontal offset relative to eye distance (0 = perfectly frontal)
    yaw = abs(float(k[2][0] - eye_mid[0]) / eye_dist)
    frontal = max(0.0, 1.0 - yaw * 1.6)
    size = min(face.width, face.height)
    return {"size": float(size), "sharp": float(sharp), "frontal": float(frontal), "bright": float(bright)}


class FaceEngine:
    """Thin facade bundling detector + recogniser."""

    def __init__(self, model_dir: str, det_size: int = 640):
        det = os.path.join(model_dir, "det_10g.onnx")
        rec = os.path.join(model_dir, "w600k_r50.onnx")
        if not (os.path.exists(det) and os.path.exists(rec)):
            raise FileNotFoundError("ไม่พบไฟล์โมเดล (det_10g.onnx / w600k_r50.onnx) ใน " + model_dir)
        self.detector = SCRFD(det)
        self.recognizer = ArcFace(rec)
        self.det_size = det_size
        self.providers = self.detector.session.get_providers()

    def detect(self, img, size=None, thresh=0.5, max_num=0):
        return self.detector.detect(img, size or self.det_size, thresh, max_num)

    def embed(self, img, faces: list[Face]) -> None:
        crops = [align_face(img, f.kps) for f in faces]
        if not crops:
            return
        embs = self.recognizer.embed_aligned(crops)
        for f, e in zip(faces, embs):
            f.embedding = e

    def largest_face_embedding(self, img) -> tuple[Face | None, np.ndarray | None]:
        """For enrollment photos: find the dominant face (tries several scales)."""
        best = None
        for size in (640, 960, 480):
            faces = self.detect(img, size=size, thresh=0.45)
            if faces:
                best = max(faces, key=lambda f: f.width * f.height * f.score)
                break
        if best is None:
            return None, None
        self.embed(img, [best])
        return best, best.embedding
