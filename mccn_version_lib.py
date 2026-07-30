import os
from typing import List, Tuple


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
        return lib.get_g79_notice()
    elif lib_type == 1:
        return lib.get_g79_notice().decode("utf-8")


def get_g79_list() -> Tuple[List[str], List[str]]:
    """获取手游版补丁包列表"""
    if lib_type == 0:
        return lib.get_g79_list()
    elif lib_type == 1:
        return lib.get_g79_list()


def get_x19_pb_code() -> str:
    """获取基岩互通版版本"""
    if lib_type == 0:
        return lib.get_x19_pb_code()
    elif lib_type == 1:
        return lib.get_x19_pb_code()


def get_g79_pkg(platform: str, version: str) -> bool:
    """获取手游版补丁包"""
    if lib_type == 0:
        return lib.get_g79_pkg(platform, version)
    elif lib_type == 1:
        return lib.get_g79_pkg(platform, version)


def get_zip(url: str, android_dev: bool = False, override_filename: str = "") -> bool:
    """获取压缩包修改时间"""
    if lib_type == 0:
        return lib.get_zip(url, android_dev, override_filename)
    elif lib_type == 1:
        return lib.get_zip(url, android_dev, override_filename)


def get_x19_versions() -> List[str]:
    """获取Java经典版版本列表"""
    if lib_type == 0:
        return lib.get_x19_versions()
    elif lib_type == 1:
        return lib.get_x19_versions()


def get_x19_notice(version: str) -> str:
    """获取Java经典版更新公告"""
    if lib_type == 0:
        return lib.get_x19_notice(version)
    elif lib_type == 1:
        return lib.get_x19_notice(version).decode("gbk")


def get_x19_pkgs(versions: List[str]) -> List[bool]:
    """获取Java经典版版本打包日期"""
    if lib_type == 0:
        return lib.get_x19_pkgs(versions)
    elif lib_type == 1:
        return lib.get_x19_pkgs(versions)


def get_mcs_versions() -> List[str]:
    """获取开发者启动器版本列表"""
    if lib_type == 0:
        return lib.get_mcs_versions()
    elif lib_type == 1:
        return lib.get_mcs_versions()


def get_mcs_notice(version: str) -> str:
    """获取开发者启动器更新公告"""
    if lib_type == 0:
        return lib.get_mcs_notice(version)
    elif lib_type == 1:
        return lib.get_mcs_notice(version).decode("utf-8")


def get_mcs_pkgs(versions: List[str]) -> List[bool]:
    """获取开发者启动器版本打包日期"""
    if lib_type == 0:
        return lib.get_mcs_pkgs(versions)
    elif lib_type == 1:
        return lib.get_mcs_pkgs(versions)
