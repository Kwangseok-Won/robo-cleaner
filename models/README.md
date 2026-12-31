# 로봇 모델

로봇 하나에 폴더 하나를 둡니다. 그 로봇의 메시와 라이선스도 같은 폴더에 둡니다(10일차 교안 10쪽).

| 폴더 | 로봇 | 출처 |
| --- | --- | --- |
| [robotstudio_so101/](robotstudio_so101/README.md) | SO-101 | [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/79a68d43c43bf2a2b281495be4c0fe7759506db2/robotstudio_so101)의 커밋 `79a68d4`에 있는 파일 26개 가운데 배포 패키지에 든 24개를 고치지 않고 뒀습니다. 그림 `so101.png`와 쓰지 않는 메시 하나는 없습니다.<br />[Apache License 2.0](robotstudio_so101/LICENSE)입니다 |

- [correction/](correction/README.md)에는 로봇이 아니라 시뮬레이션에서 배운 보정의 가중치가 있습니다.
- 로봇만 보려면 아래 명령을 실행합니다.

  ```bash
  uv run --locked python -m mujoco.viewer --mjcf=models/robotstudio_so101/scene.xml
  ```

- [단색 상자](../scenes/pick_place.xml)와 [기구·카메라 검사용 Scene v0](../scenes/desk_v0.xml) 모두 [`io/sim.py`](../src/robo_cleaner/io/sim.py)로 로봇을 붙입니다.
- 모델을 새 버전으로 바꿀 때는 폴더를 통째로 바꾸고 위의 표와 [Scene 검사](../scripts/check_scene.py)의 `ARM_DIGEST`를 고칩니다. 새 값은 검사의 FAIL 줄에 나옵니다. 그 뒤 `scripts/`의 검사를 모두 다시 실행합니다.
- 직접 만든 모델은 새 폴더에 XML, `assets/`, README와 라이선스를 함께 둡니다.
