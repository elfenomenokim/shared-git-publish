# shared-git-publish 레퍼런스

[README](https://github.com/elfenomenokim/shared-git-publish/blob/main/README.ko.md) · [English](https://github.com/elfenomenokim/shared-git-publish/blob/main/docs/reference.md)

## 명령

| 명령 | 동작 |
| --- | --- |
| `publish --repo R --path P --message M` | 공유 인덱스를 건드리지 않고 원격 브랜치 최신 커밋 위에 새 커밋을 만듭니다. 파일별로 `--path`를 지정합니다. |
| `publish-commit --repo R --tip OID --path P` | 지정한 커밋까지의 이력을 푸시합니다. 작업 경로마다 `--path`를 지정하고, 실행 전에 전송할 이력 전체를 확인하세요. |
| `adopt --repo R --target OID` | 현재 브랜치를 로컬에서 찾을 수 있는 커밋으로 갱신합니다. 같은 패치로 이뤄진 이력은 정렬할 수 있고, 원격에 없는 로컬 커밋이 있으면 건너뜁니다. |

푸시 명령의 기본값은 `--remote origin --branch main`입니다. 체크아웃을 그대로 두려면
`--no-adopt`를 지정합니다. 작업 파일을 푸시할 때 `--base`로 편집을 시작한 커밋을,
`--source-root`로 확인을 마친 파일 트리를 전달할 수 있습니다.
원격에 기준 버전이 그대로 남아 있는 파일은 `--delete P`로 삭제할 수 있습니다.
내용이 있던 파일을 의도적으로 비우려면 `--allow-empty`를 사용합니다.

같은 파일을 원격에서 다른 사람이 먼저 고쳤다면, 서로 다른 줄을 고친 경우에만 양쪽 변경을
합칩니다. 변경 기록, 백로그와 비슷한 Markdown 파일 몇 가지, 일일 노트, `*.jsonl` 같은 공유 로그는
양쪽이 같은 자리에 추가한 항목도 모두 남깁니다. 같은 항목을 서로 다르게 고쳤다면 충돌입니다.
충돌이 나면 아무것도 푸시하지 않고, 모든 버전을 모아 둔 폴더를 오류 메시지로 알려 줍니다.

JSON 스키마 버전 1은 `publication.status`와 `adoption.status`를 따로 기록합니다.
푸시가 성공한 뒤에도 로컬 체크아웃은 갱신을 거절할 수 있습니다. 푸시 명령은 성공하거나
변경이 없으면 0으로 종료합니다. `adopt`만 실행하면 갱신 완료 또는 최신 상태는 0,
거절은 2, 건너뜀은 3으로 종료합니다. 푸시 결과가 불확실하면 원격을 확인한 다음 다시 시도하세요.

원격에 없는 로컬 커밋이 있으면 `adopt`는 체크아웃을 갱신하지 않고 건너뜁니다. 이미 푸시한 다른 커밋이
그 커밋을 대신한다면 `--superseded COMMIT`으로 예전 커밋을 지정하세요.

갱신에 성공하면 `adoption.preserved_paths`에 이전 실행부터 보관 중인 로컬 수정 파일도
표시합니다. 새 커밋이 없어도 이미 해결한 파일은 목록에서 빠집니다.

체크아웃을 갱신하기 전에 인덱스 복사본에서 동작을 확인합니다. 보존할 스테이징 상태가 있으면
`refs/shared-git-publish/backup/` 아래에 백업 ref를 만듭니다. 자동으로 만든 백업 쌍의
보존 기간은 7일입니다. 처리 중단 시 복구할 데이터는 다음에 안전하게 정리할 수 있을 때까지 남깁니다.

## 제한

한 파일의 스테이징되지 않은 변경을 작업자별로 구분할 수 없습니다. 편집 내용이 겹치면
검토한 파일 트리를 `--source-root`로 넘기세요. 작업 파일 푸시는 일반 파일을 지원하며
실행 권한을 보존합니다. 겹치는 변경, 진행 중인 Git 작업, 인덱스 잠금 때문에 갱신이
거절될 수 있습니다. NUL 바이트가 든 파일을 양쪽에서 고쳤다면 항상 충돌로 처리합니다.

CI가 macOS와 Linux에서 테스트를 실행합니다. macOS에서는 Git 2.38.5와 2.43.7로도 돌렸고,
부분 클론 테스트만 실패했습니다. 부분 클론(`git clone --filter=...`)에서는 Git 2.45 이상을 쓰세요.
더 낮은 버전에서는 `adopt`가 갱신을 거절할 수 있습니다.

- `publish`와 `publish-commit`의 기본값은 현재 브랜치가 아니라 `--remote origin --branch main`입니다.
  브랜치가 `master`인 저장소는 `--branch master`를 붙여야 합니다.
- `--path`와 `--delete`의 경로는 저장소 맨 위 기준입니다.

- 커밋은 `git commit-tree`로 만들기 때문에 `pre-commit`, `prepare-commit-msg`, `commit-msg`, `post-commit` hook이 실행되지 않습니다. push는 `git push`라서 `pre-push` hook은 실행됩니다.

## 다른 도구

| | 이럴 때 고르세요 |
| --- | --- |
| shared-git-publish | 지금 쓰는 Git 인덱스와 원격 저장소 그대로, 체크아웃 하나에서 함께 작업할 때 |
| [Git worktree](https://git-scm.com/docs/git-worktree) | 작업자마다 작업 디렉터리와 인덱스를 따로 둘 수 있을 때 |
| [Jujutsu](https://docs.jj-vcs.dev/latest/working-copy/) | 작업 복사본을 커밋으로 기록하고 작업 공간을 나누고 싶을 때 |
| [GitButler](https://gitbutler.com/) | 여러 브랜치를 병렬이나 스택으로 관리하고 싶을 때 |

