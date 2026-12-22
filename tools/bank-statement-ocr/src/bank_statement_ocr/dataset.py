"""dataset.py - 해상도별 페이지 이미지 조회 모듈.

지정된 루트 디렉토리 아래 해상도별 서브디렉토리(200dpi, 300dpi, ...)에서
페이지 이미지(JPG)를 조회하고, 페이지 간 대응 관계를 확인합니다.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re


@dataclass(frozen=True)
class PageImage:
    """단일 페이지 이미지 정보."""

    account_id: str
    page_number: int
    dpi: int
    path: Path

    @property
    def filename(self) -> str:
        return self.path.name


@dataclass(frozen=True)
class Dataset:
    """해상도별 페이지 데이터셋."""

    root: Path
    pages: list[PageImage]

    def by_dpi(self, dpi: int) -> list[PageImage]:
        """특정 해상도의 페이지 목록을 페이지 번호 순으로 반환."""
        return sorted(
            (p for p in self.pages if p.dpi == dpi),
            key=lambda p: p.page_number,
        )

    def by_account(self, account_id: str) -> list[PageImage]:
        """특정 계좌의 모든 페이지를 반환."""
        return sorted(
            (p for p in self.pages if p.account_id == account_id),
            key=lambda p: (p.dpi, p.page_number),
        )

    def pages_per_dpi(self) -> dict[int, int]:
        """해상도별 페이지 수를 반환."""
        result: dict[int, int] = {}
        for p in self.pages:
            result[p.dpi] = result.get(p.dpi, 0) + 1
        return result


# 파일명 패턴: {계좌번호}-{페이지번호:04d}.jpg
# 예: 19122026155219-0001.jpg
_FILENAME_PATTERN = re.compile(r"^(.+?)-(\d{4})\.jpg$", re.IGNORECASE)


def load_dataset(root: str | Path) -> Dataset:
    """루트 디렉토리 아래 해상도별 서브디렉토리를 스캔해 Dataset을 반환.

    Args:
        root: 데이터 루트 경로. 예: data/ 또는 tools/ocr/samples/

    Returns:
        Dataset: 발견된 모든 페이지 이미지 정보.

    Raises:
        FileNotFoundError: root 디렉토리가 존재하지 않을 때.
    """
    root_path = Path(root)
    if not root_path.is_dir():
        raise FileNotFoundError(f"Dataset root not found: {root_path}")

    pages: list[PageImage] = []

    for dpi_dir in sorted(root_path.iterdir()):
        if not dpi_dir.is_dir():
            continue

        # 디렉토리명에서 DPI 추출 (예: "200dpi" -> 200)
        dpi_match = re.match(r"^(\d+)dpi$", dpi_dir.name, re.IGNORECASE)
        if not dpi_match:
            continue
        dpi = int(dpi_match.group(1))

        for img_path in sorted(dpi_dir.rglob("*.jpg")):
            filename_match = _FILENAME_PATTERN.match(img_path.name)
            if not filename_match:
                # 파일명 규칙과 맞지 않는 파일은 스킵
                continue

            account_id = filename_match.group(1)
            page_number = int(filename_match.group(2))

            pages.append(
                PageImage(
                    account_id=account_id,
                    page_number=page_number,
                    dpi=dpi,
                    path=img_path,
                )
            )

    return Dataset(root=root_path, pages=pages)