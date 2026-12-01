"""Wiki 表格模型：把版本记录表读成结构、改完再写回 wikitext。

只处理本项目用到的写法：一行一个单元格、`|` 开头的单元格可以换行续写内容、
表头用 colspan/rowspan 拼双层。目标是把 rowspan 与锚点变成渲染时的派生结果，
而不是每次手工拼。
"""

import re
from typing import Dict, List, Optional, Sequence, Tuple

DASH = "&ndash;"

_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+\.\d+$")
_ANCHOR_RE = re.compile(r"\{\{text anchor\|([^}|]+)\}\}")
_DATE_RE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")
_ATTR_RE = re.compile(r'^(rowspan|colspan|style|class|align|bgcolor|scope|id)\s*=\s*"([^"]*)"\s*\|?\s*')


class Table:
    """一张 wikitable。

    rows[r][c] 是已经展开 rowspan 之后的文本（被覆盖的格子也填上上面的值），
    covered[r][c] 标记该格是不是由上面的 rowspan 继承来的。
    """

    def __init__(self, ncol: int):
        self.ncol = ncol
        self.rows: List[List[str]] = []
        self.attrs: List[List[str]] = []
        self.covered: List[List[bool]] = []
        self.anchors: set = set()
        # 解析时的位置信息（用于把渲染结果拼回原文）
        self.src_lines: List[str] = []
        self.start = 0
        self.body_start = 0
        self.end = 0
        self.line_of_row: List[int] = []

    def __len__(self):
        return len(self.rows)

    def add_row(self, values: List[str], attrs: Optional[List[str]] = None,
                covered: Optional[List[bool]] = None) -> None:
        self.rows.append(list(values))
        self.attrs.append(list(attrs) if attrs else [""] * self.ncol)
        self.covered.append(list(covered) if covered else [False] * self.ncol)

    def insert_row(self, index: int, values: List[str], attrs: Optional[List[str]] = None) -> None:
        self.rows.insert(index, list(values))
        self.attrs.insert(index, list(attrs) if attrs else [""] * self.ncol)
        self.covered.insert(index, [False] * self.ncol)

    def delete_rows(self, start: int, count: int) -> None:
        del self.rows[start:start + count]
        del self.attrs[start:start + count]
        del self.covered[start:start + count]

    def clone(self) -> "Table":
        other = Table(self.ncol)
        other.rows = [list(r) for r in self.rows]
        other.attrs = [list(r) for r in self.attrs]
        other.covered = [list(r) for r in self.covered]
        other.anchors = set(self.anchors)
        other.src_lines = self.src_lines
        other.start = self.start
        other.body_start = self.body_start
        other.end = self.end
        other.line_of_row = list(self.line_of_row)
        return other

    def top_span(self) -> int:
        """表格顶部被 rowspan 连在一起的行数（至少 1）。"""
        if not self.rows:
            return 0
        span = 1
        while span < len(self.rows) and any(self.covered[span]):
            span += 1
        return span


def _split_cells(line: str) -> List[str]:
    """把 `| a || b` 拆成 ["a", "b"]，`||` 在模板/链接内部时不拆。"""
    parts: List[str] = []
    depth_tpl = depth_lnk = 0
    buf = []
    i = 0
    while i < len(line):
        two = line[i:i + 2]
        if two == "{{":
            depth_tpl += 1
            buf.append(two)
            i += 2
            continue
        if two == "}}":
            depth_tpl = max(0, depth_tpl - 1)
            buf.append(two)
            i += 2
            continue
        if two == "[[":
            depth_lnk += 1
            buf.append(two)
            i += 2
            continue
        if two == "]]":
            depth_lnk = max(0, depth_lnk - 1)
            buf.append(two)
            i += 2
            continue
        if two == "||" and depth_tpl == 0 and depth_lnk == 0:
            parts.append("".join(buf))
            buf = []
            i += 2
            continue
        buf.append(line[i])
        i += 1
    parts.append("".join(buf))
    return parts


