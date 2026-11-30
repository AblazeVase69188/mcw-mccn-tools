import datetime
import json
from pathlib import Path
import subprocess
import sys
import tomllib
import zipfile

import py7zr
import requests

import g79_notice_parse
import g79_version_row
import mccn_version_lib


MCCN_VERSION_KEYS = ("china-win", "china-win-be", "china-win-be-dev", "china-android", "china-android-pre", "china-android-dev", "china-ios", "china-mac", "china-ios-dev", "china-studio")


def is_file_exists(filename):
    """判断output目录下的文件是否存在，同时确保output目录存在"""
    dir = Path("output")
    if not dir.exists():
        dir.mkdir()
    
    file_path = dir / filename
    return file_path.exists()


def get_zip_modify_time(filename):
    """
    获取cache目录下的zip/7z修改时间，返回“Y年M月D日”，解析失败返回“&ndash;”
    
    不会确保cache目录存在，必须先调用下载函数
    """
    dir = Path("cache")
    file_path = dir / filename
    latest_time = None

    if file_path.suffix in [".zip", ".apk"]:
        try:
            with zipfile.ZipFile(file_path, 'r') as z:
                for info in z.infolist():
                    dt = datetime.datetime(*info.date_time)
                    if latest_time is None or dt > latest_time:
                        latest_time = dt
            return f"{latest_time.year}年{latest_time.month}月{latest_time.day}日"
        except Exception as e:
            print(f"解析ZIP文件失败：{e}")
            return "&ndash;"
    
    elif file_path.suffix == ".7z":
        try:
            with py7zr.SevenZipFile(file_path, 'r') as z:
                for file_info in z.files:
                    mtime = file_info.lastwritetime.totimestamp()
                    if latest_time is None or mtime > latest_time:
                        latest_time = mtime
            latest_time = datetime.datetime.fromtimestamp(latest_time)
            return f"{latest_time.year}年{latest_time.month}月{latest_time.day}日"
        except Exception as e:
            print(f"解析7z文件失败：{e}")
            return "&ndash;"


def mcw_api(extra_params):
    """
    调用中文Minecraft Wiki MediaWiki API，返回json
    
    未配置UA时直接返回
    """
    if session is None:
        return None
    params = {
        "format": "json",
        "formatversion": 2
    }
    params.update(extra_params)
    response = session.get("https://zh.minecraft.wiki/api.php", params=params)
    response.raise_for_status()
    return response.json()


def get_section_index_by_name(page_name, section_name):
    """根据段落名称获取段落在Wiki页面上的索引，失败返回-1"""
    params = {
        "action": "parse",
        "page": page_name,
        "prop": "sections"
    }
    try:
        section_data = mcw_api(params)
    except Exception as e:
        print(f"获取Wiki页面段落信息失败：{e}")
        return -1
    if not section_data or "error" in section_data:
        return -1
    sections = section_data["parse"]["sections"]
    for section in sections:
        if section["anchor"] == section_name:
            return int(section["index"])
    return -1


def get_edit_url(page_name, section=None):
    """输出Wiki编辑链接，可选段落索引或名称"""
    if isinstance(section, int) and section >= 0:
        return "https://zh.minecraft.wiki/w/" + requests.utils.quote(page_name) + f"?action=edit&section={section}"
    if isinstance(section, str):
        section = get_section_index_by_name(page_name, section)
        if section >= 0:
            return "https://zh.minecraft.wiki/w/" + requests.utils.quote(page_name) + f"?action=edit&section={section}"
    return "https://zh.minecraft.wiki/w/" + requests.utils.quote(page_name) + "?action=edit"


def get_page_wikitext(page_name):
    """获取Wiki页面源代码，返回wikitext"""
    params = {
        "action": "query",
        "prop": "revisions",
        "titles": page_name,
        "rvprop": "content",
        "rvslots": "main",
        "rvcontentformat-main": "text/x-wiki"
    }
    try:
        page_data = mcw_api(params)
    except Exception as e:
        print(f"获取Wiki页面源代码失败：{e}")
        return None
    if not page_data:
        return None
    return page_data["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"]


