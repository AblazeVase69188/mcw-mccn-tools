'''
由AI生成，有修改。基础提示词：

这是一个将游戏更新情况转为wiki表格的脚本。
这个游戏有3个平台：android、ios和windows（x19_pb，基岩互通版）。每个平台都可能是有更新或者没有更新。
每行表格会是这样的：
|-
| android版本号
| ios版本号
| 基岩互通版版本号
| 基岩互通版补丁版本号
| 打包日期
| 发布日期
| 更新内容
更新内容和发布日期的逻辑在其他脚本中，这里不考虑。接下来，我们需要确定android、ios和基岩互通版哪个版本号和哪个版本号配对。
所有平台的版本号都是x.x.x.x的，其中第1位是随版本大更新递增；第2、3位也随版本更新递增，但是它们的前一位增加时，自身重置为0；第4位随版本更新递增，且不会重置。
每次更新，android、ios的版本号可能会有多个，基岩互通版的版本号和补丁版本号只会有1个。android、ios为了兼容旧版，有可能会发布多个版本号前2位不同的版本。版本号前2位相同的版本，配对的android、ios的版本号第3位和第4位一般相同，但也有例外。但是无论如何，版本号前2位相同的情况下，后发布版本的版本号第3、4位一定比先发布的大。基岩互通版的补丁版本号和配对的android、ios的版本号相比，版本号前2位相同，版本号第3位一般不同，版本号第4位相差较小。
根据以上内容，为了匹配不同平台的版本号，首先处理android和ios。按版本号前2位分类之后，把版本号第3位相同的匹配在一起，如果还有多个匹配的就按版本号第4位差别最小来匹配。这一步完成之后，如果android、ios都有没匹配的，那就尝试按版本号第4位差别最小来匹配，但是不能把时间顺序打乱。比如3.8.30.290000（android）、3.8.31.291000（android）、3.8.31.291001（ios）、3.8.32.292000（ios）中，3.8.30和3.8.32不能匹配。但是如果是3.8.30.290000（android/ios）、3.8.31.291000（android）、3.8.32.291001（ios）、3.8.33.292000（android/ios），3.8.31和3.8.32就可以匹配，因为它们中间没别的版本隔着。
android和ios匹配完之后，我们再来为唯一的基岩互通版版本号寻找匹配目标。首先定位到版本号前2位相同的分组，然后按版本号第4位差别最小匹配即可。注意，这一步是根据基岩互通版补丁版本号来匹配。
匹配的结果应该是后发布版本在上。例如，3.8应该在3.7上面。
打包日期这部分，如果android和ios的日期相同，或者只有android或ios，则直接填日期；如果两者不同，则填写Android：xxx日\niOS：xxx日。
最后，对于表格中的所有格子，如果这个格子没有东西，则填写“&ndash;”。
'''

def parse_ver(v):
    if not v or v == "&ndash;":
        return "", 0, 0
    parts = v.split('.')
    return f"{parts[0]}.{parts[1]}", int(parts[2]), int(parts[3])


def get_version_top(version):
    """返回两位版本号（元组），非法输入返回None"""
    if not version:
        return None
    parts = version.split('.')
    if len(parts) < 2:
        return None
    return (int(parts[0]), int(parts[1]))


