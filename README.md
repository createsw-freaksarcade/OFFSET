# STEL NOTE

Python과 Pygame으로 만든 스텔라이브 팬게임 4키 리듬게임입니다.

현재 버전과 변경 내역은 [CHANGELOG.md](CHANGELOG.md)에서 확인할 수 있습니다.

## 업데이트 기록

업데이트를 마무리할 때 아래 명령으로 버전과 로그를 같이 갱신합니다.

```powershell
python scripts/new_update.py 0.1.1 --added "곡 3개 추가" --adjusted "판정 조정"
```

버전은 `주.부.수` 형식입니다. 로그는 `추가`, `삭제`, `기능 변경`, `조정`, `수정`으로 분류되며 GitHub와 인게임 업데이트 화면에 함께 표시됩니다.

## 실행

Python 3.12 환경에서 다음 명령을 실행하세요.

```powershell
python -m pip install -r requirements.txt
python main.py
```

게임에는 `assets/songs`의 4키 채보와 음원, 배경 이미지가 필요합니다. 개인 설정과 플레이 기록은 로컬 JSON 파일에 저장되며 Git에는 포함되지 않습니다.

## 테스트와 랭킹

`python main.py`는 테스트 모드로 실행됩니다. 테스트 기록은 별도 폴더에 저장되고 온라인 랭킹이나 공개 곡 목록을 변경하지 않습니다. EXE로 실행하면 온라인 랭킹이 적용됩니다.

## 프로젝트 구성

- `main.py`: 실행 진입점
- `src/`: 게임 로직과 화면 렌더링
- `assets/songs/`: 곡 목록, 채보, 음원, 배경 이미지
- `assets/ui/`: UI 이미지
- `scripts/`: 곡 가져오기와 유지보수 도구

이 저장소는 소스 수정을 위한 프로젝트입니다. 실행 파일과 빌드 중간 파일은 포함하지 않습니다.