def get_mcw_mccn_version_info():
    """获取Template:Version保存的中国版版本号，返回字典"""
    version_template = get_page_wikitext("Template:Version")
    if not version_template:
        return None

    lines = version_template.splitlines()
    mccn_version_info = {}
    start_idx = None
    for i, line in enumerate(lines):
        if line.strip().replace(" ", "").startswith("|china-win="):
            start_idx = i
            break

    if start_idx is None:
        print("Wiki版本号记录格式有误，请手工更新")
        return None
    
    for i in range(start_idx, start_idx + len(MCCN_VERSION_KEYS)):
        line = lines[i].strip().replace(" ", "")
        if "=" not in line or len(line.split("=")) != 2:
            print("Wiki版本号记录格式有误，请手工更新")
            return None

        key, value = line.split("=")
        key = key[1:]
        if key not in MCCN_VERSION_KEYS:
            print("Wiki版本号记录格式有误，请手工更新")
            return None

        mccn_version_info[key] = value

    return mccn_version_info


def add_vanchor(rows):
    """
    为版本记录表格添加不重复的锚点，并收集需要重定向的不重复的Android/iOS版本号
    
    锚点优先顺序：Android/iOS/基岩互通版补丁版本号/基岩互通版版本号
    """
    new_rows = [row.copy() for row in rows]
    seen_versions = set()
    mobile_versions = set()
    priorities = ['android', 'ios', 'x19_patch', 'x19_base']

    for platform in priorities:
        for row in new_rows:
            v = row.get(platform)
            if v and v != "&ndash;" and v not in seen_versions:
                seen_versions.add(v)
                row[platform] = f"{{{{text anchor|{v}}}}}"
                if platform in ['android', 'ios']:
                    mobile_versions.add(v)

    return new_rows, mobile_versions


def get_latest_version_from_rows(rows, key):
    """根据版本记录表格获取指定平台最新版本号"""
    for row in rows or []:
        v = row.get(key)
        if v and v != "&ndash;":
            return v
    return ""


def get_g79_last_full_main_version():
    """通过官包下载链接解析手游版最新主版本"""
    try:
        response = requests.get("https://adl.netease.com/d/g/mc/c/gwnew?type=android")
        response.raise_for_status()
        response.encoding = "utf-8"
        text = response.text
    except Exception as e:
        print(f"手游版最新主版本获取失败：{e}")
        input("按回车键退出")
        sys.exit(1)
    start_idx = text.find("https://g79.gdl.netease.com")
    end_idx = text.find(".apk", start_idx)
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        filename_parts = text[start_idx + len("https://g79.gdl.netease.com/"):end_idx].split("-")
        for part in filename_parts:
            if len(part) < 12 or '.' not in part:
                continue
            parts = part.split(".")
            if len(parts) != 4:
                continue
            all_digits = True
            for p in parts:
                if not p.isdigit():
                    all_digits = False
                    break
            if not all_digits:
                continue
            if len(parts[3]) == 6:
                return part

    print("手游版官包链接解析失败")
    return input("填写当前手游版主版本号：").strip()


def get_main_version(full_version):
    """返回3位版本号"""
    parts = full_version.split(".")
    return f"{parts[0]}.{parts[1]}.{parts[2]}"


def get_version_top(version):
    """返回2位版本号（元组）"""
    parts = version.split(".")
    return (int(parts[0]), int(parts[1]))


def get_x19_pb_dev_version_by_url(url):
    """通过下载链接解析基岩互通版开发者测试版版本号"""
    start_idx = url.rfind("_")
    end_idx = url.rfind(".zip")
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        return url[start_idx + 1:end_idx]
    else:
        print("基岩互通版开发者测试版版本号解析失败")
        return input("填写当前的基岩互通版开发者测试版版本号：").strip()


def parse_x19_notice(notice_raw):
    """解析Java经典版/开发者启动器更新公告"""
    parts = notice_raw.splitlines()
    blocks = []
    for p in parts:
        text = p.strip()
        if text:
            blocks.append(format_x19_notice(text))
    return blocks


def format_x19_notice(notice_line):
    """
    分割Java经典版/开发者启动器更新公告文字

    移除开头的“- ”“数字、”“数字. ”，然后在开头添加“* ”
    """
    if notice_line.startswith("- "):
        return "* " + notice_line[2:]
    
    i = 0
    while i < len(notice_line) and notice_line[i].isdigit():
        i += 1
    if i > 0:
        if i < len(notice_line) and notice_line[i] == '、':
            return "* " + notice_line[i+1:]
        if i + 1 < len(notice_line) and notice_line[i] == '.' and notice_line[i+1] == ' ':
            return "* " + notice_line[i+2:]
    
    return "* " + notice_line


try:
    with open("config.toml", "rb") as f:
        config = tomllib.load(f)
except (tomllib.TOMLDecodeError, OSError) as e:
    print(f"配置文件解析失败：{e}")
    print("请检查config.toml是否正确配置")
    sys.exit(1)

