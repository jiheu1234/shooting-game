#!/bin/zsh
set -eu

# 자동 캐시 파일 생성 방지
export PYTHONDONTWRITEBYTECODE=1

# 게임 폴더로 이동
cd "$(dirname "$0")"
# Python 설치 확인
if ! command -v python3 >/dev/null 2>&1; then
  echo 'Python 3.10 이상을 설치한 뒤 다시 실행해 주세요.'
  read '?Enter를 누르면 닫습니다. '
  exit 1
fi
# 전용 실행 환경 준비
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
# Pygame 설치 확인
if ! .venv/bin/python -c 'import pygame' >/dev/null 2>&1; then
  .venv/bin/python -m pip install -r requirements.txt
fi
# 게임 시작
.venv/bin/python main.py