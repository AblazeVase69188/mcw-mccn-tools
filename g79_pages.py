"""把版本记录行合并进 wiki 现有表格，并给出可执行的编辑指令。

与旧做法的区别：不再假设“这次写的就是表格最上面一行”，而是先把页面读成
Table，按日期/版本号找位置，能填就填（同一批发布晚到的平台补进去），
不能填就按版本倒序插入。rowspan 和锚点都由渲染时算出来。
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import wiki_table as wt

DASH = wt.DASH


class Spec:
    def __init__(self, cols: Sequence[str], merge: Sequence[int] = (),
                 anchor: Sequence[int] = (), sort: bool = True,
                 preview_style: bool = False):
        self.cols = list(cols)
        self.merge = list(merge)
        self.anchor = list(anchor)
        self.sort = sort
        self.preview_style = preview_style

    @property
    def ncol(self) -> int:
        return len(self.cols)

    def index(self, name: str) -> int:
        return self.cols.index(name)


SPEC_MAIN = Spec(["android", "ios", "x19_base", "x19_patch", "pack_date", "release_date", "notice"],
                 merge=[2], anchor=[0, 1, 2, 3])
SPEC_PREVIEW = Spec(["android", "ios", "pack_date", "release_date", "notice"],
                    anchor=[0, 1], preview_style=True)
SPEC_OLD = Spec(["android", "ios", "x19_base", "x19_patch", "pack_date", "release_date", "notice"],
                merge=[2], anchor=[0, 1, 2, 3])
SPEC_RECORD = Spec(["android", "ios", "x19_base", "x19_patch", "pack_date", "release_date"],
                   merge=[2], anchor=[])
SPEC_BEDROCK = Spec(["version", "release_date"], sort=False)

_PREVIEW_ATTR = 'style="background-color:#3d63"'

_HEADER_7 = """{| class="wikitable mw-collapsible"
! colspan="4" | 版本号
! rowspan="3" | 打包时间{{Note|仅包含Android和iOS平台的数据。}}
! rowspan="3" | 发布时间
! rowspan="3" | 更新内容
|-
! rowspan="2" | Android
! rowspan="2" | iOS
! colspan="2" | Windows（基岩互通版）
|-
! 主要/次要更新
! 热更新"""

_HEADER_6 = """{| class="wikitable mw-collapsible"
! colspan="4" | 版本号
! rowspan="3" | 打包时间{{Note|仅包含Android和iOS平台的数据。}}
! rowspan="3" | 发布时间
|-
! rowspan="2" | Android
! rowspan="2" | iOS
! colspan="2" | Windows（基岩互通版）
|-
! 主要/次要更新
! 热更新"""

_HEADER_5 = """{| class="wikitable mw-collapsible"
! colspan="2" | 版本号
! rowspan="2" | 打包时间
! rowspan="2" | 发布时间
! rowspan="2" | 更新内容
|-
! Android
! iOS"""

_HEADER_2 = """{| class="wikitable"
! 版本
! 发布日期"""


def table_header(spec: Spec) -> str:
    """按列数给出标准的表头写法。"""
    if spec.ncol == 7:
        return _HEADER_7
    if spec.ncol == 6:
        return _HEADER_6
    if spec.ncol == 5:
        return _HEADER_5
    return _HEADER_2


def new_section(spec: Spec, plan_: Plan, anchors: Optional[set] = None) -> str:
    """页面/段落还不存在时，输出可以直接粘贴的完整表格。"""
    body = render(plan_, spec, anchors if anchors is not None else set())
    return table_header(spec) + "\n" + body + "\n|}"


def _top(value: str) -> Optional[Tuple[int, int]]:
    text = wt.cell_text(value)
    if not wt.is_version(text):
        return None
    parts = text.split(".")
    return (int(parts[0]), int(parts[1]))


def _build(value: str) -> Optional[Tuple[int, int, int]]:
    text = wt.cell_text(value)
    if not wt.is_version(text):
        return None
    parts = text.split(".")
    return (int(parts[2]), int(parts[3]))


def prefix_of(values: Sequence[str], spec: Spec) -> Optional[Tuple[int, int]]:
    """取这一行代表的主版本前缀：Android → iOS → 基岩补丁号。"""
    for name in ("android", "ios", "x19_patch"):
        if name in spec.cols:
            top = _top(values[spec.index(name)])
            if top:
                return top
    return None


def sort_key(values: Sequence[str], spec: Spec):
    """(主版本, 日期, 第三段, 构建号)，全部降序。"""
    top = prefix_of(values, spec) or (0, 0)
    date = wt.row_date(values[spec.index("release_date")]) or (0, 0, 0)
    build = (0, 0)
    for name in ("android", "ios", "x19_patch"):
        if name in spec.cols:
            b = _build(values[spec.index(name)])
            if b:
                build = b
                break
    return (top, date, build)


def _is_empty(value: str) -> bool:
    return not value or value == DASH


def row_values(rec: Dict[str, str], spec: Spec) -> List[str]:
    """把一条发布记录转成整行的值，缺的列补 &ndash;。"""
    values = []
    for name in spec.cols:
        value = rec.get(name) or DASH
        values.append(value)
    return values


def _attrs_for(values: Sequence[str], spec: Spec) -> List[str]:
    attrs = [""] * spec.ncol
    if spec.preview_style:
        for name in ("android", "ios"):
            i = spec.index(name)
            if not _is_empty(values[i]):
                attrs[i] = _PREVIEW_ATTR
    return attrs


def _day_number(day) -> int:
    import datetime
    return datetime.date(*day).toordinal()


def _fillable(row: Sequence[str], values: Sequence[str], spec: Spec) -> bool:
    """同一批发布：日期相近、主版本相同、没有任何版本列冲突，且至少能填一格。

    日期允许差一天：基岩互通版有时比手游版晚一趟快照到达，跨零点也能并进同一行。
    """
    date_row = wt.row_date(row[spec.index("release_date")])
    date_new = wt.row_date(values[spec.index("release_date")])
    if date_row is None or date_new is None:
        return False
    if abs(_day_number(date_row) - _day_number(date_new)) > 1:
        return False
    if prefix_of(row, spec) != prefix_of(values, spec):
        return False
    filled = False
    for i, name in enumerate(spec.cols):
        if name in ("pack_date", "release_date", "notice"):
            continue
        if _is_empty(row[i]):
            if not _is_empty(values[i]):
                filled = True
            continue
        if _is_empty(values[i]):
            continue
        if wt.plain(row[i]) != wt.plain(values[i]):
            return False
    return filled


def _fill(row: List[str], values: Sequence[str], spec: Spec) -> List[int]:
    """把新值填进空格，返回被填的列号。"""
    filled = []
    for i, name in enumerate(spec.cols):
        if name in ("pack_date", "release_date"):
            continue
        if _is_empty(row[i]) and not _is_empty(values[i]):
            row[i] = values[i]
            filled.append(i)
    return filled


def _exists(table: wt.Table, values: Sequence[str], spec: Spec) -> bool:
    """这条记录的所有版本号是否已经落在同一行里（防止重跑产生重复行）"""
    keys = [i for i, name in enumerate(spec.cols)
            if name in ("android", "ios", "x19_patch", "version") and not _is_empty(values[i])]
    if not keys:
        return False
    for row in table.rows:
        if all(wt.plain(row[i]) == wt.plain(values[i]) for i in keys):
            return True
    return False


def find_position(table: wt.Table, values: Sequence[str], spec: Spec) -> int:
    """按 (主版本, 日期) 降序找插入位置。"""
    if not spec.sort or not table.rows:
        return 0
    key = sort_key(values, spec)
    for i, row in enumerate(table.rows):
        if sort_key(row, spec) < key:
            return i
    return len(table.rows)


def group_span(table: wt.Table, index: int) -> int:
    """从 index 开始、被 rowspan 连在一起的行数（至少 1）。"""
    span = 1
    while index + span < len(table.rows) and any(table.covered[index + span]):
        span += 1
    return span


class Plan:
    def __init__(self, action: str, count: int, rows: List[List[str]],
                 attrs: List[List[str]], before: Optional[str] = None,
                 locator: Optional[str] = None):
        self.action = action          # replace / insert / prepend
        self.count = count            # 被替换掉的现有行数
        self.rows = rows              # 渲染用的行
        self.attrs = attrs
        self.before = before          # 插到哪一行之前（单元格文本）
        self.locator = locator        # 替换块的定位文本（中间替换用）

    @property
    def inserted(self) -> int:
        return len(self.rows)


def _base_of(row: Sequence[str], spec: Spec) -> Optional[str]:
    if not spec.merge:
        return None
    return wt.cell_text(row[spec.merge[0]])


def _label(row: Sequence[str], counts=None) -> Optional[str]:
    """取一行里能唯一定位这一行的单元格（优先只出现一次的值）。"""
    fallback = None
    for cell in row:
        text = wt.cell_text(cell)
        if not text or text == DASH:
            continue
        if fallback is None:
            fallback = text
        if counts is None or counts.get(text) == 1:
            return text
    return fallback


def _extend_group(rows: List[List[str]], end: int, base_col: int) -> int:
    """把 block 的下边界往下扩到同一个基岩版本组的末尾。

    组中间可能有"这一轮基岩没更新"的行（基岩列为 &ndash;），
    只要它后面还能接回同一个版本号，就一起并进来。
    """
    while end < len(rows):
        current = wt.cell_text(rows[end - 1][base_col])
        if current == DASH:
            break
        nxt = wt.cell_text(rows[end][base_col])
        if nxt == current:
            end += 1
            continue
        if nxt == DASH:
            probe = end
            while probe < len(rows) and wt.cell_text(rows[probe][base_col]) == DASH:
                probe += 1
            if probe < len(rows) and wt.cell_text(rows[probe][base_col]) == current:
                end = probe + 1
                continue
        break
    return end


def plan(table: Optional[wt.Table], records: Sequence[Dict[str, str]], spec: Spec) -> Plan:
    """把若干条发布记录合并进表格，返回要输出的块（会就地修改 table）。"""
    if table is None:
        rows = [row_values(r, spec) for r in records]
        return Plan("prepend", 0, rows, [_attrs_for(r, spec) for r in rows])

    top_before = table.top_span()
    touched: set = set()
    inserted: set = set()
    counts: Dict[str, int] = {}
    for row in table.rows:
        for cell in row:
            text = wt.cell_text(cell)
            if text and text != DASH:
                counts[text] = counts.get(text, 0) + 1
    labels: List[Optional[str]] = [_label(row, counts) for row in table.rows]

    def shift(pos: int) -> None:
        nonlocal touched, inserted
        touched = {i + 1 if i >= pos else i for i in touched}
        inserted = {i + 1 if i >= pos else i for i in inserted}

    for rec in records:
        values = row_values(rec, spec)
        if _exists(table, values, spec):
            continue
        target = None
        for i, row in enumerate(table.rows):
            if _fillable(row, values, spec):
                target = i
                break
        if target is not None:
            _fill(table.rows[target], values, spec)
            touched.add(target)
            continue

        pos = find_position(table, values, spec)
        inside = pos < len(table.rows) and any(table.covered[pos])
        block_start = pos
        block_span = 1
        if inside:
            while block_start > 0 and any(table.covered[block_start]):
                block_start -= 1
            block_span = group_span(table, block_start)
        shift(pos)
        table.insert_row(pos, values, _attrs_for(values, spec))
        labels.insert(pos, None)
        inserted.add(pos)
        # 这一行没有基岩数据，但正好夹在同一个基岩版本组中间：继承 base，渲染时会合并
        if spec.merge:
            base_col = spec.merge[0]
            if values[base_col] == DASH and 0 < pos < len(table.rows) - 1:
                above = wt.cell_text(table.rows[pos - 1][base_col])
                below = wt.cell_text(table.rows[pos + 1][base_col])
                if above == below and above != DASH:
                    table.rows[pos][base_col] = table.rows[pos - 1][base_col]
        if inside:
            touched.update(range(block_start, block_start + block_span + 1))
        else:
            touched.add(pos)

    if not touched:
        span = table.top_span()
        return Plan("replace", top_before, table.rows[:span], table.attrs[:span])

    start = min(touched)
    while start > 0 and any(table.covered[start]):
        start -= 1
    end = max(touched) + 1
    while end < len(table.rows) and any(table.covered[end]):
        end += 1
    if spec.merge:
        base_col = spec.merge[0]
        end = _extend_group(table.rows, end, base_col)
        while start > 0 and \
                wt.cell_text(table.rows[start - 1][base_col]) == wt.cell_text(table.rows[start][base_col]) != DASH:
            start -= 1
        # 组内没更新基岩的行，补上组里的版本号，渲染时才会被 rowspan 覆盖
        for i in range(start + 1, end - 1):
            if wt.cell_text(table.rows[i][base_col]) == DASH:
                above = wt.cell_text(table.rows[i - 1][base_col])
                below = wt.cell_text(table.rows[i + 1][base_col])
                if above == below and above != DASH:
                    table.rows[i][base_col] = table.rows[i - 1][base_col]

    rows = table.rows[start:end]
    attrs = table.attrs[start:end]
    existing = [i for i in range(start, end) if i not in inserted]
    count = len(existing)
    if start == 0:
        return Plan("replace", count, rows, attrs)
    if count == 0:
        before = labels[end] if end < len(labels) else None
        return Plan("insert", 0, rows, attrs, before=before)
    locator = next((labels[i] for i in range(start, end) if labels[i]), None)
    return Plan("replace", count, rows, attrs, locator=locator)


def render(plan_: Plan, spec: Spec, anchors: set) -> str:
    return wt.render_table(plan_.rows, plan_.attrs, merge_cols=spec.merge,
                           anchors=anchors, anchor_cols=spec.anchor)


def instruction(plan_: Plan) -> str:
    if plan_.action == "replace":
        if plan_.locator:
            return f"用下面 {len(plan_.rows)} 行替换从「{plan_.locator}」开始的那 {plan_.count} 行，内容为："
        if plan_.count == 0:
            return f"在表格顶部插入 {len(plan_.rows)} 行，内容为："
        return f"用下面 {len(plan_.rows)} 行替换表格顶部现有的 {plan_.count} 行，内容为："
    if plan_.action == "insert":
        if plan_.before:
            return f"在「{plan_.before}」那一行之前插入 {len(plan_.rows)} 行，内容为："
        return f"在表格底部追加 {len(plan_.rows)} 行，内容为："
    return f"在表格顶部插入 {len(plan_.rows)} 行，内容为："


def apply_to_text(table: wt.Table, spec: Spec, anchors: set) -> str:
    """把修改后的整张表写回段落文本（用于更新本地缓存）。"""
    if table is None or not table.src_lines:
        return ""
    body = wt.render_table(table.rows, table.attrs, merge_cols=spec.merge,
                           anchors=anchors, anchor_cols=spec.anchor)
    lines = table.src_lines
    return "\n".join(lines[:table.body_start] + body.splitlines() + lines[table.end:])