user_agent = config["user_agent"]
session = requests.Session()
session.headers.update({"User-Agent": user_agent})
if not user_agent:
    print("未配置UA，部分与Wiki有关的功能可能受限")
    session = None

release_date = datetime.datetime.now().strftime("%Y年%#m月%#d日")

# 手游版/基岩互通版
g79_update_notice_raw = mccn_version_lib.get_g79_notice()
g79_update_notice_json = g79_notice_parse.notice_to_json(g79_update_notice_raw)
g79_main_version_full = get_g79_last_full_main_version()
g79_main_version = get_main_version(g79_main_version_full)
g79_main_version_top = get_version_top(g79_main_version)
g79_android_list, g79_ios_list = mccn_version_lib.get_g79_list()
x19_pb_version_code = mccn_version_lib.get_x19_pb_code()

g79_notice_updated = False
g79_main_version_updated = False
g79_last_main_version = ""
android_updated = []
android_pkg_dates = []
ios_updated = []
ios_pkg_dates = []
g79_preview_version_top = None
g79_preview_version_history = []
g79_version_history = []
g79_old_version_history = []
pb_updated = False
pb_version_updated = False

if is_file_exists("g79.json"):
    with open("output/g79.json", "r", encoding="utf-8") as f:
        g79_json = json.load(f)

    # 旧正式版主版本号用于把仍在更新的上一主版本单独成表
    g79_last_main_version = g79_json.get("last_main_version", "")
    
    android_updated = [item for item in g79_android_list if item not in g79_json["android"]]
    ios_updated = [item for item in g79_ios_list if item not in g79_json["ios"]]

    if g79_json["update_notice"] != g79_update_notice_json:
        print("发现手游版更新公告更新")
        notice_diff = g79_notice_parse.notice_diff(g79_json["update_notice"], g79_update_notice_json)
        g79_json["update_notice"] = g79_update_notice_json
        g79_notice_updated = True
    if g79_json["main_version"] != g79_main_version:
        print("发现手游版主版本更新")
        g79_json["last_main_version"] = g79_json["main_version"]
        g79_last_main_version = g79_json["main_version"]
        g79_json["main_version"] = g79_main_version
        g79_main_version_updated = True
    if android_updated:
        print("发现手游版Android更新")
        g79_json["android"] = g79_android_list
    if ios_updated:
        print("发现手游版iOS更新")
        g79_json["ios"] = g79_ios_list
    if g79_json["pb_version_code"] != x19_pb_version_code:
        print("发现基岩互通版更新")
        g79_json["pb_version_code"] = x19_pb_version_code
        pb_updated = True
    if not g79_notice_updated and not android_updated and not ios_updated and not pb_updated and not g79_main_version_updated:
        print("没有发现手游版更新")
    else:
        x19_pb_version = None
        x19_pb_patch_version = None
        if pb_updated:
            x19_pb_version = mccn_version_lib.get_x19_pb_version(x19_pb_version_code)
            x19_pb_patch_version = mccn_version_lib.get_x19_pb_patch_version(x19_pb_version_code)
            if g79_json["pb_version"] != x19_pb_version:
                pb_version_updated = True
                g79_json["pb_version"] = x19_pb_version

            x19_pb_top = get_version_top(x19_pb_version)
            if x19_pb_top > g79_main_version_top:
                print("发现手游版主版本更新")
                g79_main_version_new = get_main_version(x19_pb_version)
                print(f"⭐ 编辑主版本页面：{get_edit_url(f'中国版:手游版{g79_main_version_new}')}")
                print("内容为：")
                print("|-")
                print("| &ndash;")
                print("| &ndash;")
                print(f"| {{{{text anchor|{x19_pb_version}}}}}") if x19_pb_version != x19_pb_patch_version else print(f"| {x19_pb_version}")
                print(f"| {{{{text anchor|{x19_pb_patch_version}}}}}")
                print("| &ndash;")
                print(f"| {release_date}")
                print("| &ndash;")

                print(f"⭐ 重定向页面：{get_edit_url(f'中国版:基岩互通版{x19_pb_patch_version}')}，内容为：#REDIRECT [[中国版:手游版{g79_main_version_new}#{x19_pb_patch_version}]]")
                if x19_pb_version != x19_pb_patch_version:
                    print(f"⭐ 重定向页面：{get_edit_url(f'中国版:基岩互通版{x19_pb_version}')}，内容为：#REDIRECT [[中国版:手游版{g79_main_version_new}#{x19_pb_version}]]")

                print(f"⭐ 编辑手游版版本记录（热更新）：{get_edit_url('中国版:手游版版本记录/热更新', 1)}")
                print("内容为：")
                print("|-")
                print("| &ndash;")
                print("| &ndash;")
                print(f"| {x19_pb_version}")
                print(f"| {x19_pb_patch_version}")
                print("| &ndash;")
                print(f"| {release_date}")

        if g79_notice_updated:
            print("更新公告发生了以下更改：")
            print(notice_diff)
            g79_update_notice_text = g79_notice_parse.format_notice(g79_update_notice_json)

        if android_updated:
            for v in android_updated:
                mccn_version_lib.get_g79_pkg("android", v)
                mtime = get_zip_modify_time(f"android_{v}.zip")
                android_pkg_dates.append(mtime)

        if ios_updated:
            for v in ios_updated:
                mccn_version_lib.get_g79_pkg("ios", v)
                mtime = get_zip_modify_time(f"ios_{v}.zip")
                ios_pkg_dates.append(mtime)
        
        if android_updated or ios_updated or pb_updated:
            g79_preview_version_top, g79_preview_version_history, g79_version_history, g79_old_version_history = g79_version_row.get_rows(android_updated, android_pkg_dates, ios_updated, ios_pkg_dates, x19_pb_version, x19_pb_patch_version, g79_main_version_top, g79_last_main_version)
            g79_preview_version_history_vanchor, preview_mobile_versions = add_vanchor(g79_preview_version_history)
            g79_version_history_vanchor, mobile_versions = add_vanchor(g79_version_history)
            g79_old_version_history_vanchor, old_mobile_versions = add_vanchor(g79_old_version_history)

            if g79_preview_version_history:
                print(f"⭐ 编辑热更新段落（抢先体验版）：{get_edit_url(f'中国版:手游版{g79_preview_version_top}.0', '热更新')}")
                print("内容为：")
                for row in g79_preview_version_history_vanchor:
                    print("|-")
                    print(f"| {row['android']}")
                    print(f"| {row['ios']}")
                    print(f"| {row['pack_date']}")
                    print(f"| {release_date}")
                    print(f"|\n{g79_update_notice_text}") if g79_notice_updated else print("| &ndash;")

                for v in preview_mobile_versions:
                    print(f"⭐ 重定向页面（抢先体验版）：{get_edit_url(f'中国版:手游版{v}')}，内容为：#REDIRECT [[中国版:手游版{g79_preview_version_top}.0#{v}]]")

            if g79_version_history:
                print(f"⭐ 编辑热更新段落：{get_edit_url(f'中国版:手游版{g79_main_version}', '热更新')}")
                print("内容为：")
                for row in g79_version_history_vanchor:
                    print("|-")
                    print(f"| {row['android']}")
                    print(f"| {row['ios']}")
                    if pb_version_updated or row['x19_base'] == "&ndash;":
                        print(f"| {row['x19_base']}")
                    else:
                        print(f"| rowspan=\"2\" | {row['x19_base']}")
                    print(f"| {row['x19_patch']}")
                    print(f"| {row['pack_date']}")
                    print(f"| {release_date}")
                    print(f"|\n{g79_update_notice_text}") if g79_notice_updated else print("| &ndash;")

                for v in mobile_versions:
                    print(f"⭐ 重定向页面：{get_edit_url(f'中国版:手游版{v}')}，内容为：#REDIRECT [[中国版:手游版{g79_main_version}#{v}]]")
                x19_pb_versions = []
                if x19_pb_patch_version:
                    x19_pb_versions.append(x19_pb_patch_version)
                if pb_version_updated and x19_pb_version != x19_pb_patch_version:
                    x19_pb_versions.append(x19_pb_version)
                for v in x19_pb_versions:
                    print(f"⭐ 重定向页面：{get_edit_url(f'中国版:基岩互通版{v}')}，内容为：#REDIRECT [[中国版:手游版{g79_main_version}#{v}]]")

            if g79_old_version_history:
                print(f"⭐ 编辑热更新段落（旧正式版）：{get_edit_url(f'中国版:手游版{g79_last_main_version}', '热更新')}")
                print("内容为：")
                for row in g79_old_version_history_vanchor:
                    print("|-")
                    print(f"| {row['android']}")
                    print(f"| {row['ios']}")
                    print(f"| {row['x19_base']}")
                    print(f"| {row['x19_patch']}")
                    print(f"| {row['pack_date']}")
                    print(f"| {release_date}")
                    print(f"|\n{g79_update_notice_text}") if g79_notice_updated else print("| &ndash;")

                for v in old_mobile_versions:
                    print(f"⭐ 重定向页面（旧正式版）：{get_edit_url(f'中国版:手游版{v}')}，内容为：#REDIRECT [[中国版:手游版{g79_last_main_version}#{v}]]")

            if g79_preview_version_history or g79_version_history or g79_old_version_history:
                print(f"⭐ 编辑手游版版本记录（热更新）：{get_edit_url('中国版:手游版版本记录/热更新', 1)}")
                print("内容为：")

            if g79_preview_version_history:
                for row in g79_preview_version_history:
                    print("|-")
                    print(f"| style=\"background-color:#3d63\" | {row['android']}") if row['android'] != "&ndash;" else print("| &ndash;")
                    print(f"| style=\"background-color:#3d63\" | {row['ios']}") if row['ios'] != "&ndash;" else print("| &ndash;")
                    print(f"| &ndash;")
                    print(f"| &ndash;")
                    print(f"| {row['pack_date']}")
                    print(f"| {release_date}")

            if g79_version_history:
                for row in g79_version_history:
                    print("|-")
                    print(f"| {row['android']}")
                    print(f"| {row['ios']}")
                    if pb_version_updated or row['x19_base'] == "&ndash;":
                        print(f"| {row['x19_base']}")
                    else:
                        print(f"| rowspan=\"2\" | {row['x19_base']}")
                    print(f"| {row['x19_patch']}")
                    print(f"| {row['pack_date']}")
                    print(f"| {release_date}")

            if g79_old_version_history:
                for row in g79_old_version_history:
                    print("|-")
                    print(f"| {row['android']}")
                    print(f"| {row['ios']}")
                    print(f"| &ndash;")
                    print(f"| &ndash;")
                    print(f"| {row['pack_date']}")
                    print(f"| {release_date}")

        elif g79_notice_updated:
            print(f"（可能需要）⭐ 编辑热更新段落：{get_edit_url(f'中国版:手游版{g79_main_version}', '热更新')}")

        if g79_main_version_updated:
            print(f"⭐ 重定向页面：{get_edit_url(f'中国版:手游版{g79_main_version_full}')}，内容为：#REDIRECT [[中国版:手游版{g79_main_version}]]")
            print(f"⭐ 在导航模板和上一个版本页面添加新版本：{get_edit_url('Template:Navbox China Edition versions')}")
            print(f"⭐ 编辑手游版版本记录：{get_edit_url('中国版:手游版版本记录')}")

        if pb_version_updated:
            print(f"⭐ 编辑基岩互通版版本记录：{get_edit_url('中国版:基岩互通版版本记录', 1)}")
            print("内容为：")
            print("|-")
            print(f"| [[MCCN:基岩互通版{x19_pb_version}|{x19_pb_version}]]")
            print(f"| {release_date}")

        with open("output/g79.json", "w", encoding="utf-8") as f:
            json.dump(g79_json, f, ensure_ascii=False, indent=4)
        print("已保存更新内容至本地")

