# OFFSET

Python과 Pygame으로 만든 4키 리듬게임입니다.

## 실행

Python 3.12 환경에서 다음 명령을 실행하세요.

```powershell
python -m pip install -r requirements.txt
python main.py
```

게임에는 `assets/songs`의 4키 채보와 음원, 배경 이미지가 필요합니다. 개인 설정과 플레이 기록은 로컬 JSON 파일에 저장되며 Git에는 포함되지 않습니다.

## 프로젝트 구성

- `main.py`: 실행 진입점
- `src/`: 게임 로직과 화면 렌더링
- `assets/songs/`: 곡 목록, 채보, 음원, 배경 이미지
- `assets/ui/`: UI 이미지
- `scripts/`: 곡 가져오기와 유지보수 도구

이 저장소는 소스 수정을 위한 프로젝트입니다. 실행 파일과 빌드 중간 파일은 포함하지 않습니다.