def _strip_attrs(cell: str) -> Tuple[str, str, int, int]:
    """返回（内容, 保留的属性文本, rowspan, colspan）。"""
    text = cell.strip()
    attrs = []
    rowspan = colspan = 1
    while True:
        m = _ATTR_RE.match(text)
        if not m:
            break
        name, value = m.group(1), m.group(2)
        if name == "rowspan":
            try:
                rowspan = max(1, int(value))
            except ValueError:
                rowspan = 1
        elif name == "colspan":
            try:
                colspan = max(1, int(value))
            except ValueError:
                colspan = 1
        else:
            attrs.append(f'{name}="{value}"')
        text = text[m.end():].lstrip()
    if text.startswith("|"):
        text = text[1:].lstrip()
    return text, " ".join(attrs), rowspan, colspan


def parse_table(text: str, ncol: Optional[int] = None) -> Optional[Table]:
    """解析一段 wikitext 里的第一张表，失败返回 None。

    表头行（`!` 开头）只用来确定列数，不进入 Table.rows。
    """
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip().startswith("{|"):
            start = i
            break
    if start is None:
        return None

    # 收集块内所有行，遇到 |} 结束
    block: List[str] = []
    end = len(lines)
    for offset, line in enumerate(lines[start + 1:]):
        if line.strip().startswith("|}"):
            end = start + 1 + offset
            break
        block.append(line)

    # 拆成 (是否表头, 单元格列表, 起始行号)
    groups: List[Tuple[bool, List[str], int]] = []
    cur: List[str] = []
    cur_header = False
    cur_start = start + 1
    started = False
    for offset, line in enumerate(block):
        stripped = line.strip()
        if stripped.startswith("|-"):
            if started:
                groups.append((cur_header, cur, cur_start))
            cur, cur_header, started = [], False, True
            cur_start = start + 1 + offset
            continue
        if stripped.startswith("!"):
            if not started:
                started = True
                cur_start = start + 1 + offset
            for part in _split_cells(stripped[1:]):
                cur.append(part)
            cur_header = True
            continue
        if stripped.startswith("|"):
            if not started:
                started = True
                cur_start = start + 1 + offset
            for part in _split_cells(stripped[1:]):
                cur.append(part)
            continue
        if cur and stripped:
            # 单元格内容换行续写
            cur[-1] = cur[-1] + "\n" + line
    if started:
        groups.append((cur_header, cur, cur_start))

    body_groups = [(cells, line_no) for is_header, cells, line_no in groups if not is_header]
    body_start = body_groups[0][1] if body_groups else end

    # 先展开表头算出列数
    def expand(rows: Sequence[List[str]]):
        pending: Dict[Tuple[int, int], Tuple[str, str]] = {}
        out: List[Dict[int, str]] = []
        attr_out: List[Dict[int, str]] = []
        inherited_out: List[set] = []
        maxcol = 0
        for r, cells in enumerate(rows):
            row: Dict[int, str] = {}
            attrs: Dict[int, str] = {}
            inherited: set = set()
            col = 0
            for cell in cells:
                while (r, col) in pending:
                    value, attr = pending.pop((r, col))
                    row[col] = value
                    attrs[col] = attr
                    inherited.add(col)
                    col += 1
                value, attr, rowspan, colspan = _strip_attrs(cell)
                for dc in range(colspan):
                    row[col + dc] = value
                    attrs[col + dc] = attr
                    for dr in range(1, rowspan):
                        pending[(r + dr, col + dc)] = (value, attr)
                col += colspan
            while (r, col) in pending:
                value, attr = pending.pop((r, col))
                row[col] = value
                attrs[col] = attr
                inherited.add(col)
                col += 1
            maxcol = max(maxcol, max(row.keys()) + 1 if row else 0)
            out.append(row)
            attr_out.append(attrs)
            inherited_out.append(inherited)
        return out, maxcol, attr_out, inherited_out

    header_rows = [cells for is_header, cells, _ in groups if is_header]
    body_rows = [cells for is_header, cells, _ in groups if not is_header]

    header_expanded, header_cols = ([], 0)
    if header_rows:
        _, header_cols, _, _ = expand(header_rows)
    body_expanded, body_cols, body_attrs, body_inherited = expand(body_rows)

    total = max(ncol or 0, header_cols, body_cols)
    if total <= 0:
        return None

    table = Table(total)
    for r, row in enumerate(body_expanded):
        values = [row.get(c, "").strip() for c in range(total)]
        attrs = [body_attrs[r].get(c, "") for c in range(total)]
        covered = [c in body_inherited[r] for c in range(total)]
        table.add_row(values, attrs, covered)
        for value in values:
            for m in _ANCHOR_RE.finditer(value):
                table.anchors.add(m.group(1).strip())
    table.src_lines = lines
    table.start = start
    table.body_start = body_start
    table.end = end
    table.line_of_row = [line_no for _, line_no in body_groups]
    return table


