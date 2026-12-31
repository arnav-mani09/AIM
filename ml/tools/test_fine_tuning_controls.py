"""Synthetic, offline fine-tuning schedule and seed contract tests."""

import hashlib
import json
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import MagicMock, patch

from ml.tools.test_training_contract import trainer
from ml.tools.test_training_warm_start import RemoteWarmStartTest


class FineTuningOptionsTest(unittest.TestCase):
    def test_invalid_options_reject_before_remote_filesystem_changes(self):
        for scale in (True, False, 0, -1, 1.01, float("nan"), float("inf"), "0.1", None):
            with self.subTest(scale=scale), patch("shutil.copytree") as copying:
                with self.assertRaisesRegex(ValueError, "Learning-rate"):
                    trainer.train("synthetic", 2, 4, learning_rate_scale=scale)
                copying.assert_not_called()
        for seed in (True, False, -1, 2**32, 1.1, "17"):
            with self.subTest(seed=seed), patch("shutil.copytree") as copying:
                with self.assertRaisesRegex(ValueError, "Seed"):
                    trainer.train("synthetic", 2, 4, seed=seed)
                copying.assert_not_called()

    def test_default_generated_experiment_is_byte_identical(self):
        arguments = dict(name="synthetic", runs="/runs", data="/dataset", size=960, epochs=2)
        self.assertEqual(trainer.training_experiment(**arguments), trainer.EXP_TEMPLATE.format(**arguments))

    def test_generated_experiment_applies_scale_and_seed_to_actual_attributes(self):
        class BaseExp:
            def __init__(self):
                self.basic_lr_per_img = 0.01 / 64
                self.seed = None

        module = ModuleType("yolox.exp")
        module.Exp = BaseExp
        for scale, seed in ((0.1, 17), (1.0, 0), (0.5, 2**32 - 1), (1.0, None)):
            with self.subTest(scale=scale, seed=seed), patch.dict(sys.modules, {"yolox.exp": module}), \
                    patch("torch.multiprocessing.set_sharing_strategy"):
                namespace = {}
                source = trainer.training_experiment("synthetic", "/runs", "/data", 960, 2, scale, seed)
                exec(compile(source, "synthetic_exp", "exec"), namespace)
                experiment = namespace["Exp"]()
                self.assertAlmostEqual(experiment.basic_lr_per_img, (0.01 / 64) * scale)
                self.assertEqual(experiment.seed, seed)
                self.assertEqual(experiment.input_size, (960, 960))
                self.assertEqual(experiment.max_epoch, 2)


class FineTuningRemoteTest(RemoteWarmStartTest):
    def test_remote_summary_binds_effective_generated_experiment(self):
        sources = []

        def launch(command, **kwargs):
            sources.append((self.root / "experiment.py").read_text())
            self.output.mkdir(parents=True)
            (self.output / "best_ckpt.pth").write_bytes(b"synthetic")
            process = MagicMock()
            process.stdout = []
            process.wait.return_value = 0
            return process

        with patch.object(trainer, "VOL", self.volume), patch.object(trainer, "volume"), patch.object(
                trainer.subprocess, "Popen", side_effect=launch), patch.object(
                    trainer, "predict_val", return_value={"predictions": [], "best_ap": 0.25}), patch.object(
                        trainer, "Path", side_effect=lambda value: self.root / "experiment.py"
                        if str(value) == "/tmp/aim_exp.py" else Path(value)):
            trainer.train("synthetic", 2, 4, "datasets/synthetic", self.relative, self.digest,
                          learning_rate_scale=0.1, seed=17)
        summary = json.loads((self.output / "summary.json").read_text())
        self.assertEqual(summary["fine_tuning"], {
            "learning_rate_scale": 0.1, "seed": 17,
            "experiment_sha256": hashlib.sha256(sources[0].encode()).hexdigest()})


if __name__ == "__main__":
    unittest.main()
