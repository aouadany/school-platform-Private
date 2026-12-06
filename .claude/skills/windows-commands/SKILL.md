---
name: windows-commands
description: Write commands the owner can paste into Windows PowerShell 5.1 safely. Use whenever giving the owner commands to run.
---
# Commands for Windows PowerShell 5.1

- One command per code block; the owner pastes one line at a time.
- `&&` does not work in PowerShell 5.1 between local commands; give separate lines.
- Inside double quotes PowerShell expands `$...` and `$(...)` and does not treat `\` as an escape:
  never use `\$`, `\"` or `$(...)` meant for the remote shell inside a double-quoted ssh command.
- Anything with `$`, quotes or several lines for a Linux server: write a script with a single-quoted
  here-string, then copy and run it:
  ```
  @'
  ...bash lines...
  '@ | Set-Content -Encoding ascii task.sh
  ```
  `scp task.sh user@host:` then `ssh -t user@host "tr -d '\r' < task.sh | bash"`.
- Editing a local file: `(Get-Content f) -replace 'old','new' | Set-Content -Encoding ascii f`
  (no BOM; check with `Get-Content f -TotalCount 5`).
- Paths with spaces: wrap in double quotes; `cd "$HOME\Documents\..."`.
- SQL on a server: send the file and run `psql ... < file.sql` (stdin), not `-f`.
- Say what the output must look like and when to stop.
