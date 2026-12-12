# Bravais Fix

Bravais Fix resolves integer-coordinate ambiguity in weighted observations. It is suitable as a small reference solver for quantized calibration and synthetic lattice experiments.

## Run locally

Use Python **3.11.2**. The library uses the standard library and runs offline. Run commands from the repository root.

```sh
python3 --version
python3 -m compileall -q bravaisfix
python3 -m bravaisfix.demo closest
```

## Python example

```python
from fractions import Fraction
from bravaisfix import Basis, Problem, nearest

lattice = Basis(((7, 1), (42, 7)))
answer = nearest(Problem(lattice, (Fraction(11, 2), Fraction(3, 2))))
assert answer.certificate.complete
print(answer.candidates[0].coefficients)
```

## Workflows

| Command | Check |
| --- | --- |
| `python3 -m bravaisfix.demo closest` | 原坐标最优点等于独立坐标盒枚举 |
| `python3 -m bravaisfix.demo restricted` | 闭球候选等于逐点筛选且包含边界 |
| `python3 -m bravaisfix.demo shortest` | 找到原始最短非零向量及其反号 |
| `python3 -m bravaisfix.demo ties` | 两个等距候选与次优差为零相符 |
| `python3 -m bravaisfix.demo limits` | 零预算时保留不完整状态和剩余配额 |
| `python3 -m bravaisfix.demo shared` | 从不同原点求出的同一物理候选一致 |
| `python3 -m bravaisfix.demo frontier` | 有限次逐步推进后与既有闭球枚举的候选及排序一致 |
| `python3 -m bravaisfix.quant.demo` | 二维量化器：覆盖认证、精确校准、裁决顺序与设备验收 |

### Shared 2-D lattice quantizer

`bravaisfix.quant` calibrates a lattice quantizer shared by independent
inference devices.  It certifies every nearest codeword over the deployment
region with exact rational Voronoi cells, integrates point/segment/polygon
calibration records (occupancy, two-class hit quality, expected squared
reconstruction error), chooses a cross-device tie-break order under occupancy
and false-positive caps (or explicitly rejects deployment), and accepts a
device only when the full batch, calibration version and every physical
codeword, rational score and class match.  Equivalent bases and calibration
re-sharding cannot change any result.

See [PROJECT_SPEC.md](PROJECT_SPEC.md) for input contracts and limits.