else:
    print("本地没有手游版信息，仅做保存操作")
    g79_last_main_version = input("填写旧正式版主版本号（如3.9.15，没有则直接回车）：").strip()
    x19_pb_version = mccn_version_lib.get_x19_pb_version(x19_pb_version_code)
    g79_json = {
        "update_notice": g79_update_notice_json,
        "main_version": g79_main_version,
        "last_main_version": g79_last_main_version,
        "android": g79_android_list,
        "ios": g79_ios_list,
        "pb_version_code": x19_pb_version_code,
        "pb_version": x19_pb_version
    }
    with open("output/g79.json", "w", encoding="utf-8") as f:
        json.dump(g79_json, f, ensure_ascii=False, indent=4)

# 手游版开发者测试版
android_dev_version = mccn_version_lib.get_android_dev_version()
x19_pb_dev_url = mccn_version_lib.get_x19_pb_dev_url()
x19_pb_dev_version = get_x19_pb_dev_version_by_url(x19_pb_dev_url)
android_dev_updated = False
x19_pb_dev_updated = False
if is_file_exists("g79_dev.json"):
    with open("output/g79_dev.json", "r", encoding="utf-8") as f:
        g79_dev_json = json.load(f)

    if g79_dev_json["android_dev_version"] != android_dev_version:
        print("发现Android开发者测试版更新")
        g79_dev_json["android_dev_version"] = android_dev_version
        android_dev_updated = True

    if g79_dev_json["x19_pb_dev_version"] != x19_pb_dev_version:
        print("发现基岩互通版开发者测试版更新")
        g79_dev_json["x19_pb_dev_version"] = x19_pb_dev_version
        x19_pb_dev_updated = True

    if not android_dev_updated and not x19_pb_dev_updated:
        print("没有发现手游版开发者测试版更新")

    else:
        if android_dev_updated:
            android_dev_type = mccn_version_lib.get_android_dev_type()
            mccn_version_lib.get_zip(android_dev_version, android_dev=True)
            android_dev_pkgdate = get_zip_modify_time(f"dev_launcher_{android_dev_version}.apk")
            
            print(f"⭐ 编辑开发者测试版段落：{get_edit_url('中国版:手游版版本记录', 'Android')}")
            print("内容为：")
            print("|-")
            print(f"| {{{{text anchor|{android_dev_version}}}}}")
            print(f"| {android_dev_type}")
            print(f"| {android_dev_pkgdate}")
            print(f"| {release_date}")
            print("| &ndash;")

        if x19_pb_dev_updated:
            mccn_version_lib.get_zip(x19_pb_dev_url)
            x19_pb_dev_pkgdate = get_zip_modify_time(x19_pb_dev_url.split("/")[-1])
            
            print(f"⭐ 编辑开发者测试版段落：{get_edit_url('中国版:基岩互通版版本记录', '开发者测试版')}")
            print("内容为：")
            print("|-")
            print(f"| {{{{text anchor|{x19_pb_dev_version}}}}}")
            print(f"| {x19_pb_dev_pkgdate}")
            print(f"| {release_date}")
            print("| &ndash;")

        with open("output/g79_dev.json", "w", encoding="utf-8") as f:
            json.dump(g79_dev_json, f, ensure_ascii=False, indent=4)

