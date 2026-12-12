# Qastho

Find, replace and undo changes in your project files from a simple command prompt. One file, no dependencies.

Made by Gabriel Yoan L. Cortez. Support: https://github.com/crosthub/qastho

## Features

- Search every text file in a project, or just one
- Replace text, append lines, delete lines and create new files
- Asks before replacing or deleting, and shows how many changes it will make
- Undo any change, one step at a time, as many times as you need
- One smooth progress bar on every command, replaced by a one-line result (`✔` done, `✘` failed)
- Safety built in: previews, `-n` dry run, safe saves, and protected files (see Safety)
- Skips images, audio, video, fonts, `node_modules` and other things you don't want to edit
- Written in plain Python with no packages to install

## Requirements

Python 3.6 or newer. Qastho only uses Python's standard library.

It was built and tested on Linux. It should also run on Windows, macOS and Termux, but those haven't been tested yet.

## Quick start

1. Put `qastho.py` anywhere you like.
2. Open a terminal and go to the project you want to edit.
3. Run it:

```
python /path/to/qastho.py
```

Qastho edits the folder you run it from and prints `Workspace: <folder>` on start, so you always know what it can touch. To edit a different folder, set `QASTHO_ROOT`:

```
QASTHO_ROOT=/path/to/project python /path/to/qastho.py
```

Type commands at the `@:` prompt. Type `help` to see them, and `#` to quit.

## Commands

| Command | What it does |
| --- | --- |
| `find <text>` | Search every file in the workspace |
| `find <file> \| <text>` | Search one file |
| `list` | Show the files Qastho can see |
| `create <file>` | Make an empty file |
| `create <file> \| <text>` | Make a file with that text |
| `replace <file> \| <old> \| <new>` | Replace every match (asks first) |
| `append <file> \| <text>` | Add a line at the end of a file |
| `delete <file> \| <text>` | Delete every line containing the text (asks first) |
| `batch` | Type several edits, then `go`. All of them happen, or none |
| `undo` | Reverse the last change Qastho made (a whole batch comes back together) |
| `undo <file>` | Reverse the last change to that file |
| `backup <file>` | Save a snapshot of a file so you can return to it |
| `log [n]` | Show the last n log entries |
| `help` | Show the command list |

### Examples

```
find TODO
find src/app.js | console.log
create notes/todo.txt | buy milk
replace src/app.js | oldName | newName
delete src/app.js | console.log
undo
```

### Batch (all or nothing)

```
batch
+: replace src/app.js | oldName | newName
+: create src/new.js | // hello
+: append src/new.js | export {}
+: go
```

Nothing runs until `go`. Qastho first plans every step in memory, tests that every file can be written, then shows a summary and asks once. If any step fails (no match, protected file, not writable and so on), it tells you which step and writes **nothing**. If a write still fails halfway, every file already written is put back. `go -n` only previews, `go -y` skips the question. Later steps can use a file created earlier in the same batch, as long as you refer to it by its path.

### Tips

- Put `-n` at the end of `replace`, `append`, `delete` or `create` to only preview. Nothing is written.
- Put `-y` at the end of `replace` or `delete` to skip the question. Changes over 50, or a delete that empties the file, always ask anyway.
- In your text, `\n` is a new line, `\t` is a tab and `\p` is a `|`.
- A file can be a bare name (`app.js`) or a path (`src/app.js`). If two files share a name, Qastho lists them and asks you to use the path.
- Qastho never edits files outside the workspace.

## Safety

- **All or nothing.** Every edit is planned in memory first and every file is tested for writing. If one step fails, nothing is written. If a write fails midway, everything already written is restored.
- **Preview first.** Edits show the first few changed lines before anything happens.
- **Safe saves.** Files are written to a temp file and swapped in, so a crash can't leave half a file. Permissions and CRLF line endings are kept.
- **Workspace only.** Symlinks are followed before checking, so a link can't lead outside the workspace.
- **Protected files.** `memory.txt` and anything inside `.git` can't be edited.
- **Size and type limits.** Files over 5 MB and binary files are refused.
- **Whole-batch undo.** `undo` reverses a batch as one. If any file in it was edited by hand, the whole undo is refused and nothing changes.
- **Checks before writing.** If the file changes while Qastho works on it, the edit is cancelled.
- **Safer undo.** Every undo, including the first one for a file and undoing a `create`, checks that the file wasn't edited by hand.
- **Private history.** `memory.txt` is created readable by you only.
- **Clean output.** Control characters in files are never sent to your terminal.
- **Ctrl+C and Ctrl+D** stop the current command or exit cleanly.

## How undo works

Qastho keeps its undo history in `memory.txt`, next to `qastho.py`:

- The first time Qastho touches a file, it saves that file's full original text once.
- Every change after that saves only the lines that changed, not the whole file.

`undo` reads those entries back, newest first. Each undo uses up one entry, so running it again goes one change further back. Undoing a `create` deletes the new file, and any empty folders made with it.

`memory.txt` is also the history log shown by `log`.

Things to know about `memory.txt`:

- It holds one full copy of each file you've touched, so it can contain private code. Don't publish it. If you use git, add it to `.gitignore`.
- `backup <file>` saves a full copy every time you run it, so use it sparingly.
- If you edit a file by hand after Qastho changed it, `undo` refuses (`Edited by hand`, code 109) instead of guessing, because the saved changes no longer fit that file.
- Deleting `memory.txt` removes your undo history.
- It remembers file paths as written on your system, so a copy from Windows may not undo properly on Linux or the other way round.

## What it skips

Qastho doesn't search or list these:

- Folders: `.git`, `__pycache__`, `node_modules`, `.expo`, `Sources`
- File types: images, audio, video, fonts, zip, PDF and `.lock` files
- `package-lock.json` and `memory.txt`

Change `SKIP_DIRS`, `SKIP_EXT` and `SKIP_FILES` near the top of `qastho.py` to suit your own project.

## Messages

Each command ends with one short line, like `✔ Done  replaced 3 in app.js` or `✘ No match  'x' is not in app.js`. Lists (`find`, `list`, `log`) show 5 lines and then `+N more`. The numbered code (`Success 100`, `Failure 103` and so on) is saved in `memory.txt`, so `log` still shows it. To add a message, append it to the matching list at the top of `qastho.py`. The number is the position in the list, starting at 100.

## Limitations

- Files must be UTF-8 text. Other files are refused.
- `replace` and `delete` match exact text. There is no regex or case-insensitive mode.
- Every command takes at least about 0.8 seconds because of the progress bar. Set `QASTHO_FAST=1` to remove the pause.
- Undo only covers changes made through Qastho, and only while the file hasn't been edited by hand since.

## License

MIT License

Copyright (c) 2026 Gabriel Yoan L. Cortez

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
