import json
import os
from pathlib import Path
from typing import Protocol

'''
        #
# 후속 온라인 계정 연동 인터페이스
class AccountBackend(Protocol):
    def sign_up(self, email: str, password: str): ...
    def sign_in(self, email: str, password: str): ...
    def reset_password(self, email: str): ...
    def sign_out(self): ...
    def load_records(self) -> dict: ...
    def submit_run(self, stats: dict) -> dict: ...
'''

# 온라인 미연결 상태 처리
class UnconfiguredAccounts:
    configured = False
    message = "온라인 계정 미연결 — 서버와 인증 서비스 설정이 필요합니다."

    def sign_in(self, email, password):
        raise RuntimeError(self.message)

    def sign_up(self, email, password):
        raise RuntimeError(self.message)

    def reset_password(self, email):
        raise RuntimeError(self.message)

    def sign_out(self):
        pass

    def load_records(self):
        raise RuntimeError(self.message)

    def submit_run(self, stats):
        raise RuntimeError(self.message)


# 이 기기의 게스트 최고 기록
class GuestRecords:
    # 저장된 게스트 기록 불러오기
    def __init__(self, path=None):
        self.path = (
            Path(
                path
                or os.environ.get("BULLET_DEBT_DATA", Path(__file__).parent / "save")
            )
            / "guest.json"
        )
        self.best = {}
        self.error = ""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.best = {
                k: v
                for k, v in data.get("best", {}).items()
                if k in ("score", "survival", "level", "kills", "stage")
                and isinstance(v, (int, float))
                and v >= 0
            }
        except FileNotFoundError:
            pass
        except (ValueError, OSError, TypeError, AttributeError):
            self.error = "기록을 읽지 못했습니다. 새 기록으로 시작합니다."

    # 최고 기록 비교 후 파일 저장
    def save(self, stats):
        new = [k for k, v in stats.items() if v > self.best.get(k, 0)]
        for k, v in stats.items():
            self.best[k] = max(v, self.best.get(k, 0))
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(
                    {"version": 1, "best": self.best}, ensure_ascii=False, indent=2
                ),
                encoding="utf-8",
            )
            tmp.replace(self.path)
        except OSError:
            self.error = "기록 저장 실패: 저장 폴더 권한을 확인해 주세요."
        return new