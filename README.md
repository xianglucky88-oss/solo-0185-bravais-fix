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

## 多采集端折返定位、分类与交接核对（relay）

`bravaisfix.relay` 是建立在内核之上的应用层，全程使用 `Fraction` 精确有理运算：

- `wraparound.py`：按逐坐标有理周期把读数折算到最短代表，给出每端折返平方误差，整圈等价读数误差完全相同；
- `localize.py`：枚举请求的原格基闭坐标盒，求联合加权误差最小的**全部**物理格点（含并列），逐端误差随候选交付；缺有效回报、盒内无格点分别标记，重送去重，一条缺报不阻塞其他请求；
- `classify.py`：按声明的物理坐标系数、逐端误差系数与偏置逐候选给出有理分数，以候选分数的最小/最大值为上下界，全达门槛判正、全严格低于判负、跨门槛判歧义；
- `ingest.py`：按 `(请求, 采集端, 规范读数)` 去重，换站、乱序、重送后汇聚结果与集中处理精确一致；
- `reconcile.py`：值班员从原始回报独立复算，按物理格点身份（原格基系数）核对定位候选/逐端误差与分类身份/分数上下界/类别，分别归因定位报告或分类交接，候选顺序不同不影响结论。

```sh
python3 -I bravaisfix/relay/demo.py
python3 -I tests/relay_test.py
```

See [PROJECT_SPEC.md](PROJECT_SPEC.md) for input contracts and limits.
