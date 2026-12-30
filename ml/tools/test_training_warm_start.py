"""Offline warm-start contracts; toy CPU tensors, no training or model inference."""

from contextlib import nullcontext
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import torch

from ml.tools import run_budget_training_smoke as smoke
from ml.tools.test_training_contract import DatasetFixture, trainer


class WarmStartFixture(DatasetFixture):
    def setUp(self):
        super().setUp()
        self.expected = {'backbone.weight': torch.ones((2, 3)),
                         'head.cls_preds.0.weight': torch.ones((4, 2, 1, 1)),
                         'head.cls_preds.0.bias': torch.zeros(4)}
        self.checkpoint = self.root / 'basketball.pth'
        self.write_checkpoint()
        self.experiment = SimpleNamespace(num_classes=80,
                                          get_model=lambda: SimpleNamespace(state_dict=lambda: self.expected))
        self.architecture = patch('yolox.exp.get_exp', return_value=self.experiment)
        self.architecture.start()
        self.addCleanup(self.architecture.stop)

    def write_checkpoint(self, **changes):
        state = {'model': copy.deepcopy(self.expected), 'num_classes': 4, 'input_size': 960}
        state.update(changes)
        torch.save(state, self.checkpoint)

    def inspect(self):
        return trainer.inspect_basketball_checkpoint(self.checkpoint)


class CheckpointInspectionTest(WarmStartFixture):
    def test_valid_export_binds_bytes_and_architecture(self):
        with patch('torch.load', wraps=torch.load) as load:
            report = self.inspect()
        self.assertEqual(load.call_args.kwargs, {'map_location': 'cpu', 'weights_only': True})
        self.assertEqual(report['sha256'], hashlib.sha256(self.checkpoint.read_bytes()).hexdigest())
        self.assertEqual(report['size_bytes'], self.checkpoint.stat().st_size)
        self.assertEqual(report['state_tensors'], 3)
        self.assertEqual(report['architecture'], 'yolox-m')
        self.assertEqual(self.experiment.num_classes, 4)
        self.assertEqual(report['historical_label_provenance'], 'not_established_by_checkpoint_inspection')

    def test_wrong_class_resolution_and_missing_metadata_reject(self):
        for changes in ({'num_classes': 80}, {'num_classes': 4.0}, {'input_size': 640},
                        {'input_size': '960'}, {'model': []}):
            with self.subTest(changes=changes):
                self.write_checkpoint(**changes)
                with self.assertRaisesRegex(ValueError, 'AIM model export'):
                    self.inspect()

    def test_missing_and_extra_state_keys_reject(self):
        for state in ({}, {**self.expected, 'unexpected': torch.ones(1)}):
            with self.subTest(keys=list(state)):
                self.write_checkpoint(model=state)
                with self.assertRaisesRegex(ValueError, 'state keys'):
                    self.inspect()

    def test_incompatible_nonfinite_and_nontensor_weights_reject(self):
        for replacement in (torch.ones((80, 2, 1, 1)), torch.ones((4, 2, 1, 1), dtype=torch.float64),
                            torch.full((4, 2, 1, 1), float('nan')),
                            torch.full((4, 2, 1, 1), float('inf')), 'not a tensor'):
            with self.subTest(replacement=str(replacement)):
                state = copy.deepcopy(self.expected)
                state['head.cls_preds.0.weight'] = replacement
                self.write_checkpoint(model=state)
                with self.assertRaisesRegex(ValueError, 'tensor shape, dtype or finite'):
                    self.inspect()

    def test_size_limit_rejects_before_deserialization(self):
        with patch.object(trainer, 'MAX_FILE_BYTES', 1), patch('torch.load') as load:
            with self.assertRaisesRegex(ValueError, 'byte limit'):
                self.inspect()
        load.assert_not_called()

    def test_empty_checkpoint_rejects_before_deserialization(self):
        self.checkpoint.write_bytes(b'')
        with patch('torch.load') as load, self.assertRaisesRegex(ValueError, 'empty'):
            self.inspect()
        load.assert_not_called()

    def test_model_inspection_preserves_cpu_random_state(self):
        def get_model():
            torch.rand(8)
            return SimpleNamespace(state_dict=lambda: self.expected)

        self.experiment.get_model = get_model
        before = torch.random.get_rng_state().clone()
        self.inspect()
        self.assertTrue(torch.equal(before, torch.random.get_rng_state()))