def get_rows(android_updated, android_pkg_dates, ios_updated, ios_pkg_dates, x19_pb_version, x19_pb_patch_version, main_version, last_main_version=None):
    """
    main_version：当前正式版主版本号（两位元组）
    last_main_version：上一个正式版主版本号（三位字符串，如3.9.15），用于拆分仍在小幅更新的旧正式版

    返回（抢先体验版版本号, 抢先体验版行, 当前正式版行, 旧正式版行）
    """
    last_main_version_top = get_version_top(last_main_version)

    # 按照前两位版本号分组
    groups = {}

    for v, d in zip(android_updated, android_pkg_dates):
        prefix, part3, build = parse_ver(v)
        groups.setdefault(prefix, {'android': [], 'ios': [], 'x19': None})
        groups[prefix]['android'].append((v, d, build, part3))

    for v, d in zip(ios_updated, ios_pkg_dates):
        prefix, part3, build = parse_ver(v)
        groups.setdefault(prefix, {'android': [], 'ios': [], 'x19': None})
        groups[prefix]['ios'].append((v, d, build, part3))

    # 基岩互通版根据补丁版本号分组
    if x19_pb_version and x19_pb_patch_version:
        prefix, part3, build = parse_ver(x19_pb_patch_version)
        groups.setdefault(prefix, {'android': [], 'ios': [], 'x19': None})
        groups[prefix]['x19'] = (x19_pb_version, x19_pb_patch_version, build)

    preview_rows = []
    output_rows = []
    old_rows = []
    preview_version = None

    # 降序处理分组
    for prefix in sorted(groups.keys(), reverse=True):
        grp = groups[prefix]

        prefix_tuple = tuple(int(x) for x in prefix.split('.'))
        is_preview = main_version is not None and prefix_tuple > main_version
        # 旧正式版：主版本已经切换，但旧主版本仍在发布热更新
        is_old = (
            not is_preview
            and last_main_version_top is not None
            and main_version is not None
            and prefix_tuple < main_version
        )
        if is_preview:
            preview_version = prefix

        # 根据版本号的第3位降序处理
        a_items = list(grp['android'])
        i_items = list(grp['ios'])

        matched_pairs = []
        a_matched = set()
        i_matched = set()

        # 匹配第3位相同的版本号
        all_p3 = sorted(list(set([x[3] for x in a_items] + [x[3] for x in i_items])), reverse=True)
        for p3 in all_p3:
            a_p3_items = [x for x in a_items if x[3] == p3 and x not in a_matched]
            i_p3_items = [x for x in i_items if x[3] == p3 and x not in i_matched]

            if not a_p3_items or not i_p3_items:
                continue

            a_sorted = sorted(a_p3_items, key=lambda x: x[2])
            i_sorted = sorted(i_p3_items, key=lambda x: x[2])

            swapped = False
            if len(a_sorted) < len(i_sorted):
                a_sorted, i_sorted = i_sorted, a_sorted
                swapped = True

            m, n = len(a_sorted), len(i_sorted)  # m >= n

            dp = [[float('inf')] * (n + 1) for _ in range(m + 1)]
            for i in range(m + 1):
                dp[i][0] = 0

            for i in range(1, m + 1):
                for j in range(1, min(i, n) + 1):
                    dp[i][j] = min(
                        dp[i - 1][j],  # 跳过较大侧第 i 项
                        dp[i - 1][j - 1] + abs(a_sorted[i - 1][2] - i_sorted[j - 1][2])  # 匹配
                    )

            matched_in_p3 = []
            i, j = m, n
            while i > 0 and j > 0:
                if dp[i][j] == dp[i - 1][j]:
                    i -= 1
                else:
                    matched_in_p3.append((a_sorted[i - 1], i_sorted[j - 1]))
                    i -= 1
                    j -= 1

            if swapped:
                matched_in_p3 = [(ios_item, android_item) for android_item, ios_item in matched_in_p3]

            for a, i in matched_in_p3:
                matched_pairs.append((a, i))
                a_matched.add(a)
                i_matched.add(i)

        # 匹配第4位差别最小的版本号
        all_p3_in_prefix = set()
        for x in a_items:
            all_p3_in_prefix.add(x[3])
        for x in i_items:
            all_p3_in_prefix.add(x[3])

        a_left = [x for x in a_items if x not in a_matched]
        i_left = [x for x in i_items if x not in i_matched]
        a_left.sort(key=lambda x: (x[3], x[2]), reverse=True)
        i_left.sort(key=lambda x: (x[3], x[2]), reverse=True)

        # 跨第3位匹配：只允许中间没有其他版本隔着的配对
        while a_left and i_left:
            best_diff = float('inf')
            best_pair = (None, None)

            for a in a_left:
                for i in i_left:
                    lo = min(a[3], i[3])
                    hi = max(a[3], i[3])
                    blocked = any(p3 in all_p3_in_prefix for p3 in range(lo + 1, hi))
                    if blocked:
                        continue

                    diff = abs(a[2] - i[2])
                    if diff < best_diff:
                        best_diff = diff
                        best_pair = (a, i)

            if best_pair[0] is None:
                break

            matched_pairs.append(best_pair)
            a_left.remove(best_pair[0])
            i_left.remove(best_pair[1])

        # 剩余的无法匹配项单独成行
        for a in a_left:
            matched_pairs.append((a, None))
        for i in i_left:
            matched_pairs.append((None, i))

        # 对拼接出来的所有结果进行整体降序
        def pair_sort_key(pair):
            a, i = pair
            p3_max = max(a[3] if a else -1, i[3] if i else -1)
            builds = [x[2] for x in pair if x is not None]
            build_avg = sum(builds) / len(builds) if builds else -1
            return (p3_max, build_avg)

        pairs = sorted(matched_pairs, key=pair_sort_key, reverse=True)

        x19_data = grp['x19']

        # 基岩互通版按版本号第4位和Android/iOS匹配
        x19_index = -1
        if x19_data and not is_old:
            x19_build = x19_data[2]
            best_diff = float('inf')

            for idx, pair in enumerate(pairs):
                a_item, i_item = pair
                builds = []
                if a_item:
                    builds.append(a_item[2])
                if i_item:
                    builds.append(i_item[2])

                avg_build = sum(builds) / len(builds) if builds else 0
                diff = abs(x19_build - avg_build)
                if diff < best_diff:
                    best_diff = diff
                    x19_index = idx

            if x19_index == -1:
                if not is_preview:
                    pairs.append((None, None))
                    x19_index = 0

        # 填充表格每行记录
        for idx, (a_item, i_item) in enumerate(pairs):
            a_ver = a_item[0] if a_item else "&ndash;"
            a_date = a_item[1] if a_item else None

            i_ver = i_item[0] if i_item else "&ndash;"
            i_date = i_item[1] if i_item else None

            row = {
                'android': a_ver,
                'ios': i_ver,
            }

            # 基岩互通版不会发布抢先体验版；旧正式版也不再对应基岩互通版
            if is_old:
                row['x19_base'] = "&ndash;"
                row['x19_patch'] = "&ndash;"
            elif not is_preview:
                x19_base = "&ndash;"
                x19_patch = "&ndash;"
                if x19_data and idx == x19_index:
                    x19_base = x19_data[0]
                    x19_patch = x19_data[1]
                row['x19_base'] = x19_base
                row['x19_patch'] = x19_patch

            # 打包日期计算
            pack_date = "&ndash;"
            if a_date and i_date:
                if a_date == i_date:
                    pack_date = a_date
                else:
                    pack_date = f"Android：{a_date}\niOS：{i_date}"
            elif a_date:
                pack_date = a_date
            elif i_date:
                pack_date = i_date
            row['pack_date'] = pack_date

            if is_preview:
                preview_rows.append(row)
            elif is_old:
                old_rows.append(row)
            else:
                output_rows.append(row)

    return preview_version, preview_rows, output_rows, old_rows

