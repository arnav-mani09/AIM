"""Bounded offline adaptation of cloned jersey heads; no backbone or file writes."""

import copy
import math

import torch
import torch.nn as nn
import torch.nn.functional as functional

try:
    from .jersey_model import encode
except ImportError:
    from jersey_model import encode


def fit_heads(model, features, numbers, *, steps=40, learning_rate=0.001, seed=0):
    if type(steps) is not int or steps <= 0:
        raise ValueError('Steps must be a positive integer')
    if (not isinstance(learning_rate, (int, float)) or isinstance(learning_rate, bool)
            or not math.isfinite(learning_rate) or learning_rate <= 0):
        raise ValueError('Learning rate must be positive and finite')
    if type(seed) is not int or not 0 <= seed < 2 ** 63:
        raise ValueError('Seed must be a nonnegative integer below 2**63')
    if (not isinstance(features, torch.Tensor) or features.device.type != 'cpu'
            or features.dtype != torch.float32 or features.ndim != 2
            or not features.shape[0] or not features.shape[1]
            or not torch.isfinite(features).all().item()):
        raise ValueError('Features must be a nonempty finite CPU float32 matrix')
    if not isinstance(numbers, (list, tuple)) or len(numbers) != len(features):
        raise ValueError('A valid number label is required for every feature row')
    targets = torch.tensor([encode(number) for number in numbers], dtype=torch.long)
    originals = {}
    for name, outputs in [('length', 2), ('first', 10), ('second', 10)]:
        head = getattr(model, name, None)
        if (not isinstance(head, nn.Linear) or head.in_features != features.shape[1]
                or head.out_features != outputs
                or any(not torch.isfinite(parameter).all().item() for parameter in head.parameters())):
            raise ValueError('Model must contain three compatible finite linear jersey heads')
        originals[name] = head
    heads = nn.ModuleDict({name: copy.deepcopy(head).to(device='cpu', dtype=torch.float32)
                           for name, head in originals.items()})
    for parameter in heads.parameters():
        parameter.requires_grad_(True)
    inputs = features.detach().clone()
    losses = []
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seed)
        optimizer = torch.optim.AdamW(heads.parameters(), lr=learning_rate, weight_decay=0.0001)
        for _ in range(steps):
            length, first, second = (heads[name](inputs) for name in ('length', 'first', 'second'))
            loss = (functional.cross_entropy(length, targets[:, 0])
                    + functional.cross_entropy(first, targets[:, 1])
                    + functional.cross_entropy(second, targets[:, 2], ignore_index=-100, reduction='sum')
                    / (targets[:, 2] != -100).sum().clamp_min(1))
            if not torch.isfinite(loss).item():
                raise RuntimeError('Head adaptation produced a nonfinite loss')
            optimizer.zero_grad()
            loss.backward()
            if any(parameter.grad is None or not torch.isfinite(parameter.grad).all().item()
                   for parameter in heads.parameters()):
                raise RuntimeError('Head adaptation produced nonfinite gradients')
            optimizer.step()
            if any(not torch.isfinite(parameter).all().item() for parameter in heads.parameters()):
                raise RuntimeError('Head adaptation produced nonfinite weights')
            losses.append(float(loss.detach()))
    return heads.eval(), losses
