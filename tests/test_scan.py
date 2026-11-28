import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from picshelf import scan  # noqa: E402
from PIL import Image  # noqa: E402


def make_image(path, size=(64, 48), color=(200, 30, 30)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def test_scan_counts_and_filters(tmp_path):
    root = tmp_path / "pics"
    make_image(str(root / "a.jpg"), (40, 40))
    make_image(str(root / "b.png"), (40, 40))
    make_image(str(root / "sub" / "c.PNG"), (30, 30))
    (root / "note.txt").write_text("not an image", encoding="utf-8")
    (root / "sub" / "readme.md").write_text("x", encoding="utf-8")

    tree = scan.scan_tree(str(root))

    assert tree.total == 3
    assert tree.total_size > 0
    names = sorted(i.name for i in scan.iter_images(tree))
    assert names == ["a.jpg", "b.png", "c.PNG"]
    # 只包含图片的分支，且子目录被正确挂上
    assert len(tree.children) == 1
    assert tree.children[0].total == 1
    assert all(not i.name.endswith(".txt") for i in scan.iter_images(tree))
