---
name: qastho
description: Use Qastho, a lightweight Python CLI, to inspect and make precise changes to project files without regenerating entire files. Use when editing, searching, creating, backing up, or undoing UTF-8 text files in a codebase with Qastho installed.
---

# Qastho Skill

Use Qastho as a targeted file-operation tool when working in a project that has `qastho.py` available. Prefer small, deliberate edits over rewriting large files.

## 1. Start safely

1. Identify the intended project root.
2. Confirm that `qastho.py` is available and note its path.
3. Start Qastho with the project as its working directory:

   ```bash
   cd /path/to/project
   python /path/to/qastho.py
   ```

   Qastho uses the current working directory as its workspace and prints the selected workspace on startup.

4. To select a different workspace without changing directories, set `QASTHO_ROOT`:

   ```bash
   QASTHO_ROOT=/path/to/project python /path/to/qastho.py
   ```

5. Check the printed `Workspace:` path before making changes. Do not assume the workspace is correct.

Qastho is an interactive prompt. Enter one command at a time at the `@:` prompt. Enter `#` to exit.

## 2. Command reference

Commands below are entered inside the Qastho prompt, not as separate shell commands.

| Command | Purpose |
|---|---|
| `help` | Display Qastho's built-in command help |
| `list` | List files Qastho can see in the workspace |
| `find <text>` | Search all eligible workspace files |
| `find <file> \| <text>` | Search one file |
| `create <file>` | Create an empty file |
| `create <file> \| <text>` | Create a file containing text |
| `replace <file> \| <old> \| <new>` | Replace every exact occurrence of text in a file |
| `append <file> \| <text>` | Append a line to a file |
| `delete <file> \| <text>` | Delete every line containing the specified text |
| `backup <file>` | Save a snapshot of a file in Qastho's journal |
| `undo` | Undo the most recent Qastho change |
| `undo <file>` | Undo the most recent Qastho change to a particular file |
| `log [n]` | Show the last `n` journal entries; defaults to 10 |

Examples:

```text
list
find TODO
find src/app.py | def main
backup src/app.py
replace src/app.py | old_function_name | new_function_name
append notes.txt | Remember to update the tests
create src/new_module.py | # New module
delete src/app.py | print("temporary debug")
undo
undo src/app.py
log 20
```

## 3. Recommended editing workflow

For each requested change:

1. **Inspect:** Use `list` to understand the visible project files. Use `find` to locate the exact code or text to change.
2. **Read the target:** Inspect the relevant file and surrounding lines using the available file-reading tools or editor. Do not rely on a search snippet alone for a complex change.
3. **Plan the smallest edit:** Decide exactly what text should be replaced, appended, deleted, or created.
4. **Protect important work:** Use `backup <file>` before a substantial or risky edit. Qastho also records changes for undo, but an explicit snapshot provides a known restore point.
5. **Apply one logical change:** Use `replace`, `append`, `delete`, or `create`.
6. **Review the result:** Read the changed file again and check that the intended content is present and unrelated content remains intact.
7. **Validate:** Run relevant tests, linters, or checks through the normal project tooling. Qastho edits files; it does not validate program correctness.
8. **Recover if needed:** Use `undo` or `undo <file>` for the most recent applicable Qastho operation, then inspect the file again.

Make changes in small steps. Verify after each meaningful operation rather than issuing a long sequence of unreviewed edits.

## 4. Important command behavior

### `find`

- Searches for exact, case-sensitive text.
- Searches all eligible workspace files unless a file is specified.
- Reports matching file paths and line numbers.
- Displays at most 30 matching lines, then reports how many additional matches exist.

### `replace`

- Syntax: `replace <file> | <old text> | <new text>`
- Replaces **every** occurrence of the old text in the selected file, not just the first.
- Matching is exact and case-sensitive; it is not regular-expression replacement.
- The old text cannot be empty.
- Qastho reports the number of occurrences and asks for confirmation before changing the file.

### `append`

- Adds the supplied text as a new line at the end of the file.
- Adds a newline before the appended content if the existing file does not end with one.
- Does not ask for confirmation.

### `delete`

- Removes every complete line containing the supplied text.
- It does not delete only the matching substring.
- Matching is exact and case-sensitive.
- Qastho reports the number of lines and asks for confirmation.

### `create`

- Creates a new file, optionally with initial text.
- Can create missing parent folders.
- Fails if the target file already exists; it does not overwrite an existing file.

### `backup` and `undo`