def cell_text(value: str) -> str:
    """去掉锚点模板，拿到纯文本。"""
    return _ANCHOR_RE.sub(lambda m: m.group(1), value).strip()


_LINK_RE = re.compile(r"\[\[[^\]|]*\|([^\]]*)\]\]|\[\[([^\]]*)\]\]")


def plain(value: str) -> str:
    """去掉锚点模板和链接语法，拿到显示文本（用于比较版本号）。"""
    text = cell_text(value)
    text = _LINK_RE.sub(lambda m: m.group(1) if m.group(1) is not None else m.group(2), text)
    return text.strip()


def is_version(value: str) -> bool:
    return bool(_VERSION_RE.match(cell_text(value)))


def row_date(value: str) -> Optional[Tuple[int, int, int]]:
    m = _DATE_RE.search(cell_text(value))
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def format_date(day: Tuple[int, int, int]) -> str:
    return f"{day[0]}年{day[1]}月{day[2]}日"


def _render_cell(content: str, attrs: str) -> str:
    body = f'{attrs} | {content}' if attrs else content
    if "\n" in content:
        return "| " + body if attrs else "|\n" + content
    return "| " + body


def render_table(rows: Sequence[Sequence[str]], attrs: Optional[Sequence[Sequence[str]]] = None,
                 merge_cols: Sequence[int] = (), anchors: Optional[set] = None,
                 anchor_cols: Sequence[int] = ()) -> str:
    """把逻辑行渲染成 wikitext（`|-` 开头，不含表头和 |}）。

    merge_cols 里的列会按“连续相同且不是 &ndash;”自动合并成 rowspan。
    anchors 传入已存在的锚点集合，渲染时顺便给新版本加锚点并写回该集合。
    """
    if anchors is None:
        anchors = set()
    nrows = len(rows)
    ncol = len(rows[0]) if rows else 0
    span = [[1] * ncol for _ in range(nrows)]
    covered = [[False] * ncol for _ in range(nrows)]

    for col in merge_cols:
        r = 0
        while r < nrows:
            value = cell_text(rows[r][col])
            if not value or value == DASH:
                r += 1
                continue
            end = r + 1
            while end < nrows and cell_text(rows[end][col]) == value:
                covered[end][col] = True
                end += 1
            span[r][col] = end - r
            # 锚点跟着合并组走：组里任何一行带锚点，就挪到组首，否则 rowspan 变化后会丢
            if any("{{text anchor|" in rows[i][col] for i in range(r, end)):
                rows[r][col] = "{{text anchor|%s}}" % value
            r = end

    out: List[str] = []
    for r in range(nrows):
        out.append("|-")
        cells: List[str] = []
        for c in range(ncol):
            if covered[r][c]:
                continue
            value = rows[r][c]
            if c in anchor_cols and is_version(value):
                plain = cell_text(value)
                if "{{text anchor|" in value:
                    pass                      # 已有锚点，原样保留
                elif plain in anchors:
                    value = plain             # 页面别处已经锚过，不重复加
                else:
                    anchors.add(plain)
                    value = "{{text anchor|%s}}" % plain
            attr = (attrs[r][c] if attrs else "")
            if span[r][c] > 1:
                attr = (f'rowspan="{span[r][c]}" ' + attr).strip()
            cells.append(_render_cell(value, attr))
        out.extend(cells)
    return "\n".join(out)


def insert_sorted(table: Table, values: List[str], key, attrs: Optional[List[str]] = None) -> int:
    """按 key（降序）找位置插入一行，返回插入的下标。"""
    index = len(table.rows)
    for i, row in enumerate(table.rows):
        if key(row) < key(values):
            index = i
            break
    table.insert_row(index, values, attrs)
    return index
