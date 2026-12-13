"""Train separate minimax regressors; n<=7 train, n=8 validation."""
import argparse
import copy
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

ROOT = Path(__file__).resolve().parent


def model():
    return nn.Sequential(nn.Linear(8, 64), nn.ReLU(), nn.Linear(64, 64),
                         nn.ReLU(), nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 1))


def metrics(y, prediction):
    error = prediction - y
    rounded_error = np.floor(prediction + 0.5) - y
    return dict(rmse=float(np.sqrt(np.mean(error ** 2))),
                mae=float(np.mean(np.abs(error))),
                r2=float(1 - np.sum(error ** 2) / np.sum((y-y.mean()) ** 2)),
                rounded_mse=float(np.mean(rounded_error ** 2)),
                exact_rate=float(np.mean(rounded_error == 0)),
                max_error=float(np.max(np.abs(error))))


def train(mode, args):
    torch.manual_seed(args.seed)
    rng = np.random.default_rng(args.seed)
    path = ROOT / 'data' / 'nn' / f'{mode}_n2-8.npz'
    with np.load(path, allow_pickle=False) as data:
        X, y, sizes = data['X'], data['y'], data['n']
        names = data['feature_names'].tolist()
    assert X.shape == (len(y), 8) and np.isfinite(X).all() and np.isfinite(y).all()
    train_mask, valid_mask = sizes <= 7, sizes == 8
    assert train_mask.any() and valid_mask.any()
    mean = X[train_mask].mean(axis=0)
    scale = X[train_mask].std(axis=0)
    scale[scale == 0] = 1
    xs = torch.from_numpy((X - mean) / scale)
    ys = torch.from_numpy(y)
    xt, yt = xs[train_mask], ys[train_mask]
    xv, yv = xs[valid_mask], ys[valid_mask]
    net = model()
    optimizer = torch.optim.Adam(net.parameters(), lr=0.001, weight_decay=1e-5)
    best, best_epoch, best_state = float('inf'), 0, None
    history = []
    for epoch in range(1, args.epochs + 1):
        net.train()
        order = rng.permutation(len(xt))
        for start in range(0, len(order), 256):
            batch = order[start:start + 256]
            optimizer.zero_grad()
            loss = nn.functional.mse_loss(net(xt[batch]).squeeze(-1), yt[batch])
            loss.backward()
            optimizer.step()
        net.eval()
        with torch.no_grad():
            train_loss = nn.functional.mse_loss(net(xt).squeeze(-1), yt).item()
            valid_loss = nn.functional.mse_loss(net(xv).squeeze(-1), yv).item()
        history.append(dict(epoch=epoch, train_mse=train_loss, valid_mse=valid_loss))
        if valid_loss < best:
            best, best_epoch, best_state = valid_loss, epoch, copy.deepcopy(net.state_dict())
        if epoch == 1 or epoch % 100 == 0:
            print(f'{mode} epoch={epoch} train_rmse={train_loss**0.5:.4f} valid_rmse={valid_loss**0.5:.4f}', flush=True)
        if epoch - best_epoch >= args.patience:
            break
    net.load_state_dict(best_state)
    with torch.no_grad():
        prediction = net(xs).squeeze(-1).numpy()
    design = np.column_stack([np.ones(len(X)), X]).astype(np.float64)
    weights = np.linalg.lstsq(design[train_mask], y[train_mask], rcond=None)[0]
    baseline = design @ weights
    output = ROOT / 'data' / 'nn' / 'models'
    output.mkdir(parents=True, exist_ok=True)
    checkpoint = output / f'{mode}_mlp.pt'
    torch.save(dict(state_dict=best_state, mean=torch.from_numpy(mean),
                    scale=torch.from_numpy(scale), feature_names=names, mode=mode,
                    architecture=[8, 64, 64, 32, 1], activation='ReLU',
                    best_epoch=best_epoch, seed=args.seed), checkpoint)
    # Check that the saved model reproduces the predictions exactly.
    saved = torch.load(checkpoint, weights_only=True)
    restored = model()
    restored.load_state_dict(saved['state_dict'])
    restored.eval()
    with torch.no_grad():
        actual = restored((torch.from_numpy(X)-saved['mean'])/saved['scale']).squeeze(-1).numpy()
    np.testing.assert_array_equal(actual, prediction)
    report = dict(mode=mode, seed=args.seed, features=names,
                  split='train n=2..7; validation n=8 (used for early stopping, not independent test)',
                  train_count=int(train_mask.sum()), validation_count=int(valid_mask.sum()),
                  best_epoch=best_epoch, epochs_run=epoch,
                  config=dict(architecture=[8,64,64,32,1], activation='ReLU',
                              optimizer='Adam', lr=0.001, weight_decay=1e-5,
                              batch_size=256, patience=args.patience, max_epochs=args.epochs),
                  mlp_train=metrics(y[train_mask], prediction[train_mask]),
                  mlp_validation=metrics(y[valid_mask], prediction[valid_mask]),
                  linear_train=metrics(y[train_mask], baseline[train_mask]),
                  linear_validation=metrics(y[valid_mask], baseline[valid_mask]),
                  linear_weights=weights.tolist(), history=history)
    (output / f'{mode}_report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    np.savez_compressed(output / f'{mode}_validation.npz', X=X[valid_mask],
                        y=y[valid_mask], prediction=prediction[valid_mask], baseline=baseline[valid_mask])
    print(f'{mode}: best epoch {best_epoch}; MLP {report["mlp_validation"]}; linear {report["linear_validation"]}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--epochs', type=int, default=1500)
    parser.add_argument('--patience', type=int, default=200)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    for mode in ('single', 'full'):
        train(mode, args)


if __name__ == '__main__':
    main()
