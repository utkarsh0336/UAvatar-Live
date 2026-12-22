"""Local Sales accepts the RunPod live provider only with the explicit owner-approval flag."""
import os
import unittest
from dataclasses import replace
from unittest.mock import patch

from uav_backend.config import Settings
from uav_backend.sales_pilot import validate_local_settings


class SalesLiveGpuGate(unittest.TestCase):
    def base(self):
        return Settings(sales_nancy=True, llm_provider="sales-pilot-local", whisper_device="cpu")

    def test_runpod_refused_without_flag(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SALES_LIVE_GPU_APPROVED", None)
            with self.assertRaisesRegex(ValueError, "no real live/video provider"):
                validate_local_settings(replace(self.base(), live_gpu="runpod"))

    def test_runpod_allowed_with_flag_but_still_loopback_only(self):
        with patch.dict(os.environ, {"SALES_LIVE_GPU_APPROVED": "1"}):
            validate_local_settings(replace(self.base(), live_gpu="runpod"))
            for bad in (replace(self.base(), live_gpu="runpod", host="0.0.0.0"),
                        replace(self.base(), live_gpu="runpod", deploy_mode="hosted"),
                        replace(self.base(), live_gpu="other")):
                with self.assertRaises(ValueError):
                    validate_local_settings(bad)

    def test_cpu_default_still_valid(self):
        validate_local_settings(self.base())


if __name__ == "__main__":
    unittest.main()