if __name__ == "__main__":
    def print_rows(rows):
        for row in rows:
            print("|-")
            print(f"| {row['android']}")
            print(f"| {row['ios']}")
            print(f"| {row.get('x19_base', '&ndash;')}")
            print(f"| {row.get('x19_patch', '&ndash;')}")
            print(f"| {row['pack_date']}")
            print(f"| 2026年6月1日")
            print(f"| 体验优化")
        
        print("\n\n")

    android_updated = []
    android_pkg_dates = []
    ios_updated = []
    ios_pkg_dates = []

    android_updated1 = [
        "3.7.37.290123",
        "3.7.38.290701",
        "3.7.39.291162",
        "3.7.40.291411",
        "3.7.41.291474",
        "3.7.42.291632",
        "3.7.43.292044",
        "3.7.44.292580",
        "3.7.45.292831",
        "3.7.46.293055",
        "3.8.1.291867",
        "3.8.2.292045",
        "3.8.11.292609",
        "3.8.16.292818",
        "3.8.17.293053",
        "3.8.18.293380",
        "3.8.26.293570",
        "3.8.26.293603",
        "3.8.27.293694",
        "3.8.28.293735",
        "3.8.29.293852",
        "3.8.30.293955",
        "3.8.31.294169",
        "3.8.32.294202",
        "3.8.33.294249",
        "3.8.34.294468",
        "3.8.35.294893"
    ]
    ios_updated1 = [
        "3.7.37.290122",
        "3.7.38.290701",
        "3.7.39.291162",
        "3.7.40.291411",
        "3.7.41.291474",
        "3.7.42.291632",
        "3.7.43.292043",
        "3.7.44.292580",
        "3.7.45.292830",
        "3.7.46.293054",
        "3.8.16.292819",
        "3.8.17.293053",
        "3.8.18.293381",
        "3.8.26.293570",
        "3.8.26.293604",
        "3.8.27.293694",
        "3.8.28.293735",
        "3.8.29.293853",
        "3.8.30.293955",
        "3.8.31.294169",
        "3.8.32.294202",
        "3.8.33.294249",
        "3.8.34.294468",
        "3.8.35.294893"
    ]
    android_pkg_dates1 = ['2026年3月16日', '2026年3月23日', '2026年3月30日', '2026年4月2日', '2026年4月3日', '2026年4月8日', '2026年4月14日', '2026年4月20日', '2026年4月24日', '2026年4月29日', '2026年4月10日', '2026年4月14日', '2026年4月21日', '2026年4月24日', '2026年4月29日', '2026年5月12日', '2026年5月18日', '2026年5月19日', '2026年5月21日', '2026年5月22日', '2026年5月26日', '2026年5月27日', '2026年6月2日', '2026年6月2日', '2026年6月3日', '2026年6月8日', '2026年6月15日']
    ios_pkg_dates1 = ['2026年3月16日', '2026年3月23日', '2026年3月30日', '2026年4月2日', '2026年4月3日', '2026年4月8日', '2026年4月14日', '2026年4月20日', '2026年4月24日', '2026年4月29日', '2026年4月24日', '2026年4月29日', '2026年5月12日', '2026年5月18日', '2026年5月19日', '2026年5月21日', '2026年5月22日', '2026年5月26日', '2026年5月27日', '2026年6月2日', '2026年6月2日', '2026年6月3日', '2026年6月8日', '2026年6月15日']
    android_updated2 = [
        "3.7.12.287927",
        "3.7.17.288008",
        "3.7.18.288185",
        "3.7.19.288236",
        "3.7.20.288350",
        "3.7.21.288355",
        "3.7.23.288486",
        "3.7.32.288819",
        "3.7.33.288872"
    ]
    ios_updated2 = [
        "3.7.18.288186",
        "3.7.19.288236",
        "3.7.20.288350",
        "3.7.22.288356",
        "3.7.23.288486",
        "3.7.31.288657",
        "3.7.32.288818",
        "3.7.33.288873"
    ]
    android_pkg_dates2 = ['2026年1月26日', '2026年1月27日', '2026年1月29日', '2026年1月29日', '2026年2月1日', '2026年2月1日', '2026年2月3日', '2026年2月9日', '2026年2月11日']
    ios_pkg_dates2 = ['2026年1月29日', '2026年1月29日', '2026年2月1日', '2026年2月1日', '2026年2月3日', '2026年2月6日', '2026年2月9日', '2026年2月11日']
    android_updated3 = [
        "3.8.26.293570",
        "3.8.26.293603",
    ]
    ios_updated3 = [
        "3.8.26.293570",
    ]
    android_pkg_dates3 = [
        '2026年5月18日',
        '2026年5月19日',
    ]
    ios_pkg_dates3 = [
        '2026年5月19日',
    ]

    android_updated = android_updated1
    ios_updated = ios_updated1
    android_pkg_dates = android_pkg_dates1
    ios_pkg_dates = ios_pkg_dates1

    x19_pb_version = "3.8.36.294718"
    x19_pb_patch_version = "3.8.37.294894"

    '''
    aiw
    111
    001
    010
    011
    100
    101
    110
    '''
    output_rows = get_rows(android_updated, android_pkg_dates, ios_updated, ios_pkg_dates, x19_pb_version, x19_pb_patch_version, (3, 8))[2]
    print_rows(output_rows)
    
    '''
    output_rows = add_vanchor(output_rows)
    print_rows(output_rows)

    output_rows = get_rows([], [], [], [], x19_pb_version, x19_pb_patch_version, (3, 8))
    print_rows(output_rows)

    output_rows = get_rows([], [], ios_updated, ios_pkg_dates, None, None, (3, 8))
    print_rows(output_rows)

    output_rows = get_rows([], [], ios_updated, ios_pkg_dates, x19_pb_version, x19_pb_patch_version, (3, 8))
    print_rows(output_rows)

    output_rows = get_rows(android_updated, android_pkg_dates, [], [], None, None, (3, 8))
    print_rows(output_rows)

    output_rows = get_rows(android_updated, android_pkg_dates, [], [], x19_pb_version, x19_pb_patch_version, (3, 8))
    print_rows(output_rows)

    output_rows = get_rows(android_updated, android_pkg_dates, ios_updated, ios_pkg_dates, None, None, (3, 8))
    print_rows(output_rows)
    '''
