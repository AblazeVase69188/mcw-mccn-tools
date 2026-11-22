'''
此文件目前仅做过渡作用，未来main.py处理异常逻辑完善后将直接调用mvlp/mvlc。
'''
import os
from typing import List, Tuple


class MCCNVersionLibError(Exception):
    """mccn_version_lib 运行错误 —— 网络请求失败或数据解析异常"""
    pass


current_dir = os.path.dirname(os.path.abspath(__file__))
mvlp_path = os.path.join(current_dir, "mvlp.py")
mvlc_path = os.path.join(current_dir, "mvlc.pyd")

if os.path.isfile(mvlp_path):
    import mvlp as lib
    lib_type = 0
elif os.path.isfile(mvlc_path):
    import mvlc as lib
    lib_type = 1
else:
    raise ImportError("未找到运行库")


def get_g79_notice() -> str:
    """获取手游版更新公告"""
    if lib_type == 0:
        result = lib.get_g79_notice()
    elif lib_type == 1:
        result = lib.get_g79_notice()
    if not result:
        raise MCCNVersionLibError("获取手游版更新公告失败：返回空内容")
    return result


def get_g79_list() -> Tuple[List[str], List[str]]:
    """获取手游版补丁包列表"""
    if lib_type == 0:
        android_list, ios_list = lib.get_g79_list()
    elif lib_type == 1:
        android_list, ios_list = lib.get_g79_list()
    if not android_list or not ios_list:
        raise MCCNVersionLibError("获取手游版补丁包列表失败：Android或iOS列表为空")
    return android_list, ios_list


def get_x19_pb_code() -> str:
    """获取基岩互通版版本"""
    if lib_type == 0:
        result = lib.get_x19_pb_code()
    elif lib_type == 1:
        result = lib.get_x19_pb_code()
    if not result:
        raise MCCNVersionLibError("获取基岩互通版版本信息失败：返回空内容")
    return result


def get_x19_pb_version(code: str) -> str:
    """获取基岩互通版版本号"""
    if lib_type == 0:
        result = lib.get_x19_pb_version(code)
    elif lib_type == 1:
        result = lib.get_x19_pb_version(code)
    if not result:
        raise MCCNVersionLibError(f"获取基岩互通版版本号失败")
    return result


def get_x19_pb_patch_version(code: str) -> str:
    """获取基岩互通版补丁版本号"""
    if lib_type == 0:
        result = lib.get_x19_pb_patch_version(code)
    elif lib_type == 1:
        result = lib.get_x19_pb_patch_version(code)
    if not result:
        raise MCCNVersionLibError(f"获取基岩互通版补丁版本号失败")
    return result


def get_g79_pkg(platform: str, version: str) -> bool:
    """获取手游版补丁包"""
    if lib_type == 0:
        result = lib.get_g79_pkg(platform, version)
    elif lib_type == 1:
        result = lib.get_g79_pkg(platform, version)
    if not result:
        raise MCCNVersionLibError(f"获取手游版补丁包失败：platform={platform}, version={version}")
    return result


def get_android_dev_version() -> str:
    """获取Android开发者测试版版本号"""
    if lib_type == 0:
        result = lib.get_android_dev_version()
    elif lib_type == 1:
        result = lib.get_android_dev_version()
    if not result:
        raise MCCNVersionLibError("获取Android开发者测试版版本号失败：返回空内容")
    return result


def get_android_dev_type() -> str:
    """获取Android开发者测试版类型"""
    if lib_type == 0:
        result = lib.get_android_dev_type()
    elif lib_type == 1:
        result = lib.get_android_dev_type()
    if not result:
        raise MCCNVersionLibError("获取Android开发者测试版类型失败：返回空内容")
    return result


def get_x19_pb_dev_url() -> str:
    """获取基岩互通版开发者测试版下载地址"""
    if lib_type == 0:
        result = lib.get_x19_pb_dev_url()
    elif lib_type == 1:
        result = lib.get_x19_pb_dev_url()
    if not result:
        raise MCCNVersionLibError("获取基岩互通版开发者测试版下载地址失败")
    return result


def get_zip(url: str, android_dev: bool = False, override_filename: str = "") -> bool:
    """获取压缩包"""
    if lib_type == 0:
        result = lib.get_zip(url, android_dev, override_filename)
    elif lib_type == 1:
        result = lib.get_zip(url, android_dev, override_filename)
    if not result:
        filename = override_filename or url.split("/")[-1]
        raise MCCNVersionLibError(f"下载压缩包失败：{filename}")
    return result


def get_x19_versions() -> List[str]:
    """获取Java经典版版本列表"""
    if lib_type == 0:
        result = lib.get_x19_versions()
    elif lib_type == 1:
        result = lib.get_x19_versions()
    if not result:
        raise MCCNVersionLibError("获取Java经典版版本列表失败：返回空列表")
    return result


def get_x19_notice(version: str) -> str:
    """获取Java经典版更新公告"""
    if lib_type == 0:
        result = lib.get_x19_notice(version)
    elif lib_type == 1:
        result = lib.get_x19_notice(version)
    if not result:
        raise MCCNVersionLibError(f"获取Java经典版更新公告失败：version={version}")
    return result


def get_x19_pkgs(versions: List[str]) -> List[bool]:
    """获取Java经典版版本打包日期"""
    if lib_type == 0:
        results = lib.get_x19_pkgs(versions)
    elif lib_type == 1:
        results = lib.get_x19_pkgs(versions)
    if not results:
        raise MCCNVersionLibError("获取Java经典版补丁包列表失败：返回空列表")
    for v, ok in zip(versions, results):
        if not ok:
            raise MCCNVersionLibError(f"下载Java经典版补丁包失败：version={v}")
    return results


def get_mcs_versions() -> List[str]:
    """获取开发者启动器版本列表"""
    if lib_type == 0:
        result = lib.get_mcs_versions()
    elif lib_type == 1:
        result = lib.get_mcs_versions()
    if not result:
        raise MCCNVersionLibError("获取开发者启动器版本列表失败：返回空列表")
    return result


def get_mcs_notice(version: str) -> str:
    """获取开发者启动器更新公告"""
    if lib_type == 0:
        result = lib.get_mcs_notice(version)
    elif lib_type == 1:
        result = lib.get_mcs_notice(version)
    if not result:
        raise MCCNVersionLibError(f"获取开发者启动器更新公告失败：version={version}")
    return result


def get_mcs_pkgs(versions: List[str]) -> List[bool]:
    """获取开发者启动器版本打包日期"""
    if lib_type == 0:
        results = lib.get_mcs_pkgs(versions)
    elif lib_type == 1:
        results = lib.get_mcs_pkgs(versions)
    if not results:
        raise MCCNVersionLibError("获取开发者启动器补丁包列表失败：返回空列表")
    for v, ok in zip(versions, results):
        if not ok:
            raise MCCNVersionLibError(f"下载开发者启动器补丁包失败：version={v}")
    return results