- `backup <file>` saves a full snapshot in `memory.txt` beside `qastho.py`.
- Qastho journals edits so they can be undone one operation at a time.
- The first time Qastho touches a file, it stores that file's full original text. Later edits store only the changed lines.
- `undo` consumes the newest applicable journal entry. Repeating it steps further back through the history.
- Undoing a Qastho-created file removes that file and any now-empty parent folders created with it.
- If a file has been manually changed since the Qastho operation, undo may refuse with `Edited by hand` (code 109) rather than applying a potentially unsafe reversal.
- Undo covers Qastho-recorded operations, not arbitrary manual edits.

### `batch`

Use `batch` when several edits belong together. Type `batch`, then one `replace`, `append`, `delete` or `create` line per step at the `+:` prompt, then `go` (`go -n` previews only, `go -y` skips the question, `cancel` drops it). Qastho plans every step first: if any step fails, nothing is written, and the failing step number is reported. If a write fails partway, files already written are restored. `undo` reverses the whole batch at once, or refuses entirely if any file was edited by hand. Files created earlier in a batch must be referenced by path in later steps.

## 5. Text and delimiter escaping

Qastho uses `|` to separate command arguments. When entering text that contains special characters, use these escapes:

| Escape | Meaning |
|---|---|
| `\n` | Newline |
| `\t` | Tab |
| `\p` | Literal vertical bar (`|`) |

For example:

```text
create config/example.txt | first line\nsecond line
replace src/app.py | old\pvalue | new\pvalue
```

Be careful when composing commands containing `|`: an unescaped vertical bar is treated as an argument separator.

For `replace`, `append`, `delete` and `create`, adding `-n` at the end only previews the change and writes nothing. For `replace` and `delete`, adding `-y` skips the confirmation prompt (changes over 50 lines, or a delete that empties the file, still ask):

```text
replace src/app.py | oldName | newName -y
delete src/app.py | DEBUG | -y
```

Use `-y` only when the target and intended change have already been checked. Prefer the normal confirmation for destructive or broad changes.

## 6. Files Qastho skips

By default, Qastho does not list or search these directories:

- `.git`
- `__pycache__`
- `node_modules`
- `.expo`
- `Sources`

It skips these file types:

- Images, audio, video, and font files
- ZIP archives and PDFs
- `.lock` files

It also skips `package-lock.json` and `memory.txt`.

The skip lists are configurable in `qastho.py` through `SKIP_DIRS`, `SKIP_EXT`, and `SKIP_FILES`.

## 7. Constraints and operational notes

- Qastho supports UTF-8 text files. It refuses files that cannot be read as UTF-8.
- It has no built-in regex or case-insensitive search/replace mode.
- Each command shows one progress bar and takes at least about 0.8 seconds (`QASTHO_FAST=1` removes the pause). It ends with a one-line result (`✔` or `✘`), and lists show 5 lines then `+N more`.
- `memory.txt` and `.git` can't be edited, and files over 5 MB or binary files are refused.
- Qastho is written in Python and uses only the standard library; the documented minimum is Python 3.6.
- The README says Linux is the tested platform. Windows, macOS, and Termux are expected to work but are not listed as tested there.
- `memory.txt` is stored beside `qastho.py`, not necessarily inside the project being edited. It can contain full copies of private source files. Do not commit or publish it; add it to `.gitignore` where appropriate.
- Deleting `memory.txt` deletes Qastho's undo history.
- Journal paths are stored in the form used by the operating system; moving journal data between operating systems may prevent undo from working correctly.

## 8. Guidance for AI agents

- Use Qastho for targeted edits; do not use it as a substitute for understanding the code.
- Locate and inspect the exact target before editing.
- Keep replacements narrow enough to avoid changing unintended occurrences. Since `replace` changes every match in the file, first use `find` and inspect the count/context.
- For code blocks or functions, replace the complete uniquely identifiable block when practical. If the old text occurs multiple times, make the match more specific.
- Never assume a command succeeded: inspect its result and re-read the file.
- Do not claim tests passed unless you actually ran them.
- Do not use `-y` to bypass confirmation for an unreviewed or ambiguous change. Run with `-n` first to preview.
- If Qastho reports an error, stop and diagnose it instead of repeatedly issuing variations that might change a different file.
- Before undoing, identify which Qastho operation is the latest applicable entry. Undo is journal-based and one step at a time.
- Treat `memory.txt` as sensitive project data because it may contain full source snapshots.

## 9. Quick reference

A cautious change typically looks like this:

```text
find src/app.py | target_function
backup src/app.py
replace src/app.py | exact old code | exact new code
```

Then inspect `src/app.py`, run the relevant project checks, and use `undo src/app.py` if the result is wrong.

To finish the Qastho session:

```text
#
```

For the project source and support, see: https://github.com/crosthub/qastho
