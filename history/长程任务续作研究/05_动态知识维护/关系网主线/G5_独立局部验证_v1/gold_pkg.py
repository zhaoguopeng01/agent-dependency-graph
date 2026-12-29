"""独立判分。只读发行包内原有的 PKG-INFO，不导入构建程序或实验组。"""
from email.parser import Parser
from pathlib import Path
import re
import tarfile

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


_TARGET = {
    "python_full_version": "3.11.8",
    "python_version": "3.11",
    "implementation_name": "cpython",
    "implementation_version": "3.11.8",
    "platform_python_implementation": "CPython",
    "sys_platform": "darwin",
    "platform_system": "Darwin",
    "platform_machine": "arm64",
    "os_name": "posix",
    "extra": "",
}


def gold(path: Path) -> dict:
    """读取最终公布的十个字段。install 是生效的直接依赖，不解析间接依赖。"""
    with tarfile.open(path, mode="r:gz") as archive:
        (member,) = [m for m in archive if m.isfile() and re.fullmatch(r"[^/]+/PKG-INFO", m.name)]
        raw = archive.extractfile(member).read().decode("utf-8")
    msg = Parser().parsestr(raw)
    if msg.defects or msg.is_multipart():
        raise ValueError(f"无效发行元数据 {path}")
    row = {}
    for field in ("name", "summary", "version", "requires-python"):
        (row[field],) = msg.get_all(field, [])
    row["body"] = msg.get_payload()
    row["classifiers"] = sorted(msg.get_all("Classifier", []))
    urls = []
    for item in msg.get_all("Project-URL", []):
        label, url = item.split(",", 1)
        urls.append([label.strip().lower(), url.strip()])
    row["urls"] = sorted(urls)
    row["extras"] = sorted(canonicalize_name(x) for x in msg.get_all("Provides-Extra", []))
    requires, install = [], []
    for text in msg.get_all("Requires-Dist", []):
        req = Requirement(text)
        marker = str(req.marker or "")
        active = req.marker is None or req.marker.evaluate(environment=_TARGET)
        if re.search(r"\bextra\b", marker):
            if active:
                raise ValueError(f"无 extra 仍生效的可选依赖 {text}")
            continue
        if req.url or req.extras:
            raise ValueError(f"当前字段定义不能无损表达 {text}")
        pair = [canonicalize_name(req.name), str(req.specifier)]
        requires.append([*pair, marker])
        if active:
            install.append(pair)
    row["requires"] = sorted(requires)
    row["install"] = sorted(install)
    return row


if __name__ == "__main__":
    data = Path(__file__).resolve().parents[2] / "B_第二批_v1" / "data"
    for folder, package in (("P1", "pandas"), ("P3", "pydantic")):
        archives = sorted((data / folder).glob(f"{package}-2.*.tar.gz"))
        assert len(archives) == 10
        for path in archives:
            result = gold(path)
            assert path.name == f"{result['name']}-{result['version']}.tar.gz"
            assert len(result) == 10 and result["body"].endswith("\n")
            assert len(result["install"]) == (4 if package == "pandas" else 3)
            assert len(dict(result["install"])) == len(result["install"])
            assert all(result[k] == sorted(result[k]) for k in
                       ("urls", "extras", "requires", "install", "classifiers"))
        print(package, len(archives), "期公开元数据核读通过")
