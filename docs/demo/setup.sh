# Sourced by the tapes: a throwaway remote and one shared checkout with two unfinished edits.
export PS1='$ ' PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
shared-git-publish() { python3 -c 'from shared_git_publish.cli import main; raise SystemExit(main())' "$@"; }
demo="$(mktemp -d /tmp/shared-git-demo.XXXXXX)"
git init -q --bare -b main "$demo/origin.git"
git clone -q "$demo/origin.git" "$demo/work" 2>/dev/null
cd "$demo/work"
git config user.name Demo && git config user.email demo@example.com
echo 'first note' > note.txt
echo 'def ping(): return "ok"' > api.py
git add note.txt api.py && git commit -qm 'Start' && git push -q origin HEAD:main
echo 'second note' >> note.txt
echo '# another writer is still editing this' >> api.py
clear
