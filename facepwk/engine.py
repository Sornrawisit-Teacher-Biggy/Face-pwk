"""Face detection (SCRFD) + recognition (ArcFace) running on ONNX Runtime (CPU/GPU).

Models come from the InsightFace "buffalo_l" pack:
  det_10g.onnx   - SCRFD-10G detector with 5 facial landmarks
  w600k_r50.onnx - ArcFace ResNet-50 trained on WebFace600K (512-d embedding)
Second opinion (optional, v1.9):
  LVFace-S_Glint360K.onnx - vision transformer trained on other data (ByteDance, ICCV 2025)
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
    order = ["CUDAExecutionProvider", "DmlExecutionProvider", "CPUExecutionProvider"]
    # CoreML (macOS) runs in reduced precision and handles the detector's dynamic input size
    # poorly, which shifts embeddings away from the ones made at enrollment. CPU is exact and
    # fast enough on Apple Silicon, so CoreML is opt-in only.
    if os.environ.get("FACEPWK_COREML") == "1":
        order.insert(0, "CoreMLExecutionProvider")
    return [p for p in order if p in avail] or avail


def _session(path: str, threads: int = 0) -> ort.InferenceSession:
    so = ort.SessionOptions()
    if threads:
        so.intra_op_num_threads = threads
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.log_severity_level = 3
    # several models share the processor: idle threads must sleep, not burn a core while waiting
    so.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(path, sess_options=so, providers=_providers())


@dataclass
class Face:
    bbox: np.ndarray            # x1, y1, x2, y2
    score: float
    kps: np.ndarray             # 5x2 landmarks
    embedding: np.ndarray | None = None
    embedding2: np.ndarray | None = None    # second recognition model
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
        h, w = img.shape[:2]
        if self.fixed_size:
            in_w, in_h = self.fixed_size
        elif size >= 320:
            # camera frames are wide: a square input would spend ~45% of the work on black padding
            m = max(h, w)
            in_w = max(32, int(np.ceil(w * size / m / 32)) * 32)
            in_h = max(32, int(np.ceil(h * size / m / 32)) * 32)
        else:
            in_w = in_h = size                 # small face crops: one constant shape is fastest
        scale = min(in_w / w, in_h / h, size / max(h, w) if not self.fixed_size else np.inf)
        new_w, new_h = max(1, min(in_w, round(w * scale))), max(1, min(in_h, round(h * scale)))
        resized = cv2.resize(img, (new_w, new_h))
        det_img = np.zeros((in_h, in_w, 3), dtype=np.uint8)
        det_img[:new_h, :new_w] = resized
        blob = cv2.dnn.blobFromImage(det_img, 1.0 / 128, (in_w, in_h),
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


def kps_plausible(kps: np.ndarray, bbox) -> bool:
    """Reject landmark sets that cannot belong to an upright face (bad detections, blur,
    heavy occlusion). Mis-placed landmarks are the main cause of a wrong-person match,
    because the aligned crop no longer shows the face the way ArcFace expects."""
    k = np.asarray(kps, np.float32)
    x1, y1, x2, y2 = [float(v) for v in bbox]
    w, h = max(x2 - x1, 1.0), max(y2 - y1, 1.0)
    pad = 0.15
    if not ((k[:, 0] > x1 - pad * w).all() and (k[:, 0] < x2 + pad * w).all()
            and (k[:, 1] > y1 - pad * h).all() and (k[:, 1] < y2 + pad * h).all()):
        return False
    le, re, nose, lm, rm = k
    eye_d = float(np.linalg.norm(re - le))
    if eye_d < 0.18 * w:                       # eyes collapsed together -> profile / garbage
        return False
    ang = abs(np.degrees(np.arctan2(re[1] - le[1], re[0] - le[0])))
    if ang > 50:                               # head rolled too far (or eyes swapped)
        return False
    # in the face's own frame the eyes must be above the nose, the nose above the mouth
    ux = (re - le) / (eye_d + 1e-6)
    uy = np.array([-ux[1], ux[0]], np.float32)
    eye_y = float(((le + re) / 2) @ uy)
    return eye_y < float(nose @ uy) < float(((lm + rm) / 2) @ uy)


def refine_face(detector: "SCRFD", img: np.ndarray, bbox, size: int = 192) -> "Face | None":
    """Re-detect one face with the accurate detector on a small crop around ``bbox``.

    The live stream uses the light SCRFD-500M detector for speed, but its landmarks are
    sometimes far off, which wrecks alignment. Running SCRFD-10G only on the face region
    (192 px instead of the whole frame) costs ~10 ms and gives the same landmarks that the
    staff photos were enrolled with, so live and enrolled embeddings are comparable."""
    x1, y1, x2, y2 = [float(v) for v in bbox]
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    half = max(x2 - x1, y2 - y1)               # crop = 2x the face, face fills ~half
    H, W = img.shape[:2]
    a, b = int(max(cx - half, 0)), int(max(cy - half, 0))
    c, d = int(min(cx + half, W)), int(min(cy + half, H))
    crop = img[b:d, a:c]
    if crop.shape[0] < 16 or crop.shape[1] < 16:
        return None
    faces = detector.detect(crop, size, 0.45)
    if not faces:
        return None
    off = np.array([a, b], np.float32)
    best, best_v = None, 0.0
    for f in faces:
        fb = f.bbox + np.array([a, b, a, b], np.float32)
        ix = max(0.0, min(fb[2], x2) - max(fb[0], x1))
        iy = max(0.0, min(fb[3], y2) - max(fb[1], y1))
        inter = ix * iy
        v = inter / ((fb[2] - fb[0]) * (fb[3] - fb[1]) + (x2 - x1) * (y2 - y1) - inter + 1e-6)
        if v > best_v:
            best, best_v = Face(bbox=fb, score=f.score, kps=f.kps + off), v
    return best if best_v >= 0.3 else None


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
        self.second = None
        self.det_size = det_size
        self.providers = self.detector.session.get_providers()

    def detect(self, img, size=None, thresh=0.5, max_num=0):
        return self.detector.detect(img, size or self.det_size, thresh, max_num)

    def embed(self, img, faces: list[Face]) -> None:
        crops = [align_face(img, f.kps) for f in faces]
        if not crops:
            return
        for f, e in zip(faces, self.recognizer.embed_aligned(crops)):
            f.embedding = e
        if self.second is not None:
            for f, e in zip(faces, self.second.embed_aligned(crops)):
                f.embedding2 = e

    def find_main_face(self, img) -> tuple[Face | None, np.ndarray]:
        """Dominant face of an enrollment photo, plus the image it was found in: very tight crops
        are given a border and photos lying on their side are turned before giving up."""
        def best_in(im, sizes):
            for size in sizes:
                faces = self.detect(im, size=size, thresh=0.45)
                good = [f for f in faces if kps_plausible(f.kps, f.bbox)] or faces
                if good:
                    return max(good, key=lambda f: f.width * f.height * f.score)
            return None

        face = best_in(img, (640, 960, 480))
        if face is not None and kps_plausible(face.kps, face.bbox):
            return face, img
        pad = int(max(img.shape[:2]) * 0.35)
        for alt in (cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_REPLICATE),
                    cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE), cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)):
            f = best_in(alt, (640,))
            if f is not None and kps_plausible(f.kps, f.bbox):
                return f, alt
        return face, img


# --------------------------------------------------------------------------- emotion
EMO_CLASSES = ["anger", "contempt", "disgust", "fear", "happiness", "neutral", "sadness", "surprise"]
_EMO_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_EMO_STD = np.array([0.229, 0.224, 0.225], np.float32)

# key -> (Thai label, emoji, colour)
EMO_LABELS = {
    "very_happy": ("สุขมาก", "😄", "#16A34A"),
    "smile": ("ยิ้ม · สุขเล็กน้อย", "🙂", "#65A30D"),
    "neutral": ("เฉยๆ", "😐", "#64748B"),
    "gloomy": ("อมทุกข์", "😕", "#7C3AED"),
    "sad": ("เสียใจ", "😔", "#2563EB"),
    "crying": ("ร้องไห้ · เสียใจมาก", "😢", "#1D4ED8"),
    "worried": ("กังวล", "😟", "#D97706"),
    "stressed": ("เครียด", "😣", "#DC2626"),
    "surprised": ("ประหลาดใจ", "😮", "#DB2777"),
}


def emotion_crop(img: np.ndarray, bbox) -> np.ndarray:
    """Square crop around the face box with a small margin (what HSEmotion was trained on)."""
    x1, y1, x2, y2 = [float(v) for v in bbox]
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    s = max(x2 - x1, y2 - y1) * 1.1 / 2
    h, w = img.shape[:2]
    a, b = int(max(cx - s, 0)), int(max(cy - s, 0))
    c, d = int(min(cx + s, w)), int(min(cy + s, h))
    crop = img[b:d, a:c]
    return crop if crop.size else np.zeros((224, 224, 3), np.uint8)


class EmotionNet:
    """HSEmotion EfficientNet-B0 (AffectNet, Apache-2.0): 8 emotions + valence/arousal."""

    def __init__(self, path: str):
        self.session = _session(path, threads=2)
        self.input_name = self.session.get_inputs()[0].name
        self._lock = threading.Lock()

    def predict(self, crops: list[np.ndarray]) -> list[dict]:
        if not crops:
            return []
        x = np.stack([cv2.resize(cv2.cvtColor(c, cv2.COLOR_BGR2RGB), (224, 224)).astype(np.float32) / 255.0
                      for c in crops])
        x = ((x - _EMO_MEAN) / _EMO_STD).transpose(0, 3, 1, 2).astype(np.float32)
        with self._lock:
            out = self.session.run(None, {self.input_name: x})[0]
        logits = out[:, :8]
        e = np.exp(logits - logits.max(axis=1, keepdims=True))
        probs = e / e.sum(axis=1, keepdims=True)
        va = out[:, 8:10] if out.shape[1] >= 10 else np.zeros((len(crops), 2), np.float32)
        return [{"probs": probs[i].astype(np.float32), "valence": float(np.clip(va[i, 0], -1, 1)),
                 "arousal": float(np.clip(va[i, 1], -1, 1))} for i in range(len(crops))]


def describe_emotion(probs, valence: float, arousal: float) -> dict:
    """Map smoothed model output to the Thai moods shown on screen."""
    p = dict(zip(EMO_CLASSES, [float(v) for v in probs]))
    hap, sad, fear, neu, sur = p["happiness"], p["sadness"], p["fear"], p["neutral"], p["surprise"]
    neg = p["anger"] + p["disgust"] + p["contempt"]
    if hap >= 0.5:
        key = "very_happy" if (hap >= 0.8 or valence > 0.5) else "smile"
        conf = hap
    elif sad >= 0.45:
        key = "crying" if (sad >= 0.7 and valence < -0.35) else "sad"
        conf = sad
    elif fear >= 0.35:
        key, conf = "worried", fear
    elif neg >= 0.4 or (valence < -0.25 and arousal > 0.35):
        key, conf = "stressed", max(neg, 0.4)
    elif sur >= 0.45:
        key, conf = "surprised", sur
    elif sad >= 0.2 or valence < -0.15:
        key, conf = "gloomy", max(sad, neu * 0.5)
    elif hap >= 0.25:
        key, conf = "smile", hap
    else:
        key, conf = "neutral", neu
    th, emoji, color = EMO_LABELS[key]
    # 0..100 "how happy" gauge from happiness prob + valence
    happy = int(round(100 * float(np.clip(0.55 * hap + 0.45 * (valence + 1) / 2, 0, 1))))
    return {"key": key, "label": th, "emoji": emoji, "color": color, "conf": round(conf, 2),
            "happy": happy, "valence": round(valence, 2), "arousal": round(arousal, 2)}