else:
    print("本地没有手游版开发者测试版信息，仅做保存操作")
    x19_pb_dev_url = mccn_version_lib.get_x19_pb_dev_url()
    x19_pb_dev_version = get_x19_pb_dev_version_by_url(x19_pb_dev_url)
    g79_dev_json = {
        "android_dev_version": android_dev_version,
        "x19_pb_dev_version": x19_pb_dev_version
    }
    with open("output/g79_dev.json", "w", encoding="utf-8") as f:
        json.dump(g79_dev_json, f, ensure_ascii=False, indent=4)

# Java经典版
x19_version_list = mccn_version_lib.get_x19_versions()
x19_last_version = x19_version_list[-1]
x19_version_parts = x19_last_version.split(".")
x19_main_version = f"{x19_version_parts[0]}.{x19_version_parts[1]}.0"  # 期待Java经典版版本体系重构
x19_update_notice_raw = mccn_version_lib.get_x19_notice(f"{x19_version_parts[0]}.{x19_version_parts[1]}.{x19_version_parts[2]}")
x19_update_notice_json = parse_x19_notice(x19_update_notice_raw)

x19_updated = []
x19_notice_removed = []
x19_notice_added = []
x19_notice_updated = False
x19_pkg_dates = []

if is_file_exists("x19.json"):
    with open("output/x19.json", "r", encoding="utf-8") as f:
        x19_json = json.load(f)
    
    x19_updated = [v for v in reversed(x19_version_list) if v not in x19_json["list"]]
    x19_notice_removed = [item for item in x19_json["update_notice"] if item not in x19_update_notice_json]
    x19_notice_added = [item for item in x19_update_notice_json if item not in x19_json["update_notice"]]

    if x19_notice_removed or x19_notice_added:
        print("发现Java经典版更新公告更新")
        if x19_notice_removed:
            print("上一更新公告移除了：")
            for item in x19_notice_removed:
                print("    " + item)
        if x19_notice_added:
            print("当前更新公告添加了：")
            for item in x19_notice_added:
                print("    " + item)
        x19_json["update_notice"] = x19_update_notice_json
        x19_notice_updated = True
    
    if x19_updated:
        print("发现Java经典版更新")
        x19_json["list"] = x19_version_list
        mccn_version_lib.get_x19_pkgs(x19_updated)
        x19_pkg_dates = []
        for v in x19_updated:
            mtime = get_zip_modify_time(f"x19_{v}.7z")
            x19_pkg_dates.append(mtime)

        print(f"⭐ 编辑热更新段落：{get_edit_url(f'中国版:端游版{x19_main_version}', '热更新')}")
        print("内容为：")
        if len(x19_updated) == 1:
            print("|-")
            print(f"| {{{{text anchor|{x19_updated[0]}}}}}")
            print(f"| {x19_pkg_dates[0]}")
            print(f"| {release_date}")
            if x19_notice_updated and x19_update_notice_json != ["* 修复若干问题，优化玩家体验"]:
                print("|\n" + "\n".join(x19_update_notice_json))
            else:
                print("| &ndash;")
        else:
            for idx, (v, t) in enumerate(zip(x19_updated, x19_pkg_dates)):
                print('|-')
                print(f'| {{{{text anchor|{v}}}}}')
                print(f'| {t}')
                if idx == 0:
                    print(f'| rowspan="{len(x19_updated)}" | {release_date}')
                    if x19_notice_updated and x19_update_notice_json != ["* 修复若干问题，优化玩家体验"]:
                        print(f'| rowspan="{len(x19_updated)}" |\n' + '\n'.join(x19_update_notice_json))
                    else:
                        print(f'| rowspan="{len(x19_updated)}" | &ndash;')

        for v in x19_updated:
            print(f"⭐ 重定向页面：{get_edit_url(f'中国版:Java经典版{v}')}，内容为：#REDIRECT [[中国版:端游版{x19_main_version}#{v}]]")

        print(f"⭐ 编辑Java经典版版本记录（热更新）：{get_edit_url('中国版:Java经典版版本记录/热更新', 1)}")
        print("内容为：")
        if len(x19_updated) == 1:
            print("|-")
            print(f"| {x19_updated[0]}")
            print(f"| {x19_pkg_dates[0]}")
            print(f"| {release_date}")
        else:
            for idx, (v, t) in enumerate(zip(x19_updated, x19_pkg_dates)):
                print('|-')
                print(f'| {v}')
                print(f'| {t}')
                if idx == 0:
                    print(f'| rowspan="{len(x19_updated)}" | {release_date}')
    
    if not x19_updated and not x19_notice_updated:
        print("没有发现Java经典版更新")
    else:
        with open("output/x19.json", "w", encoding="utf-8") as f:
            json.dump(x19_json, f, ensure_ascii=False, indent=4)
        print("已保存更新内容至本地")