class RemoteWarmStartTest(WarmStartFixture):
    def setUp(self):
        super().setUp()
        self.volume = self.root / 'volume'
        self.volume.mkdir()
        shutil.copytree(self.dataset, self.volume / 'datasets/synthetic')
        self.digest = hashlib.sha256(self.checkpoint.read_bytes()).hexdigest()
        self.relative = f'initializations/synthetic/{self.digest}.pth'
        destination = self.volume / self.relative
        destination.parent.mkdir(parents=True)
        shutil.copyfile(self.checkpoint, destination)
        self.output = self.volume / 'runs/synthetic'
        self.output.mkdir(parents=True)
        self.sentinel = self.output / 'preserve-existing-run'
        self.sentinel.write_text('preserve')

    def test_path_and_hash_contract_rejects_before_dataset_copy(self):
        invalid = [('../weights.pth', self.digest), (self.relative, None),
                   (None, self.digest), (self.relative, self.digest.upper()),
                   (self.relative.replace('synthetic', 'other'), self.digest)]
        for relative, digest in invalid:
            with self.subTest(relative=relative, digest=digest), patch('shutil.copytree') as copying:
                with self.assertRaisesRegex(ValueError, 'run-scoped'):
                    trainer.train('synthetic', 2, 4, 'datasets/synthetic', relative, digest)
                copying.assert_not_called()

    def test_changed_bytes_preserve_previous_run_and_never_train(self):
        self.write_checkpoint(input_size=640)
        shutil.copyfile(self.checkpoint, self.volume / self.relative)
        with patch.object(trainer, 'VOL', self.volume), patch.object(trainer.subprocess, 'Popen') as process:
            with self.assertRaises(ValueError):
                trainer.train('synthetic', 2, 4, 'datasets/synthetic', self.relative, self.digest)
        self.assertEqual(self.sentinel.read_text(), 'preserve')
        process.assert_not_called()

    def test_hash_mismatch_preserves_previous_run(self):
        state = copy.deepcopy(self.expected)
        state['backbone.weight'] *= 2
        self.write_checkpoint(model=state)
        shutil.copyfile(self.checkpoint, self.volume / self.relative)
        with patch.object(trainer, 'VOL', self.volume), patch.object(trainer.subprocess, 'Popen') as process:
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                trainer.train('synthetic', 2, 4, 'datasets/synthetic', self.relative, self.digest)
        self.assertTrue(self.sentinel.exists())
        process.assert_not_called()

    def test_volume_symlink_escape_preserves_previous_run(self):
        destination = self.volume / self.relative
        destination.unlink()
        destination.symlink_to(self.checkpoint)
        with patch.object(trainer, 'VOL', self.volume), patch.object(trainer.subprocess, 'Popen') as process:
            with self.assertRaisesRegex(ValueError, 'escapes the training volume'):
                trainer.train('synthetic', 2, 4, 'datasets/synthetic', self.relative, self.digest)
        self.assertTrue(self.sentinel.exists())
        process.assert_not_called()

    def test_valid_remote_uses_private_snapshot_and_records_initialization(self):
        snapshots = []

        def launch(command, **kwargs):
            snapshot = Path(command[command.index('-c') + 1])
            self.assertNotEqual(snapshot, self.volume / self.relative)
            self.assertEqual(hashlib.sha256(snapshot.read_bytes()).hexdigest(), self.digest)
            snapshots.append(snapshot)
            self.output.mkdir(parents=True)
            (self.output / 'best_ckpt.pth').write_bytes(b'synthetic result')
            process = MagicMock()
            process.stdout = []
            process.wait.return_value = 0
            return process

        with patch.object(trainer, 'VOL', self.volume), patch.object(trainer, 'volume'), patch.object(
                trainer.subprocess, 'Popen', side_effect=launch), patch.object(
                    trainer, 'predict_val', return_value={'predictions': [], 'best_ap': 0.25}), patch.object(
                        trainer, 'Path', side_effect=lambda value: self.root / 'experiment.py'
                        if str(value) == '/tmp/aim_exp.py' else Path(value)):
            trainer.train('synthetic', 2, 4, 'datasets/synthetic', self.relative, self.digest)
        summary = json.loads((self.output / 'summary.json').read_text())
        self.assertEqual(summary['initialization']['sha256'], self.digest)
        self.assertEqual(summary['initialization']['mode'], 'basketball_warm_start')
        self.assertEqual(summary['initialization']['optimizer_state'], 'not_resumed')
        self.assertEqual(len(snapshots), 1)
        self.assertFalse(snapshots[0].exists())
        self.assertTrue((self.volume / self.relative).exists())


