# 한국어 커밋과 변경 이력

[Commitizen](https://github.com/commitizen/cz-cli)으로 커밋 제목을 작성하고 [commitlint](https://github.com/conventional-changelog/commitlint#tools)로 형식을 검사합니다. [conventional-changelog](https://github.com/conventional-changelog/conventional-changelog)로 변경 이력 초안을 만듭니다.
기존 `git commit`도 그대로 쓸 수 있습니다. 로봇 실행과 Docker 빌드에는 Node.js가 필요 없습니다.

## 한 번 준비하기

CI는 [.node-version](../../.node-version)에 적은 Node.js 24.22.3을 사용합니다. 로컬에서는 [지원하는 Node.js 버전](package.json)과 npm을 준비하고 저장소 맨 위에서 실행합니다.

```bash
npm ci --prefix tools/changes --ignore-scripts
```

개발 도구를 이 폴더에만 설치합니다. Git 훅과 전역 설정은 그대로 둡니다.

## 커밋하기

먼저 원하는 파일만 `git add`로 선택합니다. 아래 명령에서 답변을 마치면 실제 커밋이 만들어집니다.

```bash
git diff --cached --stat
npm --prefix tools/changes run commit
```

예를 들어 유형은 `fix`, 범위는 `bins`, 설명은 `수납장에 남은 자리가 없으면 이전 안착 사진을 숨김`으로 씁니다.
범위는 생략할 수 있습니다. `Scene`과 `MuJoCo`의 첫 글자는 그대로 둡니다.

| 커밋 제목 예시 | 변경 이력 분류 |
| --- | --- |
| `feat(camera): Scene 촬영 시각을 저장함` | 기능 추가 |
| `fix(bins): 수납장에 남은 자리가 없으면 이전 안착 사진을 숨김` | 오류 수정 |
| `docs: 카메라 배치도에 높이를 표시함` | 문서 |
| `수납장 배치도를 추가함` | 기타 변경 · 기존 이력만 보존 |

## 커밋 메시지 검사하기

[PR 검사](../../.github/workflows/commitlint.yml)는 변경한 파일과 관계없이 [대상 브랜치에 없는 PR 커밋](https://commitlint.js.org/guides/ci-setup.html#github-actions)을 검사합니다. 대상 브랜치의 기존 제목은 바꾸지 않습니다. 로컬 검사는 선택 사항입니다.

아래 첫 명령은 마지막 커밋을, 둘째 명령은 `main`으로 보낼 커밋들을 검사합니다. 다른 브랜치에 보내는 PR은 `origin/main`을 해당 원격 브랜치로 바꿉니다.

```bash
npm --prefix tools/changes run commitlint -- --last --verbose
npm --prefix tools/changes run commitlint -- --from origin/main --to HEAD --verbose
```

커밋을 만들기 전에 제목만 확인할 수도 있습니다.

```bash
printf '%s\n' 'feat(ros): ROS 2 판정 요청을 기록함' | npm --prefix tools/changes run commitlint -- --verbose
```

[검사 규칙](commitlint.config.mjs)은 `@commitlint/config-conventional`을 따릅니다. 제목은 `유형(범위): 설명` 또는 `유형: 설명`으로 100자 이내로 씁니다. `robot:`처럼 등록되지 않은 유형, 유형 누락, 빈 설명은 오류입니다. 설명의 영문 대소문자 규칙만 꺼서 `Scene`, `MuJoCo`, `ROS 2` 표기를 유지합니다. 한국어로 간결하게 썼는지는 검토자가 확인합니다.

## 변경 이력 확인하기

```bash
npm --prefix tools/changes run --silent changelog
```

현재 커밋에서 도달할 수 있는 `docker-lyrical-v숫자` 태그 중 번호가 가장 큰 태그 이후를 보여 줍니다.
태그가 없으면 `git fetch origin --tags`로 받거나 직접 시작 커밋을 지정합니다.

```bash
npm --prefix tools/changes run --silent changelog -- docker-lyrical-v2 docker-lyrical-v3
```

첫 지점을 제외하고 둘째 지점까지 읽습니다. 끝을 생략하면 `HEAD`입니다.
위 예에서는 빈 수납장 실험과 Docker 배포를 다룬 두 커밋이 ‘기타 변경’에 나옵니다.

- 병합 커밋을 제외하고 각 변경의 제목과 짧은 커밋 ID를 표시합니다. `feat(api)!`처럼 느낌표가 있거나 본문에 `BREAKING CHANGE:`가 있으면 ‘호환성 변경’으로 묶습니다.
- 초안은 화면에만 출력합니다. 원래 PR과 대조한 뒤 사람이 읽을 변경점과 테스트 결과를 릴리스 설명에 옮깁니다.
- 이 과정에서 파일, 문서 버전, Python 버전, Docker 태그를 바꾸거나 배포하지 않습니다.
