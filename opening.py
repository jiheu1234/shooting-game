"""오프닝 스토리 실행과 종료 상태 확인."""

from pathlib import Path
import subprocess
import sys


# 정상 완료: 게임 시작 / 창 닫기·ESC: 전체 실행 종료
def play_opening():
    root = Path(__file__).resolve().parent
    script = root / "story" / "scene.py"
    if not script.is_file():
        raise FileNotFoundError("story/scene.py가 없습니다.")

    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(script.parent),
        check=False,
    )
    if result.returncode == 0:
        return True
    if result.returncode == 10:
        return False
    raise RuntimeError(
        f"스토리 실행이 중단되었습니다. 종료 코드: {result.returncode}"
    )
