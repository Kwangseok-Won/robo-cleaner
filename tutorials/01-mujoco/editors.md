# VS Code에서 MJCF 구문 강조와 자동완성 켜기

[1장](README.md) · [MJCF 작성 실습](mjcf.md) · [태그와 속성](reference.md) · [URDF 변환](urdf.md)

[pendulum.xml](pendulum.xml)을 열고 `<joint>`에 어떤 속성을 쓸 수 있는지 편집기에서 찾아봅니다. **XML 모드**가 태그와 속성을 색으로 구분하고, **XSD**가 해당 위치에서 허용되는 태그·속성 목록을 제공합니다.

## 1. 편집기와 확장 준비

1. 저장소 폴더를 VS Code로 엽니다. WSL 2를 사용한다면 Windows의 VS Code에 [WSL](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-wsl)을 설치하고 Ubuntu 터미널에서 저장소 루트로 이동해 `code .`을 실행하세요. 왼쪽 아래에 `WSL: Ubuntu`처럼 배포판 이름이 표시됩니다.
2. `Ctrl+Shift+X`에서 `@id:redhat.vscode-xml`을 찾아 [XML by Red Hat](https://marketplace.visualstudio.com/items?itemName=redhat.vscode-xml)을 설치하세요. WSL 창에서 설치 위치를 묻는다면 해당 배포판을 선택하세요.
3. `pendulum.xml`을 열어 오른쪽 아래 언어 모드가 **XML**인지 확인하세요. 일반 텍스트로 표시되면 언어 모드를 클릭해 XML을 선택하세요.

선택 사항으로 [Robot Preview: URDF, Xacro & MJCF](https://marketplace.visualstudio.com/items?itemName=chenyuting3077.robot-preview-urdf-mjcf)를 설치하면 모델을 3D로 볼 수 있습니다. 이 확장은 URDF 요소와 속성의 자동완성도 지원합니다. MJCF 자동완성은 다음 단계에서 설정하세요.

## 2. MJCF 스키마 연결

저장소 루트를 열면 [작업 영역 설정](../../.vscode/settings.json) 이 적용됩니다. XML 확장을 설치했다면 [진자](pendulum.xml) 와 [책상 Scene](../../scenes/desk_v0.xml) 에서 바로 자동완성을 확인하세요.

| 설정 | 적용 대상 | 역할 |
| --- | --- | --- |
| `files.associations` | `*.mjcf`, `*.urdf` | XML 모드로 엽니다. |
| `xml.fileAssociations` | `pendulum.xml`, `desk_v0.xml` | [MuJoCo의 `main` 브랜치에 있는 XSD](https://raw.githubusercontent.com/google-deepmind/mujoco/main/src/xml/generated/mjcf.xsd) 로 태그와 속성을 제안하고 검사합니다. |

편집기가 참조하는 XSD는 `main` 브랜치가 갱신되면 달라질 수 있습니다. 이 장의 실습에는 [루트의 잠금 파일](../../uv.lock) 에 지정한 MuJoCo 4.1.0을 씁니다. 편집기가 제안한 속성을 설치된 버전에서도 쓸 수 있는지는 아래 3절의 명령으로 확인하세요.

새 MJCF 파일을 만들었다면 `Ctrl+Shift+P`에서 `Preferences: Open Workspace Settings (JSON)`을 실행하세요. `xml.fileAssociations` 배열에 새 항목을 추가하고 `pattern`에 파일명을 적습니다. 예를 들어 `arm.xml`을 연결하려면 마지막 항목 뒤에 쉼표를 찍고 아래 내용을 넣습니다.

```json
{
  "pattern": "arm.xml",
  "systemId": "https://raw.githubusercontent.com/google-deepmind/mujoco/main/src/xml/generated/mjcf.xsd"
}
```

`*.xml` 전체에 MJCF 스키마를 연결하면 ROS의 `package.xml`에도 잘못된 경고가 생깁니다. URDF는 XML 모드로 열고 MJCF 스키마는 연결하지 않습니다.

**오프라인에서 실습하려면** 위 링크에서 XSD를 미리 받아 XML 확장이 실행되는 컴퓨터에 저장하세요. 예를 들어 WSL의 `/home/me/schemas/mjcf.xsd`에 두었다면 각 항목의 `systemId`를 `file:///home/me/schemas/mjcf.xsd`로 바꿉니다. 이 방법은 외부 스키마 다운로드가 차단된 경우에도 쓸 수 있습니다.

## 3. 직접 확인하기

1. `pendulum.xml`을 엽니다. `<joint name="pivot" ... />`의 `/>` 직전에 공백과 `arm`을 입력하고 `Ctrl+Space`를 누르세요. 후보에서 `armature`를 찾아봅니다.
2. 입력을 취소하고 `damping`을 잠시 `dampng`으로 바꿔 보세요. `Ctrl+Shift+M`으로 문제 패널에서 허용되지 않는 속성이라는 진단을 확인한 뒤 원래대로 되돌립니다.
3. 자동완성이 안 되면 XML 모드, 확장이 실행되는 위치, XSD 경로를 확인하세요. 확장을 설치할 수 없어도 아래 명령으로 모델을 검사할 수 있습니다.

```sh
uv run --locked python -c "import mujoco as m; model = m.MjModel.from_xml_path('tutorials/01-mujoco/pendulum.xml'); print(model.nq, model.nv, model.nu, model.nsensor)"
```

출력 `1 1 1 1`은 위치 좌표, 속도 좌표, 구동기, 센서가 각각 하나라는 뜻입니다. 모터의 `joint="pivot"`을 `joint="pivto"`로 잘못 적으면 XSD 검사를 통과해도 MuJoCo가 `unknown transmission target` 오류를 냅니다. **저장한 파일을 MuJoCo로 컴파일**해 참조 이름과 모델 구성을 확인하세요.

참고 · [Red Hat의 XSD 연결 설정](https://github.com/redhat-developer/vscode-xml/blob/main/docs/Validation.md#xml-file-association-with-xsd) · [VS Code의 WSL 사용법](https://code.visualstudio.com/docs/remote/wsl)
