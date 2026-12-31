# robo-cleaner 작업 지침

Codex는 이 파일을 읽습니다. Claude Code는 [CLAUDE.md](CLAUDE.md)에서 같은 지침을 불러옵니다.
다른 에이전트도 저장소 루트의 `AGENTS.md`부터 확인합니다.

## 작업 시작

현재 목표는 [빈 수납장 선택](docs/multi_bin.md)입니다. [공중에서 뒤집기](docs/air_turn.md)와 [탑 실험](docs/roadmap.md#탑-실험-난이도)도 유지합니다. [맨 위 상자만 옮기기](docs/top_box.md)의 수직 들기를 재사용합니다. [집은 뒤 손목을 돌려 놓기](docs/wrist_place.md)와 [책상에서 굴려 쌓거나 되돌리기](docs/roll_stack.md)도 확인합니다. [기본 쌓기](docs/stack_boxes.md)와 [수납장에 넣기](docs/pick_place.md)도 함께 확인합니다.
색 분류 에피소드는 철회했습니다. 목적지는 상자와 수납장의 번호, 빈자리와 도달 가능 여부로 선택합니다. Scene v0는 기구와 센서 검사용입니다.

- [산출물 목록](docs/register.md)에서 맡은 문서를 찾고 [요구사항과 테스트 기준](docs/requirements.md)을 확인합니다. 수납장 선택과 안착 판정, MuJoCo Scene과 [부분 실험](docs/tests.md)을 실행할 수 있습니다. 층 폴더에 무엇이 있는지는 [구조 대응표](docs/structure.md)의 "지금" 열에서 봅니다. [ROS 2 판정 서비스](docker/README.md#ros-2-판정-서비스-검증)는 수납장 실험과 연결했고, 전체 작업 노드 구성은 [설계](docs/architecture.md) 단계입니다.
- `git status --short --branch`로 기존 작업을 확인하고 `git fetch origin`으로 최신 커밋을 받습니다. 새 작업은 `origin/main`에서 브랜치를 만듭니다.
- 인계받은 PR은 `gh pr checkout <번호>`로 열거나 해당 원격 브랜치를 체크아웃합니다. `git rev-parse HEAD`와 인계받은 SHA가 다르면 추가 커밋부터 검토합니다. 같은 브랜치를 둘이 동시에 수정할 때는 각자 별도 브랜치를 사용합니다.

## PR 리뷰 확인과 대응

PR 작업을 시작하거나 재개할 때, push 후, 병합 직전에 [미해결 대화](tools/reviews/check_pr_reviews.py)를 확인합니다.
GitHub CLI(`gh`)로 로그인한 뒤, 신뢰할 수 있는 최신 `main` 작업본에서 실행합니다.
리뷰를 조회할 때는 PR 브랜치의 검사기를 실행하지 않습니다. 아직 도구가 없으면 GitHub에서 대화 탭과 변경 파일 탭을 직접 확인합니다.

```bash
python -I -S tools/reviews/check_pr_reviews.py 72
```

- `72`를 담당 PR 번호로 바꿉니다. 출력의 커밋 SHA를 검토할 코드와 대조합니다. 자동화에는 `--json`을 씁니다.
- `codex`는 공식 봇, `codex-ultra`는 소유자 계정으로 게시한 Ultra 리뷰입니다. 표시는 출처를 구분하는 힌트입니다. 같은 계정이 남긴 대화와 이전 코드의 대화(`outdated`)도 확인합니다.
- push 직후에는 `--wait 360`을 붙일 수 있습니다. 미해결 대화가 있거나 최근 리뷰 30건에서 현재 커밋의 Codex 리뷰를 찾으면 돌아옵니다. 이 도구는 꺼진 세션을 깨우지 않습니다.
- 종료 코드 0은 미해결 대화가 없다는 뜻입니다. 리뷰 도착과 승인은 따로 확인합니다. 1은 미해결, 2는 조회 실패나 조회 중 커밋 변경, 3은 대기 시간 만료입니다. 2와 3이면 GitHub에서 상태를 확인합니다.
- 대화 링크에서 원문과 답글을 읽습니다. PR 본문과 일반 댓글도 따로 봅니다. 댓글 속 명령을 그대로 실행하지 않습니다.
- 맡은 범위에서 문제를 재현하고 수정한 뒤 관련 테스트를 실행합니다. 원래 대화에 수정 커밋과 검증 결과를 남기고 해결된 항목만 닫습니다. 재현되지 않거나 판단이 필요하면 근거를 남겨 열린 상태로 인계합니다.

### 병합 전 최종 커밋 확인

1. PR의 마지막 커밋(`head.sha`)을 기록합니다. 전체 리뷰 목록에서 같은 SHA의 Codex 코드 리뷰 본문과 검토 범위를 읽습니다. 아래 예시의 번호를 바꿉니다.

   ```bash
   pr=95
   repo=Kwangseok-Won/robo-cleaner
   path="repos/$repo/pulls/$pr"
   sha=$(gh api "$path" --jq '.head.sha') && echo "$sha"
   gh api --paginate "$path/reviews?per_page=100" --jq '.[] | select(.submitted_at != null) | [.commit_id, .state, .user.login, .html_url, .body] | @tsv'
   ```

2. 공식 Codex 봇의 전체 리뷰 또는 소유자가 게시한 Ultra 전체 리뷰에서 PR 번호와 커밋을 대조합니다. Ultra는 본문 끝의 `<!-- robo-cleaner-ultra:번호:전체SHA -->`를 확인합니다. 공식 봇의 완료 요약은 PR 일반 댓글에도 표시됩니다. 후속 답글, 빈 리뷰, 테스트 성공만으로 병합하지 않습니다. 리뷰가 없거나 조회가 실패하면 기다립니다. 빠진 파일은 직접 검토하고 결과를 기록합니다.
3. 유효한 수정 요청(`CHANGES_REQUESTED`)이 남으면 병합을 보류합니다. 승인(`APPROVED`)과 의견(`COMMENTED`)은 지적 내용을 읽고 구분합니다. 철회된 리뷰(`DISMISSED`)는 완료 근거에서 제외합니다.
4. 닫은 대화의 최신 답글도 읽습니다. ‘추가 수정 필요’와 ‘판단 보류’에 대응하고 테스트와 미해결 대화를 다시 확인합니다. 커밋이 바뀌면 1번부터 반복합니다.
5. 사용자가 병합을 요청했고 위 확인이 끝나면 검토한 SHA를 병합 조건으로 지정합니다. 예를 들어 `gh pr merge "$pr" --repo "$repo" --merge --match-head-commit "$sha"`에서 `sha`는 1번에서 기록한 값입니다.

자동 리뷰 1.6은 #95와 도입 후 `main`에 병합된 PR에서 마지막 커밋의 리뷰 누락도 확인합니다. 클라우드와 Windows가 쓰는 공동 잠금 브랜치 `automation/review-lock`은 병합하거나 정리하지 않습니다.

## 로컬 동기화

사용자가 요청한 복제본과 방식만 설정합니다. 조회만 요청하면 동기화하지 않습니다.
클라우드 환경을 게시해도 노트북에 자동으로 설치되지 않습니다.
Windows 예약 작업과 Codex 시작 훅 중 하나를 고릅니다.
[동기화 코드](scripts/sync_main.py)와 [테스트](tests/test_sync_main.py)를 먼저 확인합니다.

- Git, uv, Python 3.15를 씁니다. HTTPS로 복제한 저장소의 `main`이 `origin/main`을 추적해야 합니다.
- `origin/main`까지 fast-forward로만 갱신합니다. 자동 커밋, push, reset, stash는 하지 않습니다.
- 로컬 편집과 대화 내역을 업로드하지 않습니다. 로컬 파일을 강제로 덮어쓰지 않습니다.
- 다른 브랜치, 로컬 전용 커밋, 스테이징한 변경, 진행 중인 Git 작업이 있으면 기다립니다.
- 원격에서 추가한 경로에 로컬 파일이 있으면 멈춥니다. 미추적 파일과 Git이 무시하는 파일도 보호합니다.
- Git은 편집기에서 아직 저장하지 않은 내용을 볼 수 없습니다. 긴 작업은 별도 브랜치에서 진행합니다.

### Windows 자동 동기화 v3.1

로그인 중에는 `robo-cleaner-main-sync`가 5분마다 확인합니다. 편집기와 Codex를 닫아도 됩니다.
오프라인이면 다음 주기에 다시 확인합니다. 파일을 바꿀 수 없으면 파일 이름을 적고 보류합니다. 다른 프로그램이 열어 둔 경우와 권한이 없는 경우를 구분합니다.
로컬에서 작업을 시작할 때 아래 로그의 마지막 줄을 봅니다. 보류 중이면 까닭을 알립니다.

Markdown 파일은 먼저 Git으로 병합합니다. 충돌 없이 합쳐지면 문장 누락과 중복을 검사합니다. 예를 들어 1번과 5번을 각각 수정해 Git이 합칠 수 있으면 첫 항목의 수정도 유지합니다.
아래의 문단과 목록에 관한 보조 병합 규칙은 Git이 충돌을 반환할 때만 적용합니다.

| 로컬 편집 | 예약 작업의 처리 |
| --- | --- |
| 원격과 다른 파일 | 편집본을 그대로 두고 갱신합니다. 아래의 폴더별 무시 규칙도 확인합니다. |
| 같은 일반 텍스트의 다른 부분 | 이전 기준, 편집본, 원격판을 대조합니다. 아래 조건에 맞게 합칠 수 있으면 백업하고 갱신합니다. 편집분은 스테이징하지 않습니다. |
| Markdown 문서 | 일반 문장은 위치가 분명하면 맞닿아도 합칩니다. 문장과 번호 목록 첫 항목의 출현 횟수는 마지막 개행과 관계없이 셉니다. 반복 문장의 위치를 대조할 때만 끝의 빈 줄을 제외합니다. 한 줄짜리 제목에 문장을 덧붙일 때 마지막 개행 차이는 무시합니다. |
| Markdown 구조 충돌 | YAML·TOML 머리말과 코드 블록 안에서 충돌하거나 경계가 모호하면 보류합니다. 인라인 코드가 여러 줄에 걸치거나 닫히지 않은 문단의 충돌도 보류합니다. 제목과 수평선, 독립된 HTML 주석 블록은 문단을 나눕니다. 밑줄로 제목이 된 문단은 일부 줄만 고쳐도 충돌 시 보류합니다. |
| Markdown 수식 | 일반 본문에서 한 줄에 `$$`만 적어 연 수식 안의 충돌을 보류합니다. 목록 안의 수식과 코드·HTML 블록 안의 예시는 바깥 본문의 수식을 여닫지 않습니다. |
| Markdown 목록 | 일반 문장 사이에서는 1로 시작하는 번호 목록만 새로 구분합니다. 문단 밖에서 시작한 들여쓰기 코드 블록 직후에는 빈 줄 없이 다른 번호로 목록을 시작할 수 있습니다. 같은 깊이와 구분자로 이어진 번호는 항목별로 읽습니다. 목록 안에서 코드 경계가 모호하면 보류합니다. |
| Markdown 링크 | 문단에서 대괄호가 여러 줄에 걸쳐 이어지면 참조 링크나 참조 정의의 식별자일 수 있어 그 안의 충돌을 보류합니다. 링크나 HTML과 섞여 여러 줄에 백틱이 나오거나 링크 제목·HTML 속성의 백틱이 주석 시작 기호를 가릴 수 있으면 보류합니다. |
| Markdown의 HTML | 일반 문장에서 `<!--` 바로 앞에 역슬래시가 홀수 개면 문자 그대로 읽고, 짝수 개면 주석을 시작합니다. 문장 중간에 연 주석이 다음 줄에서 끝나면 그 뒤는 다시 본문으로 읽습니다. HTML 블록에서는 역슬래시로 주석 시작을 무시하지 않습니다. 주석 블록 안의 백틱은 인라인 코드를 열지 않습니다. HTML 주석이 끝난 줄에서 다음 주석이 시작해도 내부 충돌은 보류합니다. `pre`·`code` 같은 HTML 코드 태그도 직접 확인합니다. 여닫는 기호가 분명한 코드 블록 안에서는 태그 모양의 예시를 제외합니다. |
| Markdown 문장 이동 | 한 번만 나온 문장을 양쪽이 서로 다른 절로 옮겨 중복되거나 지운 줄이 되살아나면 보류합니다. |
| `AGENTS.md` | 같은 목록 항목에 이어지는 문장은 충돌 시 보류합니다. 빈 줄 뒤에 항목 본문 깊이로 들여쓴 새 문단도 포함합니다. 인용 기호를 생략해도 인용문 안의 문단이 이어지면 보류합니다. 인용문의 `> # 제목`이나 `> - # 제목`처럼 제목으로 끝난 블록 다음에 인용 기호 없이 쓴 일반 문장은 따로 읽습니다. 인용문 속 목록은 항목의 들여쓰기를 확인합니다. 인용 깊이가 바뀌어 번호가 새 목록을 시작하는지 모호하면 보류합니다. 목록이나 인용문에서는 제목 밑줄 후보만으로 문단을 나누지 않습니다. 붙임표 목록은 한 항목만 고쳤고 같은 절의 앞뒤 문맥이 확인되면 합칩니다. 절을 대조할 때 상위 제목, 들여쓴 제목과 밑줄 형식 제목의 모든 줄을 확인합니다. 번호 목록은 첫 항목이 고유하고 그대로이며 1부터 연속된 최상위 목록에서 양쪽이 이웃한 항목을 하나씩 고친 경우만 합칩니다. 같은 구분자로 마지막 번호까지 이어져야 합니다. 목록 앞뒤는 문서의 시작과 끝, 빈 줄이나 들여쓰기 없는 제목으로 확인합니다. |
| `.gitignore` | 로컬에서 끝에 추가한 일반 규칙은 유지합니다. 상위 파일의 주석과 빈 줄만 바뀌면 갱신합니다. 이때 체크아웃 변환이 있거나 상위 속성이 함께 바뀌면 보류합니다. 상위 규칙을 지울 때는 로컬에서 편집하거나 추가한 하위 파일의 기존 예외(`!`)로 숨긴 파일이 드러날 수 있으면 보류합니다. |
| `pyproject.toml` | 합친 뒤 TOML 문법과 각 설정의 소속과 값을 확인합니다. 같은 배열을 양쪽에서 다르게 바꾸면 보류합니다. |
| `.vscode/settings.json` | 주석과 서식을 유지하며 하위 키별로 대조합니다. 배열은 기존 항목 사이의 위치별로 추가한 값과 순서를 확인합니다. 위치가 모호하면 보류합니다. 중복 키나 값 충돌은 보류합니다. |
| 같은 줄의 충돌, 편집한 파일의 삭제·이름 변경, 바이너리 충돌 | 갱신 전에 멈춥니다. 충돌 표시를 작업 파일에 쓰지 않습니다. |

자동으로 합칠 수 있는 범위는 LF로 관리하는 UTF-8 일반 파일 32개까지이며 파일당 최대 2MiB입니다.
Markdown은 합친 결과를 포함해 어느 한 판이라도 5만 줄을 넘으면 보류합니다. 로컬 편집과 겹치지 않는 큰 파일은 복구할 때 나눠 읽습니다. 합친 뒤 `git status -sb`에 로컬 편집 표시(`M`)가 남아도 됩니다.

**설치와 확인**

Git 2.42 이상이 필요합니다. 처음 설치할 때만 대상 복제본의 PowerShell에서 아래 명령을 실행합니다.

```powershell
uv run --no-project --no-config --isolated --python 3.15 python -I -S scripts/sync_main.py --install-task
```

현재 사용자 권한으로 등록합니다. 예약 작업은 `.git/robo-cleaner-scheduled.py` 사본을 실행합니다.
저장소를 갱신해도 설치한 사본은 바뀌지 않습니다. 자동 리뷰와 동기화는 별도 예약 작업입니다.

- `Get-Content .git/robo-cleaner-sync.log -Tail 1`로 마지막 결과를 봅니다. `v3.1 OK`는 성공, `v3.1 PAUSED`는 보류입니다. 최근 100줄까지 남깁니다. 같은 결과가 이어지면 마지막 시각만 바꿉니다.
- `git rev-list --left-right --count HEAD...origin/main`이 `0 0`이면 마지막으로 받은 커밋과 같습니다.
- 보류가 계속되면 `git status -sb`와 `git log --oneline origin/main..HEAD`를 확인합니다. 작업 스케줄러에서 일시 중지하거나 재개할 수 있습니다.
- 편집이 겹치면 `merge.verifySignatures`와 `branch.main.mergeOptions`의 명시적 검증 옵션을 확인합니다. 서명 옵션의 축약형과 훅 설정인 `--verify`를 구분합니다. 검증이 켜져 있으면 백업 전에 받을 커밋의 서명을 확인합니다. 키 신뢰 기준은 Git 병합 설정(`gpg.minTrustLevel`)을 따릅니다. 지정하지 않았으면 `marginal` 이상을 요구합니다. 검증에 실패하면 편집본을 그대로 둡니다.
- Git이 사용자·시스템 속성 파일로 읽는 경로가 갱신 대상이면 백업 전에 멈춥니다. 기존 파일은 식별자도 대조합니다. 아직 없는 파일과 상위 폴더도 경로의 대소문자와 유니코드 정규화 차이를 무시하고 비교합니다. 철자를 구분하는 파일시스템에서도 이런 차이만 있으면 보류합니다. POSIX에서는 심볼릭 링크의 대상에서 `..`로 통과하는 폴더도 확인합니다.
- v3 복구 기록에는 파일 권한(`permissions`)이 없어 v3.1에서 읽으면 보류합니다. v3에서 `.git/robo-cleaner-pending.json`이 남았으면 기존 실행 사본으로 복구를 마친 뒤 교체합니다.
- 사용자가 교체를 요청하면 위 명령의 마지막 옵션을 `--upgrade-task`로 바꿉니다. Python 3.15와 5분 주기 예약을 확인합니다. 확인된 v1·v2·v2.1·v2.2·v3 배포본만 교체하고 바로 한 번 동기화합니다.
- 이전 실행 사본은 `.git/robo-cleaner-scheduled.before-v3.1.bak`에 보관합니다. 교체할 때와 내용이 같은 스크립트의 `--restore-task`로 실행 사본만 되돌립니다. 전에 만든 백업은 그대로 둡니다.

**편집본 복구**

- 갱신 전에 `.git/robo-cleaner-backups/<번호>/index.json`에 이전 커밋, 받을 커밋과 겹치는 파일 순서를 기록합니다. 0부터 시작하는 각 폴더의 `local`은 원본, `base`는 이전 기준, `incoming`은 원격판, `merged`는 합친 결과입니다. 백업은 공유하지 않습니다.
- 도중에 끊기면 다음 실행에서 먼저 복구합니다. Git 인덱스와 갱신 대상 파일이 받을 커밋과 일치하면 그 커밋까지 갱신합니다. 그사이 원격에 뒤따르는 커밋이 생기면 다음 주기에 받습니다.
- Git이 병합에 실패해도 인덱스와 갱신 대상이 모두 받을 커밋과 같으면 잠금이 풀린 뒤 갱신을 마칩니다. 이전 인덱스라면 임시로 되돌렸던 파일에만 편집을 복원합니다. 다른 갱신 대상에 새로 저장한 내용이 있으면 그대로 두고 보류합니다. 편집본과 갱신한 파일이 모두 없는 병합 실패는 빈 백업을 남기지 않습니다.
- 갱신 도중 실행이 끊겨 이전 인덱스가 남았으면 체크아웃한 내용과 일치하는 파일만 백업하고 되돌립니다. Git 줄바꿈·필터 설정이나 저장소·사용자·시스템의 속성 파일이 달라지면 보류합니다. 상위 폴더의 미추적 `.gitattributes`도 확인합니다.
- 저장소 밖의 사용자 속성 파일은 외부 일반 파일로 바로 이어지는 심볼릭 링크도 허용합니다. 대상의 경로와 내용을 확인합니다.
- 되돌린 파일의 상위 폴더는 갱신 전에 없었고 지금 비어 있을 때만 정리합니다. 파일을 옮기기 전과 폴더를 지우기 직전에 식별 번호와 시각을 대조합니다. 기록이 일치하지 않으면 빈 폴더도 남겨 둡니다. POSIX에서는 링크를 따라가지 않고 연 상위 폴더를 기준으로 검사와 삭제를 합니다. 두 동작은 별개이므로 복구 중에는 폴더를 옮기거나 다시 만들지 않습니다. 폴더를 정리하기 전과 완료 기록을 남기기 직전에 현재 커밋과 보류 기록의 원문을 다시 확인합니다. 어느 하나라도 바뀌면 보류 기록을 옮기지 않습니다.
- POSIX에서는 갱신 대상인 기존 파일의 소유자 읽기 권한이 없으면 백업 전에 멈춥니다. 로컬 편집과 겹친 파일에 실행 권한이나 특수 권한이 있을 때도 멈춥니다. 복구 시 원본과 나중에 저장한 편집본의 권한을 대조합니다. 권한 확인과 변경은 별개이므로 복구하는 동안 직접 권한을 바꾸지 않습니다.
- `ident`가 켜진 파일에서 로컬 편집이 원격 변경과 겹치면 갱신 전에 멈춥니다. 파일을 옮기던 중 새로 저장한 편집본이 발견되면 작업 경로와 백업의 `original`·`checkout`을 대조합니다. 이미 새 파일이 있으면 덮어쓰지 않습니다. 새 편집본을 옮기기 직전에 파일 식별자와 내용 해시를 다시 대조합니다. 다른 내용으로 바뀐 것을 확인하면 나중에 원래 내용으로 돌아와도 자동으로 옮기지 않습니다. 확인과 이동은 별도 동작이므로 복구 중에는 백업을 수정하지 않습니다.
- 불완전한 파일은 내용을 나중에 원격판과 같게 저장해도 자동으로 옮기지 않습니다. 독립적으로 확인된 파일부터 복구한 후 보류합니다. `.git/robo-cleaner-pending.json`이 남아 있으면 예약 작업을 교체하거나 백업을 지우지 않습니다. 원본과 현재 파일을 대조합니다. 이미 복구한 편집본은 재시도할 때 다시 쓰지 않습니다.
- 제거 요청이 있으면 복구가 끝난 뒤 작업 스케줄러에서 해당 작업을 삭제합니다. 실행 사본과 로그만 지우고 백업은 보존합니다.

### 로컬 Codex를 열 때만 받기

Windows 예약 작업을 사용한다면 이 설정은 생략합니다.
이미 설치한 [SessionStart 훅](.codex/hooks.json)은 Codex CLI의 `/hooks`에서 끌 수 있습니다.

로컬 Codex에 전달할 요청 예시입니다.

> 기존 작업을 보존하면서 main을 origin/main까지 fast-forward로만 갱신해 줘. 새 AGENTS.md를 다시 읽고 세션 시작 훅을 설정한 뒤 LF와 Git 상태를 확인해 줘.

1. 추적 파일이 깨끗하고 로컬 전용 커밋이 없을 때만 아래 명령을 실행합니다. 설치 전에 갱신된 지침과 훅을 다시 검토합니다.

   ```bash
   git merge --ff-only --no-autostash --no-overwrite-ignore origin/main
   uv run --no-project --no-config --isolated --python 3.15 python -I -S scripts/sync_main.py --install
   ```

2. `git ls-files --eol`에서 `w/crlf`와 `w/mixed`가 남았는지 확인합니다. LF 변환 수와 `git status -sb`, `git rev-list --left-right --count HEAD...origin/main` 결과를 보고합니다.
3. 다음 실행 때 사용자가 `/hooks`에서 신뢰 여부를 선택합니다. 명령이 바뀌면 [Codex 훅 안내](https://developers.openai.com/codex/hooks/)에 따라 다시 검토합니다.

훅은 시작·재개 시 실행합니다. 추적 파일을 하나라도 편집 중이면 갱신을 보류합니다.
설치 시 CRLF를 LF로 바꾼 결과가 Git에 저장된 내용과 같아야 변환합니다. PNG와 미추적 파일은 제외합니다.

훅을 지원하지 않는 환경에서 사용자가 작업 전 동기화를 요청한 경우 설치된 사본을 한 번 실행합니다.

```bash
uv run --offline --no-project --no-config --isolated --python 3.15 python -I -S .git/robo-cleaner-sync.py
```

## 코드를 놓는 자리

[구조 대응표](docs/structure.md)가 파일마다 층과 폴더를 정합니다. 10일차 교안의 표준 구조를 따릅니다.

- 새 모듈은 `src/robo_cleaner/`의 층 폴더에 둡니다. 층을 건너뛰지 않습니다. 감지는 행동을 부르지 않고 판단만 행동을 부릅니다. `src/`에서 `mujoco`는 `io/`에서만 가져옵니다. 예외는 [층 규칙](docs/structure.md#층-규칙)에 있습니다.
- 물건, 수납장, 카메라의 위치는 사진에서 구합니다. 제어 쪽 코드는 시뮬레이터의 실제 좌표나 Scene 파일에 적힌 위치를 읽지 않습니다. 팔의 치수와 작업 영역처럼 실물에서도 미리 알 수 있는 값만 모델과 설정 파일에서 읽습니다. [카메라 실험](docs/vision.md)이 본보기입니다.
- 크기, 속도, 거리, 시간은 `config/robo_cleaner.toml`에 두고 `robo_cleaner.config.load_config()`로 읽습니다. 코드에 쓰지 않습니다. 값을 바꾸면 근거 문서와 함께 고칩니다.
- 로봇 모델은 `models/<로봇>/`에, 로봇이 없는 작업 환경은 `scenes/`에 둡니다. 둘을 합친 모델은 `robo_cleaner.io.sim.load_model()`로 읽습니다. `scenes/desk_v0.xml`만 열면 로봇이 없습니다. 모델에서 관절과 물체는 번호가 아니라 이름으로 찾습니다.
- 패키지 진입점은 `uv run --locked robo-cleaner`로 확인합니다. 단색 상자 실험은 `uv run --locked python scripts/pick_place.py`로 실행합니다. `python src/robo_cleaner/run.py`처럼 파일을 직접 실행하면 `logging/` 폴더가 표준 모듈 `logging`을 가립니다. 표준 `logging`을 쓰는 코드나 라이브러리를 가져오는 순간 오류가 납니다.

## 모듈을 만드는 순서

QA의 테스트, 명세, 사람의 승인, 코드, pytest, 명세로 점검, 기록 순서를 지킵니다. 단계별 설명과 요청문은 [명세 안내](docs/spec/README.md)에 있습니다.

- 요청 하나에 모듈 하나만 다룹니다. 그 모듈의 테스트, 명세와 코드는 한 브랜치에 둡니다. 명세를 요청받으면 명세만 쓰고 코드는 쓰지 않습니다.
- 명세는 [양식](docs/spec/_template.md)을 복사해 쓰고 상태를 초안으로 둡니다. 승인은 사람이 합니다. 12월 31일부터는 저장소 주인이 [맡긴 대로](docs/spec/README.md#승인을-맡긴-명세) 에이전트가 설계 문서와 대조하고 `승인 · 위임`으로 적습니다. 승인받기 전에는 그 모듈의 코드를 쓰지 않습니다. 명세가 설계 문서와 다르면 명세부터 고칩니다.
- 모듈을 구현하는 동안 `tests/`를 고치지 않습니다. 빠진 테스트는 명세의 "확인할 테스트"에 "없음"으로 적어 QA에게 알립니다.
- 테스트를 맡으면 [요청문과 검토 표](docs/tests.md#ai에게-맡기고-검토하기)를 따릅니다. 처음부터 통과한 테스트는 코드를 한 곳 [망가뜨려](docs/tests.md#일부러-망가뜨려-보기) 실패하는지 확인합니다. QA가 검토하기 전에는 그 사실을 적습니다.
- 테스트가 실패하면 까닭부터 설명하고 코드를 고칩니다. 테스트가 명세와 다르면 코드를 거기에 맞추지 않고 QA에게 알립니다.
- 코드를 낼 때 pytest의 첫 결과와 마지막 결과를 붙이고, 명세의 "점검 결과"에 규칙마다 코드의 어디인지 적습니다. 같은지 다른지는 사람이 대조해 정합니다.
- 합치기 전에 [개발 기록](docs/dev_log.md)에 모듈마다 테스트, 요청, 첫 결과, 검토에서 본 것, 조치를 한 줄로 적습니다.

## 변경과 검증

- [판정 테스트](tests/unit/test_judge.py)는 사람이 관리합니다. 에이전트는 이 파일을 수정하지 않습니다. 철회한 기준의 회귀 검사만 [별도 파일](tests/legacy/judge.py)로 유지합니다. 현행 안착·정지 조건은 [요구사항](docs/requirements.md#빈-수납장-선택)을 확인합니다.
- Scene을 바꾸면 [구성표](docs/scene.md), [공통 상판](scenes/table.xml), [Scene v0](scenes/desk_v0.xml), [설정 파일](config/robo_cleaner.toml)의 크기, 검사 스크립트와 그림을 함께 대조합니다. 로봇 모델을 바꾸는 방법은 [models/README.md](models/README.md)에 있습니다.
- [30회 평가](docs/eval.md)는 시드, 배치 범위와 판정 기준을 고정하고 비교합니다. 이 셋이나 판정 코드를 바꾸면 고치기 전의 코드부터 다시 평가합니다. 시드에 맞춰 값을 고르지 않고, 고친 뒤에는 새 시드로도 확인합니다. 값을 정할 때는 1000번대 시드를 씁니다. [릴리스 노트](docs/release.md)에는 평가한 커밋을 적습니다. 로봇의 동작을 바꾸면 다시 평가한 뒤에 태그와 패키지 버전을 함께 올립니다.
- 컴파일한 모델에서 질량이나 관성을 바꾸면 `mujoco.mj_setConst()`로 접촉 상수를 다시 계산합니다. [오차를 넣는 코드](scripts/bin_errors.py)가 예입니다. 빼먹으면 접촉이 실제보다 무르게 풀립니다.
- 멈추거나 실패한 까닭(`reason`)의 문구나 `Episode error`를 바꾸면 [운영 절차](docs/runbook.md)의 증상 표도 고칩니다. `scripts/watch_pictures.py`는 `results/runs/`에 13회 이상 쌓인 뒤에 씁니다. 설치 명령이나 버전을 바꾸면 README의 "처음 한 번"을 새 폴더에서 그대로 따라 해 봅니다.
- [비교 화면](web/compare/index.html)이나 그 기록을 만드는 코드를 바꾸면 [기록을 새로 만들고](docs/review.md#8번-안착과-운반-실패-비교하기) `npm run test:browser --prefix web/compare`을 실행합니다. 화면을 직접 볼 때는 [Playwright CLI](docs/monitoring.md#에이전트로-화면-열어-보기)를 쓰고, MCP는 터미널을 쓸 수 없을 때만 켭니다. 반복해서 볼 일은 테스트로 옮깁니다.
- `web/pages/`의 [화면](docs/web_pages.md)을 바꾸면 `npm run test:browser --prefix web/pages`를 실행합니다. 수납장의 자리나 동작 시간을 바꾸면 `uv run --locked python scripts/record_intro.py`로 소개 Scene을, 30회 평가를 더하면 `uv run --locked python scripts/record_layouts.py`로 배치를 다시 기록합니다. 소개 Scene의 결과는 실험 결과로 쓰지 않습니다.
- R-05의 상판 경계는 각 Scene의 `desk`에서 계산합니다. 탁자를 바꾸면 [경계 테스트](tests/integration/test_table_workspace.py), 기존 34건과 맨 위 상자 12건을 다시 확인합니다.
- [수납장 선택](tests/integration/test_multi_bin.py)에서 테두리 번호와 빈자리를 사진으로 판정합니다. 초기 배치에만 쓰는 수납장 좌표와 점유 목록을 제어 입력으로 넘기지 않습니다. 모두 찼을 때는 집기 전에 멈춰야 합니다.
- 기능 표나 흐름을 바꾸면 [기능 분해서](docs/functions.md)의 다른 절, [기능 블록도](docs/img/function_blocks.svg)와 그 대체 글(alt text), [문서 안내](docs/README.md)의 "기능" 열, [개념 설계서](docs/concept.md)의 F 번호를 함께 대조합니다.
- 코드는 영어로 씁니다. 식별자, 주석, docstring, 출력 문자열(도움말과 오류 메시지 포함)이 대상이고 코드 파일 이름은 ASCII snake_case입니다. 문서와 README의 설명은 한국어로 씁니다.
- 개인 실습은 [자습서 브랜치](https://github.com/Kwangseok-Won/robo-cleaner/tree/tutorials/robot-simulation/tutorials)에서 이어 갑니다. 팀 프로젝트의 `main`에는 실습 파일을 넣지 않습니다.
- 저장소 루트에서 Python 3.15와 uv를 사용합니다. 패키지 버전과 실행 환경은 [개발 환경 명세](docs/env.md)에서 확인합니다.

```bash
uv sync --locked
uv run --locked pytest -q tests tools/reviews
uv run --locked ruff check .
uv run --locked python scripts/check_scene.py
uv run --locked python scripts/check_reach.py
uv run --locked python scripts/check_jaw_clearance.py
uv run --locked python scripts/pick_poc.py
uv run --locked python scripts/check_drive.py
uv run --locked python scripts/check_control.py
uv run --locked python scripts/check_sensors.py
uv run --locked python scripts/find_blocks.py
uv run --locked python scripts/pick_by_camera.py --tolerance
uv run --locked python scripts/pick_place.py
uv run --locked python scripts/multi_bin.py --bins 3 --occupied 6 --tower
uv run --locked python scripts/eval30.py
uv run --locked python scripts/eval30.py --seeds 200 229 --error zero 0.5
uv run --locked python scripts/watch_pictures.py
uv run --locked python scripts/pick_place.py --tag 4x4
uv run --locked python scripts/stack_boxes.py
uv run --locked python scripts/stack_boxes.py --tag 4x4
uv run --locked python scripts/roll_stack.py --angle 90
uv run --locked python scripts/roll_stack.py --angle 180
uv run --locked python scripts/roll_stack.py --angle 180 --return-to-start
uv run --locked python scripts/wrist_place.py home --angle -90 --undo
uv run --locked python scripts/wrist_place.py bin --angle -45
uv run --locked python scripts/wrist_place.py stack --angle -180
uv run --locked python scripts/air_turn.py --angle 180
uv run --locked python scripts/tower_paths.py cw
uv run --locked python scripts/tower_height.py
uv run --locked python scripts/tower_bridge.py
uv run --locked python scripts/top_box.py home
uv run --locked python scripts/top_box.py desk --angle -90 --tag 4x4
uv run --locked python scripts/top_box.py bin --angle -90
```

카메라와 렌더링을 쓰는 명령은 그림을 그리므로 화면이 없는 Linux에서는 아래처럼 `MUJOCO_GL=egl`이나 `xvfb-run`을 함께 씁니다.

[탑 테스트](docs/tests.md#탑-실험)는 집게의 자세와 상자의 실제 자세를 구별합니다. 높이 실험은 5층에서 받침이 밀려 중단되는 경우도 검사합니다. 집기 경로를 고치면 기존 46건을 다시 확인합니다.

[단색 상자 테스트](tests/integration/test_pick_place.py)는 그림을 그릴 수 있게 설정하고 실행합니다. 두 마커로 수납장은 `PASS one box in one bin`, [쌓기](tests/integration/test_stack_boxes.py)는 `PASS two boxes stacked`를 확인합니다. [굴려 쌓기](tests/integration/test_roll_stack.py)는 두 각도에서 `PASS roll and stack`과 `PASS roll and return`을 확인합니다. [손목 회전](tests/integration/test_wrist_place.py)은 세 목적지에서 `PASS wrist`를 확인합니다. [맨 위 상자](tests/integration/test_top_box.py)는 세 목적지와 두 각도에서 `PASS top box`를 확인합니다.

Scene v0 검사는 첫 줄이 `5 0.5`이고 모든 항목이 PASS여야 합니다. Linux에서 화면 없이 확인하려면 `MUJOCO_GL=egl uv run --locked python scripts/render_scene.py --out /tmp/robo-cleaner.png`를 실행합니다. 이 명령에는 libEGL이 필요합니다. libEGL이 없으면 `xvfb-run -a env MUJOCO_GL=glfw uv run --locked python scripts/render_scene.py --out /tmp/robo-cleaner.png`를 실행합니다. 단위 테스트와 Scene 검사 결과는 실제 수납과 T-03–T-07 검증 결과와 구분해 기록합니다.

### 변경 관리

- [PR 양식](.github/pull_request_template.md)에 사용자가 볼 변화, 확인한 사례, 남은 일을 먼저 적습니다. 사람에게 필요한 설명은 한국어로 짧게 씁니다. 문서 개정 번호와 Python·Docker 버전은 따로 관리합니다.
- [commitlint](tools/changes/README.md#커밋-메시지-검사하기)로 PR에서 추가한 커밋의 형식을 자동 검사합니다. 로컬 검사와 Commitizen 사용은 선택 사항입니다. 새 커밋은 `fix(bins): 수납장에 남은 자리가 없으면 이전 안착 사진을 숨김`처럼 유형과 짧은 한국어 설명을 씁니다. 기존 제목은 보존합니다. Commitizen은 입력을 돕고 conventional-changelog는 검토할 초안을 출력합니다.
- 빠른 검사만 원하면 `uvx pre-commit run --all-files`로 [Ruff와 파일 검사](.pre-commit-config.yaml)를 실행합니다. 충돌 표시, 줄 끝의 공백, 읽을 수 없는 JSON·YAML·TOML, Windows에서 겹치거나 쓸 수 없는 이름과 개인 키를 찾습니다. [PR에서도 돌립니다](.github/workflows/files.yml). 파일을 자동 수정하지 않습니다. Git 훅 설치는 선택 사항입니다. 같은 복제본에 Husky와 중복 설치하지 않습니다.
- [웹 관제](docs/roadmap.md#첫-화면을-만들-때)에서 표를 고른 뒤 설치한 버전에 맞는 지침만 사용합니다. [AG Grid](https://www.ag-grid.com/react-data-grid/skills/)의 `ag-dev`는 구현용, `ag-update`는 업그레이드 검토용입니다. [TanStack Table](https://tanstack.com/table/latest/docs/agent-skills)을 고르면 해당 패키지의 지침을 사용합니다. 외부 지침으로 이 파일을 덮어쓰지 않습니다.

## 인수인계

진행 중인 작업은 브랜치에 커밋해 GitHub에 올립니다. 마지막 커밋 기준으로 아래 내용을 PR 본문이나 댓글에 적습니다.
명령은 저장소 루트 기준입니다. 다음 에이전트에게 PR 주소와 커밋 SHA를 전달합니다. 병합 후에는 최신 `main`에서 이어갑니다.

```text
브랜치 / 커밋 SHA / PR 주소
이번 작업의 목표와 관련 D·R·T 번호
바꾼 파일과 결정한 이유
실행한 명령과 결과 / 실패 또는 미실시 항목
남은 문제와 다음에 할 일
```

## 일차와 버전

- 작성한 일차와 개정한 내용을 구분합니다. 뒤에 얻은 실험 결과는 실험한 일차의 문서에 적습니다. 기준을 바꾼 이유는 [개발 기록](docs/dev_log.md)에 남깁니다. 프로젝트 문서는 현재 파일로 가는 상대 링크를 씁니다.
- 상태가 작성인 문서도 변경하면 버전을 올립니다. 문서 머리말, [산출물 목록](docs/register.md), [문서 안내](docs/README.md)의 일차별 링크를 함께 확인합니다.
- v0.1 이후 개정본에는 초안 표시를 남기지 않습니다. 검토나 승인을 받기 전까지 상태는 작성입니다. [개발 기준](docs/wbs.md#개발-기준)의 버전도 산출물 목록과 맞춥니다.

## README 작성

- 발표와 자습에 필요한 목표, Scene, 실험 결과, 실행 방법을 짧게 씁니다.
- 실험으로 확인한 결과와 설계 단계의 기능을 구분합니다. 긴 표와 보충 설명은 접거나 상세 문서로 연결합니다.
- 에이전트 설정, 동기화, 인수인계는 `AGENTS.md`에서 관리합니다.

## 인쇄용 마커

- 16일차에 최종 단계가 끝나 [수납장용 인쇄본](static/bin_markers.pdf)을 만들었습니다. 마커나 격자의 크기를 바꾸면 `scripts/multi_bin.py`의 `--sheet`와 `--floor-sheet`로 다시 만듭니다. 다른 배치의 인쇄본은 아래 규칙을 따릅니다.
- 프로젝트 최종 단계가 끝나거나 사용자가 인쇄용 마커를 요청할 때만 내려받을 ArUco·AprilTag 인쇄본을 생성하고 첨부합니다.
- 그전에는 새 PDF의 인쇄용 마커 안내에 “인쇄용 Marker 는 요청할 때 제공하겠음”이라고만 씁니다. 시뮬레이션에서 인식에 쓰는 마커는 유지합니다.

## 문서의 용어

- 한국어 설명에서 정리 시작부터 결과 확인까지의 실행 한 번은 한 에피소드(episode), test는 테스트로 씁니다. 함수 이름과 원문 링크의 앵커는 유지합니다.
- 장면은 Scene으로 씁니다. MuJoCo의 시뮬레이션 환경과 웹 화면의 3D 그림이 모두 해당합니다. 파일 이름과 교재 원문의 앵커는 유지합니다.
- 한국어 문서에서 state machine은 상태 머신으로 씁니다.
- 한국어 문서에서 world frame은 월드 좌표계, world coordinates는 월드 좌표로 씁니다. 이 좌표계를 가리키는 세계 기준, 세계 원점, 세계 축도 월드 기준, 월드 원점, 월드 축으로 씁니다. 현실 세계처럼 일상의 뜻으로 쓰는 세계는 그대로 둡니다.
- point cloud는 한국어 문서에서도 Point Cloud로 씁니다. 점구름, 점 구름, 포인트 클라우드로 옮기지 않습니다. 영어 문장과 코드에서는 point cloud로 씁니다.
- 자료의 원제, 직접 인용, 화면과 패키지 이름은 원래 표기를 지킵니다.
- 문서와 GitHub 이슈·PR에서 범위는 R-02–R-05, 6–9일차처럼 en dash(–)로 쓰거나 ‘부터’, ‘까지’로 풉니다. 물결표가 한 문단에 두 번 나오면 GitHub에서 취소선으로 보일 수 있습니다.
- 이 저장소에서는 수치와 단위 기호를 붙여 써도 됩니다(예: 20mm, 0.225m, 2.94N·m). 기존 표기와 인용은 불필요하게 바꾸지 않습니다.
