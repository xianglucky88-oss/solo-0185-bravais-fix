# Bravais Fix 算法规格

把整数基和有理观测转成受限最近格点候选，核对坐标变换、坐标同余、距离边界及预算内的最优性证明。

## Coordinates and metric

Input columns are integer vectors. Targets and positive diagonal weights use integers or `Fraction`. Full column rank is checked when preparing a search. A candidate carries both its original integer coefficients and its ambient vector.

## Reduction and bounds

Weighted exact Gram–Schmidt and integer basis updates drive the reduction. The nearest-plane seed supplies a finite bound. A triangular search accumulates squared residuals, including the component outside the basis span.

## Search results

`bounded` includes the radius boundary and applies coefficient intervals and linear congruences in original coordinates. `limit` returns the best candidates ordered by distance and original coefficients. `shortest` excludes zero. `ties` keeps a proven minimizer if the tie pass runs out of budget.

## Certificates and size

Node exhaustion produces a partial result with a lower bound for an unvisited branch. The structural verifier checks reported values and basis equivalence. Dense rational arithmetic and worst-case enumeration limit intended use to small dimensions. Basis rank is capped at 24.

## 分段推进模约束最优优先搜索

Use `BallSearch(problem, radius2, constraints=..., limit=...)` to keep an in-memory search frontier and `advance(nodes)` to spend additional nodes. Single-layer congruences intersect as integer progressions, including non-coprime moduli. Coupled constraints propagate necessary divisibility into the frontier and are checked in caller coordinates at the leaf. Each partial snapshot reports the smallest live distance bound. Top-k completion processes all potentially tied branches. Frontier memory depends on the number of live parent streams.

## 共享二维格点量化器（`bravaisfix.quant`）

多台推理设备共用同一二维格点量化器，全部判定基于物理格点与精确有理数，因此换等价格基或重划校准分片都不改变结果。

- **覆盖认证**：`build_cells` 用平分线半平面裁剪部署矩形，独立枚举每个区域顶点的最近点并在内部网格上复核；闭单元面积恰好等于部署域面积。二维 Voronoi 棱面只可能来自最近邻，相关向量提取为常量规模，候选发现关于格点数近线性。
- **三类校准记录**：点质量、非退化闭线段（按长度）、有界凸多边形（按面积）上均匀读数。线段以单元多边形做精确有理裁剪，平分线重合区间作为显式并列分片；多边形用散度定理精确计算面积与一、二阶矩，给出归一化码字占用率、两类命中质量（TP/FP/TN/FN）和期望平方重建误差。
- **裁决顺序**：`choose_order` 只对并列位置做排列，在满足每个码字占用上限与负例误判质量上限的顺序中最大化正例正确判正质量，再按部署方名单取字典序最早；无合规顺序时抛 `NoFeasibleOrder` 明确拒绝部署。
- **在线量化与验收**：`Quantizer` 仅量化到原度量下的最近物理格点，并列按固定顺序裁定；`FixedModel` 给出每码字有理分数，分数达门槛判正。`accept_device` 区分样本未齐、校准版本错误与首个不符样本，并列码字即使同分同类也核对实际物理码字；验收不改变已得出的校准结果。

## Module map

| Module | Responsibility |
| --- | --- |
| `bravaisfix/affine.py` | Shift observations by a known lattice point and restore the coordinates. |
| `bravaisfix/ambiguity.py` | Find all minimizers with one budget and preserve the known optimum on cutoff. |
| `bravaisfix/babai.py` | Obtain a finite initial radius by backward nearest-plane rounding. |
| `bravaisfix/basis.py` | Immutable integer columns, with dimensions bounded for exact search. |
| `bravaisfix/bounded.py` | User-facing closed-ball and bounded top-k enumeration. |
| `bravaisfix/brute.py` | Independent finite Cartesian reference for small original-coordinate boxes. |
| `bravaisfix/budget.py` | Count branches even when a partial suffix cannot reach a leaf. |
| `bravaisfix/center.py` | Conditional coordinate centers given a fixed higher-coordinate suffix. |
| `bravaisfix/certificate.py` | Record what a bounded run can certify, including early termination. |
| `bravaisfix/compare.py` | Reconcile a reduced search with its unmodified-basis counterpart. |
| `bravaisfix/congruence.py` | A modular linear constraint in the original lattice coordinates. |
| `bravaisfix/constraints.py` | Closed intervals and modular filters evaluated in the caller's basis. |
| `bravaisfix/coordinates.py` | Evaluate lattice points and preserve original-coordinate identities. |
| `bravaisfix/frontier.py` | Stable nearest-first iterator over a possibly large closed integer interval. |
| `bravaisfix/fusion.py` | Reduce observations with a shared latent lattice coordinate to a weighted target. |
| `bravaisfix/geometry_report.py` | Compare ambient distance against the projected search distance components. |
| `bravaisfix/metric.py` | Positive diagonal ambient metric shared by search and verification. |
| `bravaisfix/nearest.py` | Closest lattice point from a finite nearest-plane witness. |
| `bravaisfix/numbers.py` | Exact scalar conversions for distance and interval arithmetic. |
| `bravaisfix/objective.py` | Score a physical point in the original ambient coordinates. |
| `bravaisfix/orthogonal.py` | Weighted Gram–Schmidt with exact basis dependency detection. |
| `bravaisfix/portfolio.py` | Independent targets on one lattice with a single global branch allowance. |
| `bravaisfix/precision.py` | Express lattice squared distances on a shared, lossless integer scale. |
| `bravaisfix/prepare.py` | Construct exact enumeration state with or without basis reduction. |
| `bravaisfix/problem.py` | Normalize a target and a metric against one integer lattice. |
| `bravaisfix/projection.py` | Separate in-span coordinates and irreducible ambient error. |
| `bravaisfix/quality.py` | Basis geometry for evaluating the cost of enumeration preconditioning. |
| `bravaisfix/ranking.py` | Insert candidates in certified distance and original-coordinate order. |
| `bravaisfix/reduce.py` | Exact LLL reduction with a valid partial result at the work limit. |
| `bravaisfix/rivals.py` | Bound a runner-up gap only when two distinct candidates are certified. |
| `bravaisfix/search.py` | Branch and bound in the orthogonal frame; emit original-coordinate candidates. |
| `bravaisfix/shortest.py` | Shortest nonzero vector using the best basis column as a finite upper bound. |
| `bravaisfix/squarefree.py` | Determine the primitive integer direction of a nonzero lattice vector. |
| `bravaisfix/symmetry.py` | Identify physical opposite pairs among closed-ball solutions. |
| `bravaisfix/unimodular.py` | Unimodular basis maps using a fraction-free determinant. |
| `bravaisfix/vector.py` | Exact vector operations on coordinates with strict dimensions. |
| `bravaisfix/verify.py` | Check structural validity and independently rescore every reported candidate. |
| `bravaisfix/best_first.py` | Pause and resume exact best-first lattice search at node boundaries. |
| `bravaisfix/residue_filter.py` | Project caller-coordinate congruences into each search level. |
