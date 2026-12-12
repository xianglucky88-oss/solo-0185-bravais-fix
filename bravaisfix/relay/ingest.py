"""采集回报的收报、去重与请求归并。

回报可能经不同采集站转发（``station_id``）、乱序到达或重送。去重键只依赖
请求、采集端与读数在该端周期下的规范代表，因此：

* 相同回报重送（即使换了转发站）只纳入一次；
* 整圈等价的读数折叠为同一规范读数，参与定位时与原始读数精确同效；
* 收报顺序不影响最终定位与判类（定位端本身按格点身份字典序输出）。
"""
from dataclasses import dataclass

from .wraparound import Reading


@dataclass(frozen=True)
class ReportRecord:
    """带收报溯源的一次回报；规范化后再参与去重。"""

    request_id: str
    endpoint_id: str
    values: tuple
    station_id: str = ''
    sequence: int = 0

    def canonical_key(self, spec):
        reading = Reading(self.endpoint_id, self.values)
        return (self.request_id, self.endpoint_id, reading.equivalent_under(spec))


def dedupe_reports(records, specs):
    """按 ``(请求, 采集端, 规范读数)`` 去重，保留首次到达的记录。

    specs 为 ``endpoint_id -> EndpointSpec`` 映射。返回
    ``(unique_records, duplicate_records)``，两者顺序均与首次/重复出现顺序一致。
    """
    seen = set()
    unique, duplicates = [], []
    for record in records:
        spec = specs.get(record.endpoint_id)
        if spec is None:
            # 名单外回报不纳入，也不视为重送。
            continue
        key = record.canonical_key(spec)
        if key in seen:
            duplicates.append(record)
        else:
            seen.add(key)
            unique.append(record)
    return tuple(unique), tuple(duplicates)


class Inbox:
    """按请求累积去重后的回报，直到采集端名单收齐。

    本类不做调度决策，只保证同批读数无论到达顺序、转发站或重送次数，
    汇聚出的 :class:`~bravaisfix.relay.wraparound.Reading` 集合逐字节相同
    （按采集端名单排序），从而让定位与判类可复现集中处理的结果。
    """

    def __init__(self, requests):
        self._specs = {}
        self._rosters = {}
        for request in requests:
            self._rosters[request.request_id] = tuple(
                spec.endpoint_id for spec in request.endpoints)
            for spec in request.endpoints:
                self._specs[spec.endpoint_id] = spec
        self._seen = {}
        self._readings = {request_id: {} for request_id in self._rosters}
        self.duplicates = []

    def add(self, record):
        """收下一条 :class:`ReportRecord`；重送/整圈等价回报返回 ``False``。"""
        if record.request_id not in self._rosters:
            return False
        spec = self._specs.get(record.endpoint_id)
        if spec is None:
            return False
        key = record.canonical_key(spec)
        if key in self._seen.setdefault(record.request_id, set()):
            self.duplicates.append(record)
            return False
        self._seen[record.request_id].add(key)
        # 存放规范代表读数：整圈等价读数参与计算时完全一致。
        canonical = Reading(record.endpoint_id,
                            Reading(record.endpoint_id, record.values).equivalent_under(spec))
        self._readings[record.request_id][record.endpoint_id] = canonical
        return True

    def missing(self, request_id):
        roster = self._rosters[request_id]
        return tuple(endpoint_id for endpoint_id in roster
                     if endpoint_id not in self._readings[request_id])

    def is_complete(self, request_id):
        return not self.missing(request_id)

    def readings(self, request_id):
        """按采集端名单顺序返回去重后的规范读数（与到达顺序无关）。"""
        roster = self._rosters[request_id]
        bucket = self._readings[request_id]
        return tuple(bucket[endpoint_id] for endpoint_id in roster if endpoint_id in bucket)
