# 在线格点交接策略与回执核对

本目录在既有 `bravaisfix` 精确格点/度量能力之上，增加了一个可安装、可回放、可核对的在线交接策略子包：

```text
bravaisfix/handoff/
├── model.py      # 声明、物理码字、更新序列、精确向量与哈希规范化
├── solver.py     # 有限声明序列上的精确因果 minimax 综合
├── runtime.py    # 逐轮发码、切点交接、冲突停发与同码流回放
├── ledger.py     # 已发码哈希链、独立审计、实收回执与连续前缀
├── factory.py    # 复用既有 nearest/bounded 搜索生成格点码字
├── cli.py         # 端到端演示
└── __main__.py    # python -m bravaisfix.handoff
```

测试位于 `tests/test_handoff.py`，共 11 个用例。

## 1. 精确状态模型

所有向量都使用 `int` 或 `Fraction`，距离按公开的正对角 `Metric` 计算平方值。设：

- 公开初始重建值为 \(R_0\)；
- 公开初始参考累计值为 \(Y_0\)；
- 实际序列 \(s\) 第 \(t\) 轮取得更新增量 \(u_{s,t}\)；
- 第 \(t\) 轮从公开码字集 \(C_t\) 中发出物理格点码字 \(c_t\)。

则逐轮交付的重建和参考累计为：

\[
R_t=R_0+\sum_{i=1}^{t}c_i,\qquad
Y_{s,t}=Y_0+\sum_{i=1}^{t}u_{s,i},
\]

累计重建偏差向量与平方损失为：

\[
E_{s,t}=R_t-Y_{s,t},\qquad
L_{s,t}=M(E_{s,t},E_{s,t}).
\]

声明中的 `bounds2[t]` 是第 \(t\) 轮允许的**累计偏差平方界**，因此必须满足
`L_{s,t} <= bounds2[t]`。目标是最小化：

\[
\Pi^*=\min_{\pi\text{ 因果且全程可行}}
\max_{s\in S}\sum_{t=1}^{H}w_tL_{s,t}.
\]

若输入的是绝对观测点，可用 `UpdateSequence.from_absolute_targets(...)` 转成增量；这与下游只用物理码字累加重建值的核对方式一致。

## 2. 安装时的精确策略综合

`install_policy(declaration)` 构造有限场景前缀树，并做精确反向归纳。策略节点包含：

```text
(已完成轮数 t, 已观测更新前缀 h, 当前累计偏差 E)
```

在第 \(t+1\) 轮观测到实际更新 \(u\) 后，对每个公开码字 \(c\in C_{t+1}\) 计算：