else:
    print("本地没有Java经典版信息，仅做保存操作")
    x19_json = {
        "list": x19_version_list,
        "update_notice": x19_update_notice_json
    }
    with open("output/x19.json", "w", encoding="utf-8") as f:
        json.dump(x19_json, f, ensure_ascii=False, indent=4)

# 开发者启动器
mcs_version_list = mccn_version_lib.get_mcs_versions()
mcs_last_version = mcs_version_list[-1]
mcs_version_parts = mcs_last_version.split(".")
mcs_update_notice_raw = mccn_version_lib.get_mcs_notice(f"{mcs_version_parts[0]}.{mcs_version_parts[1]}.{mcs_version_parts[2]}")
mcs_update_notice_json = parse_x19_notice(mcs_update_notice_raw)

mcs_updated = []
mcs_notice_removed = []
mcs_notice_added = []
mcs_notice_updated = False
mcs_pkg_dates = []

if is_file_exists("mcs.json"):
    with open("output/mcs.json", "r", encoding="utf-8") as f:
        mcs_json = json.load(f)
    
    mcs_updated = [v for v in reversed(mcs_version_list) if v not in mcs_json["list"]]
    mcs_notice_removed = [item for item in mcs_json["update_notice"] if item not in mcs_update_notice_json]
    mcs_notice_added = [item for item in mcs_update_notice_json if item not in mcs_json["update_notice"]]

    if mcs_notice_removed or mcs_notice_added:
        print("发现开发者启动器更新公告更新")
        if mcs_notice_removed:
            print("上一更新公告移除了：")
            for item in mcs_notice_removed:
                print("    " + item)
        if mcs_notice_added:
            print("当前更新公告添加了：")
            for item in mcs_notice_added:
                print("    " + item)
        mcs_json["update_notice"] = mcs_update_notice_json
        mcs_notice_updated = True
    
    if mcs_updated:
        print("发现开发者启动器更新")
        mcs_json["list"] = mcs_version_list
        mccn_version_lib.get_mcs_pkgs(mcs_updated)
        mcs_pkg_dates = []
        for v in mcs_updated:
            mtime = get_zip_modify_time(f"mcs_{v}.7z")
            mcs_pkg_dates.append(mtime)

        first_new_idx = mcs_version_list.index(mcs_updated[0])
        prev_version = mcs_version_list[first_new_idx - 1]
        mcs_updated.insert(0, prev_version)
        mcs_updated.append("")
        mcs_pkg_dates.insert(0, "")
        mcs_pkg_dates.append("")

        for idx, (v, t) in enumerate(zip(mcs_updated, mcs_pkg_dates)):
            if t == "":
                continue

            print(f"⭐ 创建版本页面：{get_edit_url(f'中国版:开发者启动器{v}')}")
            print("内容为：")
            print("{{Infobox version")
            print(f"|title={v}")
            print(f"|version={v}")
            print("|edition=中国版开发者启动器")
            print(f"|package_date={t}")
            print(f"|date={release_date}")
            print(f"|prev={mcs_updated[idx - 1]}")
            print(f"|next={mcs_updated[idx + 1]}")
            print("}}")
            print(f"'''{v}'''是[[中国版开发者启动器]]的一次更新，发布于{release_date}。")
            print("")
            if mcs_notice_updated:
                print("== 更新内容 ==")
                for item in mcs_update_notice_json:
                    print(item)
                print("")
            print("== 导航 ==")
            print("{{Navbox China Edition versions|开发者启动器}}")

        print(f"⭐ 在上一版本页面的next参数中填写{mcs_updated[1]}：{get_edit_url(f'中国版:开发者启动器{mcs_updated[0]}', 0)}")

        print(f"⭐ 编辑开发者启动器版本记录：{get_edit_url('中国版:开发者启动器版本记录', 1)}")
        print("内容为：")
        for v, t in zip(mcs_updated, mcs_pkg_dates):
            if t == "":
                continue
            print("|-")
            print(f"| [[MCCN:开发者启动器{v}|{v}]]")
            print(f"| {t}")
            print(f"| {release_date}")
        
        print(f"⭐ 编辑版本导航：{get_edit_url('Template:Navbox China Edition versions')}")
        print("内容为：")
        for v, t in zip(mcs_updated, mcs_pkg_dates):
            if t == "":
                continue
            print(f"* [[MCCN:开发者启动器{v}|{v}]]")
        
    if not mcs_updated and not mcs_notice_updated:
        print("没有发现开发者启动器更新")
    else:
        with open("output/mcs.json", "w", encoding="utf-8") as f:
            json.dump(mcs_json, f, ensure_ascii=False, indent=4)
        print("已保存更新内容至本地")

