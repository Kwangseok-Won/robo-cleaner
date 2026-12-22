# 로봇 모델을 두는 곳

로봇 하나에 폴더 하나를 둡니다(10일차 교안 10쪽). 지금은 비어 있습니다.

SO-101은 저장소에 넣지 않고 내려받습니다.

```bash
uv run --locked python scripts/fetch_model.py
```

- 이 명령은 모델을 `.menagerie/models/robotstudio_so101/`에 준비합니다. [Scene](../scenes/desk_v0.xml)도 그 경로에서 읽습니다.
- [Docker](../docker/README.md)는 이미지에 받아 둔 모델을 `.menagerie/`에 연결합니다. 그래서 모델을 이 폴더로 옮기지 않았습니다.

직접 만들거나 고친 모델이 생기면 `models/<로봇>/`에 XML, `assets/`, README와 라이선스를 함께 둡니다.
