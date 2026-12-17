Output docs/demo/light.gif
Set Shell bash
Set FontSize 18
Set Width 1200
Set Height 360
Set Padding 28
Set Theme "Catppuccin Latte"
Set TypingSpeed 45ms
Set WindowBar Colorful
Set BorderRadius 10
Set Framerate 15
Hide
Set TypingSpeed 0
Sleep 500ms
Type "source docs/demo/setup.sh"
Enter
Sleep 3s
Type "clear"
Enter
Sleep 600ms
Show
Set TypingSpeed 45ms
Type "git status --short"
Enter
Sleep 1.5s
Type `shared-git-publish publish --repo . --path note.txt --message 'Update note' \`
Enter
Sleep 200ms
Type "  | jq -c '[.publication.status, .adoption.status]'"
Enter
Sleep 4s
Type "git status --short"
Enter
Sleep 1.5s
Type "git log --oneline origin/main"
Enter
Sleep 3s