class BoundedWarmStartLaunchTest(WarmStartFixture):
    def invoke(self, launch):
        subject = MagicMock()
        subject.validate_run_name = trainer.validate_run_name
        subject.validate_training_dataset = trainer.validate_training_dataset
        subject.inspect_basketball_checkpoint = trainer.inspect_basketball_checkpoint
        subject.train.with_options.return_value.spawn.return_value.object_id = 'synthetic-call'
        args = ['smoke', '--name', 'synthetic', '--init-checkpoint', str(self.checkpoint)]
        if launch:
            args.append('--launch')
        with patch.object(smoke, 'ML', self.root), patch.object(smoke, 'load_trainer', return_value=subject), \
                patch.object(sys, 'argv', args), patch.dict(sys.modules, {
                    'modal': SimpleNamespace(enable_output=lambda: nullcontext())}), patch('builtins.print'):
            smoke.main()
        report = json.loads((self.root / 'data/experiments/synthetic/experiment.json').read_text())
        return subject, report

    def test_prepare_only_stages_unchanged_checkpoint_without_remote_calls(self):
        original = self.checkpoint.read_bytes()
        subject, report = self.invoke(False)
        self.assertEqual(report['initialization']['sha256'], hashlib.sha256(original).hexdigest())
        self.assertEqual(self.checkpoint.read_bytes(), original)
        self.assertEqual((self.root / 'data/experiments/synthetic/initialization.pth').read_bytes(), original)
        subject.app.run.assert_not_called()
        subject.train.with_options.assert_not_called()
        subject.volume.batch_upload.assert_not_called()

    def test_warm_launch_keeps_l4_budget_bounds_and_avoids_coco_weights(self):
        subject, report = self.invoke(True)
        digest = report['initialization']['sha256']
        relative = f'initializations/synthetic/{digest}.pth'
        subject.train.with_options.assert_called_once_with(
            gpu='L4', cpu=(2, 2), memory=(8192, 8192), timeout=900, retries=0, max_containers=1)
        subject.train.with_options.return_value.spawn.assert_called_once_with(
            'synthetic', 2, 4, 'datasets/synthetic', relative, digest)
        subject.volume.listdir.assert_not_called()
        upload = subject.volume.batch_upload.return_value.__enter__.return_value
        upload.put_file.assert_called_once_with(
            str(self.root / 'data/experiments/synthetic/initialization.pth'), f'/{relative}')
        self.assertEqual(report['status'], 'completed')

    def test_invalid_checkpoint_rejects_before_experiment_or_remote_app(self):
        self.write_checkpoint(num_classes=80)
        subject = MagicMock()
        subject.validate_run_name = trainer.validate_run_name
        subject.inspect_basketball_checkpoint = trainer.inspect_basketball_checkpoint
        args = ['smoke', '--name', 'synthetic', '--init-checkpoint', str(self.checkpoint), '--launch']
        with patch.object(smoke, 'ML', self.root), patch.object(smoke, 'load_trainer', return_value=subject), \
                patch.object(sys, 'argv', args), self.assertRaises(ValueError):
            smoke.main()
        self.assertFalse((self.root / 'data/experiments/synthetic').exists())
        subject.app.run.assert_not_called()
        subject.train.with_options.assert_not_called()
        subject.volume.batch_upload.assert_not_called()


if __name__ == '__main__':
    unittest.main()
