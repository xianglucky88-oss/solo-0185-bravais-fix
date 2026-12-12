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

## 折返读数应用层（bravaisfix.relay）

全部算术为 `Fraction`，无浮点；周期、权重、系数、偏置、门槛均接受整数或 `Fraction`。

- **折返误差（`wraparound.py`）**：坐标差 `x-r` 按正有理周期 `T` 折叠到 `(-T/2, T/2]`（半周期取唯一正代表），再按该端 `Metric` 求对角加权平方和。移动任意整数圈的读数给出完全相同的误差与规范代表。
- **定位（`localize.py`）**：`LocalizationRequest` 携带整数 `Basis`、每维一个闭整数区间的原格基盒、采集端名单（各自周期与度量）、逐端正有理权重与 `Reading` 回报。盒内笛卡尔枚举物理格点，联合误差为各端权重×折返误差之和；最小联合误差的全部格点按原格基系数身份字典序交付，附逐端误差。盒点数受 `max_points` 预算保护。缺任一有效回报返回 `no_valid_report` 并列出缺报名单；闭盒无格点返回 `no_lattice_point`；同端重送只计一次，名单外回报忽略，请求之间互不阻塞。
- **分类（`classify.py`）**：`Classifier` 声明物理坐标系数、逐端误差系数、偏置与门槛；`score = bias + Σa_k x_k + Σb_e err_e`。请求分数上下界取全部交付候选分数的最小/最大值：`lower >= threshold` 判正，`upper < threshold` 判负，否则歧义；缺报/空盒状态为 `not_classifiable`，分类端不得自行编造候选。
- **收报（`ingest.py`）**：`Inbox` 与 `dedupe_reports` 以 `(请求, 采集端, 周期规范读数)` 为去重键，忽略转发站与到达顺序；汇聚读数按名单排序，定位与判类可复现集中处理同批读数的结果。
- **交接核对（`reconcile.py`）**：`reconcile` 从原始回报独立复算最优集，再按身份集合核对。遗漏并列候选、额外候选、物理坐标/逐端误差/联合加权误差不符归因为定位报告；使用未交付候选、套用别条请求、分数或上下界或类别不符归因为分类交接。候选顺序允许不同；即使类别碰巧相同，任一项不符即整体不通过。
