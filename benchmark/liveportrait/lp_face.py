"""Offline LivePortrait renderer for Nancy's idle / listening library (runs on a local GPU, never in a call).

It animates ONE real frame of Nancy (the calm, closed-lips anchor) with small, explicit controls: head pitch/yaw/roll,
a tiny head shift, eyelids (blink), gaze, a soft smile and brows. LivePortrait (KwaiVGI, MIT code and weights) renders
the face crop with its own neural warping + generator, and the crop is pasted back into the untouched frame, so the
background, hair outside the face mask, clothing and framing stay pixel-identical to the anchor.

InsightFace is NOT used (its models are non-commercial): the face crop comes from Nancy's known face box and
LivePortrait's own MIT landmark model.

Expression controls follow the keypoint indices that the community ComfyUI-AdvancedLivePortrait editor documents
(which implicit keypoints move the mouth corners, eyelids, pupils and brows); the scale factors here are our own.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

import cv2
import numpy as np
import torch

LP_ROOT = os.environ.get("UAV_LIVEPORTRAIT_ROOT", "/home/nancy/lp/LivePortrait")
sys.path.insert(0, LP_ROOT)

from src.config.inference_config import InferenceConfig  # noqa: E402
from src.live_portrait_wrapper import LivePortraitWrapper  # noqa: E402
from src.utils.camera import get_rotation_matrix  # noqa: E402
from src.utils.crop import crop_image, prepare_paste_back, paste_back  # noqa: E402
from src.utils.human_landmark_runner import LandmarkRunner  # noqa: E402
from src.utils.retargeting_utils import calc_eye_close_ratio, calc_lip_close_ratio  # noqa: E402


@dataclass
class Pose:
    """One frame of controls. Angles in degrees; everything 0 = the anchor itself."""
    pitch: float = 0.0   # + looks down (LivePortrait convention is checked in the probe)
    yaw: float = 0.0
    roll: float = 0.0
    tx: float = 0.0      # head shift in LivePortrait's normalised units (~0.01 = a few pixels)
    ty: float = 0.0
    eye_open: float = 1.0   # 1 = as in the anchor, 0 = closed
    gaze_x: float = 0.0     # editor units: + looks to Nancy's left (viewer's right)
    gaze_y: float = 0.0     # + looks up
    smile: float = 0.0      # editor units, 0..~0.6 for a soft closed-lips smile
    brow: float = 0.0       # + raised, - relaxed / slightly lowered
    extra: dict = field(default_factory=dict)


class NancyLP:
    def __init__(self, frame_bgr: np.ndarray, face_box: list[int], half: bool = True, lip_hold: float = 0.35, *, cpu: bool = False):
        self.frame = frame_bgr
        self.lip_hold = lip_hold
        cfg = InferenceConfig()
        cfg.flag_force_cpu = cpu
        cfg.flag_use_half_precision = half and not cpu
        self.cfg = cfg
        self.w = LivePortraitWrapper(inference_cfg=cfg)
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        lr = LandmarkRunner(ckpt_path=f"{LP_ROOT}/pretrained_weights/liveportrait/landmark.onnx",
                            onnx_provider="cpu" if cpu else "cuda")
        x1, y1, x2, y2 = face_box
        pseudo = np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2], [(x1 + x2) / 2, (y1 + y2) / 2]], np.float32)
        lmk = lr.run(rgb, pseudo)
        lmk = lr.run(rgb, lmk)           # second pass from its own landmarks
        crop = crop_image(rgb, lmk, dsize=512, scale=2.3, vy_ratio=-0.125, flag_do_rot=True)
        self.lmk = lmk
        self.M_c2o = crop["M_c2o"]
        self.crop_rgb = crop["img_crop"]
        self.lmk_crop = crop["pt_crop"]
        img256 = cv2.resize(self.crop_rgb, (256, 256), interpolation=cv2.INTER_AREA)
        I_s = self.w.prepare_source(img256)
        self.info = self.w.get_kp_info(I_s)
        self.f_s = self.w.extract_feature_3d(I_s)
        self.x_s = self.w.transform_keypoint(self.info)
        self.mask = prepare_paste_back(cfg.mask_crop, self.M_c2o, dsize=(frame_bgr.shape[1], frame_bgr.shape[0]))
        self.eye_ratio_s = float(np.mean(calc_eye_close_ratio(self.lmk_crop[None])))
        self.lip_ratio_s = float(calc_lip_close_ratio(self.lmk_crop[None])[0][0])
        # Detail transfer. LivePortrait sees the face at 256 px and returns it slightly soft. The detail it loses
        # (anchor minus its own neutral reconstruction) is carried along the rendered motion (dense optical flow)
        # and added back, so skin, lashes and hair keep the anchor's sharpness and the neutral pose IS the anchor.
        H, W = frame_bgr.shape[:2]
        x1, y1, x2, y2 = face_box
        fw, fh = x2 - x1, y2 - y1
        self.roi = (slice(max(0, y1 - int(0.9 * fh)), min(H, y2 + int(0.9 * fh))),
                    slice(max(0, x1 - int(0.9 * fw)), min(W, x2 + int(0.9 * fw))))
        self.recon0 = self.render_raw(Pose())
        self.detail = frame_bgr.astype(np.float32) - self.recon0.astype(np.float32)
        self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        r = self.roi
        self.g0 = cv2.cvtColor(self.recon0[r], cv2.COLOR_BGR2GRAY)
        hh, ww = self.g0.shape
        self.gx, self.gy = np.meshgrid(np.arange(ww, dtype=np.float32), np.arange(hh, dtype=np.float32))
        # eye regions (face-box geometry, as in still_idle.py): detail there fades while the lids close
        em = np.zeros((H, W), np.float32)
        for fx in (0.24, 0.72):
            cv2.ellipse(em, (int(x1 + fx * fw), int(y1 + 0.32 * fh)), (int(0.15 * fw), int(0.085 * fh)), 0, 0, 360, 1.0, -1)
        self.eye_mask = cv2.GaussianBlur(em, (0, 0), 0.03 * fw)[r][..., None]

    @torch.no_grad()
    def keypoints(self, p: Pose) -> torch.Tensor:
        i = self.info
        R = get_rotation_matrix(i["pitch"] + p.pitch, i["yaw"] + p.yaw, i["roll"] + p.roll)
        exp = i["exp"].clone()
        # soft closed-lips smile: mouth corners up/out, cheeks
        s = p.smile
        exp[0, 20, 1] += s * -0.01
        exp[0, 14, 1] += s * -0.02
        exp[0, 17, 1] += s * 0.0065
        exp[0, 17, 2] += s * 0.003
        exp[0, 13, 1] += s * -0.00275
        exp[0, 16, 1] += s * -0.00275
        exp[0, 3, 1] += s * -0.0035
        exp[0, 7, 1] += s * -0.0035
        # gaze (pupils)
        gx, gy = p.gaze_x, p.gaze_y
        exp[0, 11, 0] += gx * (0.0007 if gx > 0 else 0.001)
        exp[0, 15, 0] += gx * (0.001 if gx > 0 else 0.0007)
        exp[0, 11, 1] += gy * -0.001
        exp[0, 15, 1] += gy * -0.001
        # brows
        b = p.brow
        if b > 0:
            exp[0, 1, 1] += b * 0.001
            exp[0, 2, 1] += b * -0.001
        else:
            exp[0, 1, 0] += b * -0.001
            exp[0, 2, 0] += b * 0.001
            exp[0, 1, 1] += b * 0.0003
            exp[0, 2, 1] += b * -0.0003
        for (k, axis), v in p.extra.items():  # single keypoints, for what the controls above do not reach (face_keys.py)
            exp[0, k, axis] += v
        t = i["t"].clone()
        t[0, 0] += p.tx
        t[0, 1] += p.ty
        x_d = i["scale"] * (i["kp"] @ R + exp)
        x_d[:, :, 0:2] += t[:, None, 0:2]
        # eyelids: LivePortrait's eye retargeting network, target ratio relative to the anchor's own opening
        if abs(p.eye_open - 1.0) > 1e-3:
            target = self.eye_ratio_s * max(0.0, p.eye_open)
            ratio = self.w.calc_combined_eye_ratio([[target]], self.lmk_crop)
            x_d = x_d + self.w.retarget_eye(self.x_s, ratio)
        # lips: no mouth controls are applied. A smile tends to part the lips, so while smiling the lip-retargeting
        # network holds the lip opening at (or slightly below) the anchor's own: no teeth, relaxed closed lips.
        if s > 0.02:
            target = self.lip_ratio_s * self.lip_hold
            lip = self.w.calc_combined_lip_ratio([target], self.lmk_crop)
            x_d = x_d + self.w.retarget_lip(self.x_s, lip) * min(1.0, s / 0.15)
        x_d = self.w.stitching(self.x_s, x_d)
        return x_d

    def render(self, p: Pose, detail: bool = True) -> np.ndarray:
        raw = self.render_raw(p)
        if not detail:
            return raw
        r = self.roi
        g1 = cv2.cvtColor(raw[r], cv2.COLOR_BGR2GRAY)
        flow = self.dis.calc(g1, self.g0, None)            # for each output pixel: where it was in the neutral pose
        d = cv2.remap(self.detail[r], self.gx + flow[..., 0], self.gy + flow[..., 1], cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_REPLICATE)
        w_eye = float(np.clip((p.eye_open - 0.55) / 0.4, 0.0, 1.0))
        wmap = 1.0 - self.eye_mask * (1.0 - w_eye)
        out = raw.copy()
        out[r] = np.clip(raw[r].astype(np.float32) + d * wmap, 0, 255).astype(np.uint8)
        # Detail remapping may otherwise change the clothing/background at the crop edge.
        outside = self.mask <= 0
        if outside.ndim == 2:
            outside = outside[..., None]
        np.copyto(out, self.frame, where=outside)
        return out

    @torch.no_grad()
    def render_raw(self, p: Pose) -> np.ndarray:
        x_d = self.keypoints(p)
        out = self.w.warp_decode(self.f_s, self.x_s, x_d)
        crop = self.w.parse_output(out["out"])[0]           # 512x512 RGB
        full = paste_back(crop, self.M_c2o, cv2.cvtColor(self.frame, cv2.COLOR_BGR2RGB), self.mask)
        frame = cv2.cvtColor(full, cv2.COLOR_RGB2BGR)
        outside = self.mask <= 0
        if outside.ndim == 2:
            outside = outside[..., None]
        np.copyto(frame, self.frame, where=outside)
        return frame