\[
E'=E+c-u,\qquad
Q(c)=w_{t+1}M(E',E')+V_{t+1}(h+(u),E').
\]

只有满足当轮界且后继状态存在可行策略的码字才进入候选；同一信息节点按

```text
(总最坏损失, 原始系数字典序, code_id)
```

做唯一确定性裁决。节点值为：

\[
V_t(h,E)=\max_{u\text{ 可能出现}}
\min_{c\text{ 可行}}Q(c).
\]

因此：

- 得到的 `policy.worst_cost2` 就是声明序列集合上的精确最优最坏平方损失和；
- 同一声明、同一安装代码和同一实际输入永远得到同一码字；
- 最近点查询只被 `factory.py` 用来生成/选择单轮格点候选，不再单独决定跨轮可行性；
- 若某个根分支不存在任何因果在线策略，`install_policy` 在发出第一轮之前抛出
  `PolicyInfeasible`。测试 `test_offline_feasible_but_online_impossible_is_rejected_first`
  同时用独立笛卡尔枚举证明：两个序列事后各自都能找到完整码路径，但第一轮相同观测迫使在线策略二选一，故必须拒绝安装。

## 3. 切点、接班与码流不变性

切点只属于公开声明 `Declaration.cut_points`，不进入优化目标，也不改变策略表。运行时：

1. `PolicySession.send_update(update)` 只在发码前接收当轮实际更新；
2. 策略通过不透明 `Checkpoint(state_id, round, error, policy_digest)` 推进；
3. `HandoffCoordinator.handoff(...)` 只接受已声明且恰好完成的切点；
4. `PolicySession.resume(...)` 把 checkpoint、轮次和累计偏差交给接班端；
   `HandoffPacket` 不包含旧原始更新向量；
5. 旧 duty 在交接后继续发码、重复使用同一切点、重复接班或 epoch 冲突时，协调器进入
   `stopped=True`，后续发送抛出 `HandoffConflict` / `SendingStopped`；
6. 轮次和回执前缀单调推进，迟到的旧进度或重复回执不会回退轮次。

`run_sequence(policy, sequence, handoff_schedule=...)` 可分别以无交接、单个切点和全部切点回放同一实际序列。测试与 CLI 都断言所有切点计划产生完全相同的物理码流。`evaluate_declaration(policy, handoff_schedule=...)` 会回放全部公开序列，并核对实际实现的最坏总损失等于综合值 `policy.worst_cost2`。

## 4. 已发码记录与下游回执

### 控制端发布

`PublicationLog.publish_outcome(...)` 按轮次生成只追加记录，记录包含：

- 轮次；
- 物理码字向量和原始基系数；
- 发码方重建值与累计偏差；
- 声明/策略摘要；
- 上一条记录哈希与本条 SHA-256 哈希。

`audit_publication_records(...)` / `IndependentAuditor` 可由导出的记录独立核对哈希链、轮次连续、码字确属公开原始格点，以及发码方重建值等于物理码流累加。

### 下游实收回执

`Receipt(receipt_id, round, received_code, reported_reconstruction)` 进入
`ConfirmationLedger` 后：

- 相同 `receipt_id` 且载荷相同的回执重复到达时只生效一次；同一轮出现不同回执或同一 ID 复用不同内容时标记冲突/拒绝；
- 乱序回执先填入对应轮次空位；未来轮的累计核对在更早回执到齐后自动补算；
- 从第 1 轮开始重建连续确认前缀；
- `earliest_issue()` 返回最早的缺失轮或被拒轮；
- `confirmed_prefix` / `confirmed_rounds()` 始终表示仍可读的已确认连续前缀。

每轮下游确认的两条硬条件是：

1. `receipt.received_code == publication[round].code`（物理向量逐分量相等）；
2. 用该轮及之前**实收码字**和公开 `R0` 重算：

\[
\widehat R_t=R_0+\sum_{i=1}^{t}c_i^{\text{received}},
\]

且 `receipt.reported_reconstruction == \widehat R_t`（精确 `Fraction` 比较）。

第二项只使用物理码字、轮次和公开初始重建值，不使用发码方报告的累计偏差。因此即使发码方自己的累计偏差合规，只要实收码字被篡改或接收端累计值不符合其实际连续码流，该轮仍会被拒绝；测试覆盖了这两类故障和乱序补齐。

## 5. 运行检查

```sh
# 新增策略/协议测试
python3 -m unittest discover -s tests -v

# 既有 bravaisfix 工作流
python3 -m compileall -q bravaisfix
for w in closest restricted shortest ties limits shared frontier; do
  python3 -m bravaisfix.demo "$w"
done

# 三轮回放、两个切点、哈希链和乱序回执端到端演示
python3 -m bravaisfix.handoff.cli demo
# 等价入口
python3 -m bravaisfix.handoff demo
```

CLI 演示的最优实例中，两个序列在第一轮都观测到增量 `0`；只做单轮最近点查询会选码字 `0`，但在第二轮平方界 `36` 下，序列 A 的后续累计误差为 `-10`、平方损失 `100`，该贪心路径会越界。跨轮精确综合选择物理码字 `4`，使两个后续方向的累计误差都为 \(\pm6\)，在满足所有界的同时取得精确最优最坏总损失 `52`；三复发局加入第三轮零更新后最坏总损失为 `88`，且无交接、切点 `1`、切点 `2`、切点 `(1,2)` 的码流均为 `(4, 0, 0)`。
