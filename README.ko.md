<div align="center">

<img src="https://raw.githubusercontent.com/elfenomenokim/shared-git-publish/main/docs/logo.svg" width="96" height="96" alt="작업 선 두 개 가운데 하나만 위로 올라가는 로고">

# shared-git-publish

**작업 폴더를 같이 써도 내 파일만 골라 올립니다.**

[English](https://github.com/elfenomenokim/shared-git-publish/blob/main/README.md) · [설치](#설치) · [처음 쓰기](#처음-쓰기) · [레퍼런스](https://github.com/elfenomenokim/shared-git-publish/blob/main/docs/ko/reference.md)

[![PyPI](https://img.shields.io/pypi/v/shared-git-publish)](https://pypi.org/project/shared-git-publish/)
[![tests](https://github.com/elfenomenokim/shared-git-publish/actions/workflows/tests.yml/badge.svg)](https://github.com/elfenomenokim/shared-git-publish/actions/workflows/tests.yml)
[![license](https://img.shields.io/github/license/elfenomenokim/shared-git-publish)](https://github.com/elfenomenokim/shared-git-publish/blob/main/LICENSE)

</div>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/elfenomenokim/shared-git-publish/main/docs/demo/dark.gif">
    <img src="https://raw.githubusercontent.com/elfenomenokim/shared-git-publish/main/docs/demo/light.gif" width="880" alt="파일 두 개를 고친 폴더에서 note.txt만 원격에 올리고 api.py 수정은 그대로 남는 화면">
  </picture>
</p>

여러 사람이나 코딩 에이전트가 작업 폴더 하나를 같이 고치면 Git 인덱스도 같이 씁니다. 그냥 `git commit`을 하면 남이 스테이징한 것까지 들어가고, 남이 고치는 중인 파일이 있으면 `git pull`이 멈춥니다. shared-git-publish는 지정한 파일만 커밋해서 push하고, 다른 수정은 건드리지 않은 채 작업 폴더를 최신 커밋에 맞춥니다.

이럴 때 씁니다.

- 남이 같은 폴더를 고치는 동안 내 파일만 올릴 때
- 남이 스테이징해 둔 것을 섞지 않고 올릴 때
- 고치던 것을 잃지 않고 작업 폴더를 최신으로 만들 때

## 왜 쓰나

- **지정한 파일만 나갑니다.** 다른 파일은 스테이징했어도 커밋하지 않습니다.
- **pull이 먼저 필요 없습니다.** 원격의 최신 커밋 위에 커밋을 만듭니다.
- **합치거나 멈춥니다.** 한 파일에서 서로 떨어진 곳을 고쳤으면 합치고, 충돌하면 아무것도 보내지 않습니다.
- **두 결과를 따로 알려 줍니다.** push가 됐는지, 내 작업 폴더가 최신이 됐는지를 JSON으로 말합니다.
- **무턱대고 다시 보내지 않습니다.** push 결과가 불확실하면 원격부터 확인합니다.

작업자마다 폴더를 따로 둘 수 있다면 다른 도구가 낫습니다. [비교](https://github.com/elfenomenokim/shared-git-publish/blob/main/docs/ko/reference.md#다른-도구)를 보세요.

## 설치

macOS나 Linux(Windows는 안 됩니다), Git 2.38 이상, Python 3.9 이상이 필요합니다. [uv](https://docs.astral.sh/uv/getting-started/installation/)로 설치합니다.

```sh
uv tool install shared-git-publish
```

`pipx install shared-git-publish`로 설치해도 됩니다. 명령을 못 찾으면 `uv tool update-shell`을 실행하고 터미널을 새로 여세요.

## 처음 쓰기

먼저 연습용 저장소에서 해 보세요. 내 디스크의 폴더로만 push합니다. Git에 `user.name`, `user.email`이 설정돼 있어야 합니다.

**1. 연습용 저장소를 만듭니다.**

```sh
git init -q --bare -b main practice.git
git clone -q practice.git work
cd work
echo 'first note' > note.txt
echo 'def ping(): return "ok"' > api.py
git add note.txt api.py
git commit -qm Start
git push -q origin HEAD:main
```

**2. 파일 두 개를 고칩니다.** 두 사람이 고치는 상황입니다.

```sh
echo 'second note' >> note.txt
echo '# still editing' >> api.py
```

**3. 내 파일만 올립니다.** 실제 저장소에서 다른 브랜치에 있다면 `--branch 이름`을 붙이세요. 안 붙이면 `main`에 올라갑니다.

```sh
shared-git-publish publish --repo . --path note.txt --message 'Update note'
git status --short
```

첫 명령은 JSON 한 줄을 출력합니다. `"publication": {"status": "published"`는 push됐다는 뜻이고, `"adoption": {"status": "adopted"`는 작업 폴더가 최신이 됐다는 뜻입니다. 그다음 `git status`에는 ` M api.py`만 남습니다. 남의 수정은 그대로입니다.

## 알아 둘 것

- **파일 단위로 올립니다.** 지정한 파일 안에 남이 커밋하지 않고 고쳐 둔 부분도 함께 올라갑니다.
- **커밋 hook은 실행되지 않습니다**(`pre-commit`, `commit-msg`). `pre-push` hook은 실행됩니다.
- 실제로 push합니다. 미리 보기(dry run)는 없습니다.
- 경로는 지금 폴더가 아니라 저장소 맨 위 기준으로 적습니다.
- `adoption`이 `refused`나 `skipped`면 작업 폴더는 그대로입니다. `published`였다면 다시 올리지 말고, `reason`을 읽고 해결한 뒤 `shared-git-publish adopt --repo . --target origin/main`을 실행하세요.
- 저장소의 `refs/shared-git-publish/` 아래에 백업 ref를 씁니다.
- partial clone에서는 Git 2.45 이상을 쓰세요.
- 0.2.0은 공유 로그를 빈 파일로 올릴 수 있었습니다. 썼다면 [로그를 확인하세요](https://github.com/elfenomenokim/shared-git-publish/blob/main/CHANGELOG.md#030---2026-12-24).

명령 전체, 합치는 규칙, 종료 코드는 [레퍼런스](https://github.com/elfenomenokim/shared-git-publish/blob/main/docs/ko/reference.md)에 있습니다.

[변경 기록](https://github.com/elfenomenokim/shared-git-publish/blob/main/CHANGELOG.md) · [기여하기](https://github.com/elfenomenokim/shared-git-publish/blob/main/CONTRIBUTING.md) · [보안](https://github.com/elfenomenokim/shared-git-publish/blob/main/SECURITY.md) · [문제 알리기](https://github.com/elfenomenokim/shared-git-publish/issues/new/choose)

---

누군가의 작업을 지켜 줬다면 [별](https://github.com/elfenomenokim/shared-git-publish)을 눌러 주세요. 다른 사람이 찾는 데 도움이 됩니다.

[MIT 라이선스](https://github.com/elfenomenokim/shared-git-publish/blob/main/LICENSE)