else:
    print("本地没有开发者启动器信息，仅做保存操作")
    mcs_json = {
        "list": mcs_version_list,
        "update_notice": mcs_update_notice_json
    }
    with open("output/mcs.json", "w", encoding="utf-8") as f:
        json.dump(mcs_json, f, ensure_ascii=False, indent=4)

# Template:Version汇总输出
if android_updated or ios_updated or pb_updated or g79_main_version_updated or android_dev_updated or x19_pb_dev_updated or x19_updated or mcs_updated:
    print(f"⭐ 更新版本号：{get_edit_url('Template:Version')}")
    mcw_mccn_version_info = get_mcw_mccn_version_info()
    if mcw_mccn_version_info:
        print("内容为：")

        if x19_updated:
            mcw_mccn_version_info["china-win"] = x19_last_version

        if pb_updated:
            mcw_mccn_version_info["china-win-be"] = x19_pb_patch_version

        if x19_pb_dev_updated:
            mcw_mccn_version_info["china-win-be-dev"] = x19_pb_dev_version

        if g79_main_version_updated:
            # 抢先体验版并入正式版：上一轮的抢先体验版版本号转为正式版版本号
            android_pre = mcw_mccn_version_info.get("china-android-pre", "")
            if android_pre and g79_version_row.get_version_top(android_pre) == g79_main_version_top:
                mcw_mccn_version_info["china-android"] = android_pre
            elif not get_latest_version_from_rows(g79_version_history, "android"):
                mcw_mccn_version_info["china-android"] = g79_main_version_full
            mcw_mccn_version_info["china-android-pre"] = ""

        if android_updated:
            android_last_version = get_latest_version_from_rows(g79_version_history, "android")
            if android_last_version:
                mcw_mccn_version_info["china-android"] = android_last_version
            if g79_preview_version_history:
                mcw_mccn_version_info["china-android-pre"] = get_latest_version_from_rows(g79_preview_version_history, "android")

        if android_dev_updated:
            mcw_mccn_version_info["china-android-dev"] = android_dev_version

        if ios_updated:
            ios_last_version = get_latest_version_from_rows(g79_version_history, "ios")
            if ios_last_version:
                mcw_mccn_version_info["china-ios"] = ios_last_version
                mcw_mccn_version_info["china-mac"] = ios_last_version

        if mcs_updated:
            mcw_mccn_version_info["china-studio"] = mcs_last_version

        for key in MCCN_VERSION_KEYS:
            value = mcw_mccn_version_info[key]
            if value:
                print(f"| {key} = {value}")
            else:
                print(f"| {key} =")

input("按回车键退出...")