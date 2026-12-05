---
name: anki-sync
description: Create or revise Markdown-backed Anki notes and publish them through md2anki to desktop Anki and AnkiWeb. Use when the user asks to make or update cards from an idea, screenshot, or existing note, or to sync an already edited Markdown file.
---

# Anki Sync

## Prepare the Markdown

- For an existing card, use `anki-refine` to locate the exact H4 block and prepare the revision. For a new card, use `ankify` to draft the H4 block and choose its destination.
- Show the proposed card content and wait for explicit write-back approval. Once approved, make the scoped edit and continue with any publication the user already requested.
- If the user asks to publish an already edited Markdown file, go straight to publishing that file. A request limited to Markdown ends at the write-back. A request limited to desktop Anki ends after local verification.
- If the user mentions recent phone-side reviews or edits and wants them included, sync them to desktop Anki before applying updates. Incorporate relevant phone-side card edits into the Markdown proposal so applying the source preserves them.

## Publish one Markdown file

Use `D:\JNote` as the vault root and the target file's vault-relative path. Keep `--file` on every invocation. If several files are in scope, handle them individually. `md2anki` can write real Anki note IDs back into Markdown. Preserve existing IDs and let the tool assign new ones. Leave `.md2anki-cache` to the tool. To change a note between Basic and Cloze, work through a new H4 block.

### Check AnkiConnect and preview

Use the PowerShell commands in stages so you can inspect the results before proceeding. Set `$file` to the actual file. If the shell starts fresh between commands, redeclare the variables and function it needs.

```powershell
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$py = 'C:\Users\cookc\miniforge3\python.exe'
$vault = 'D:\JNote'
$file = 'relative/path/to/notes.md'

function Invoke-AnkiConnect($Action, $Params = @{}) {
    $body = @{ action = $Action; version = 6; params = $Params } | ConvertTo-Json -Depth 8
    $reply = Invoke-RestMethod -Uri 'http://127.0.0.1:8765' -Method Post `
        -ContentType 'application/json' -Body $body -ErrorAction Stop
    if ($null -eq $reply -or $null -eq $reply.PSObject.Properties['error'] -or $null -eq $reply.PSObject.Properties['result']) {
        throw "Unexpected AnkiConnect response for $Action"
    }
    if ($null -ne $reply.error) {
        throw "AnkiConnect ${Action}: $($reply.error)"
    }
    $reply.result
}

Invoke-AnkiConnect 'version'
& $py -m md2anki --vault-root $vault --file $file --verbose
if ($LASTEXITCODE -ne 0) { throw "md2anki preview failed ($LASTEXITCODE)" }
```

If Anki is closed, open `C:\Users\cookc\AppData\Local\Programs\Anki\anki.exe` and wait for `version` to respond. If it is open but the API still fails, report the error before applying.

Match the per-note preview to the intended H4 blocks and check any warnings that affect them. Check `would_add`, `would_update`, `would_delete`, and any deck moves. The summary's `added`, `updated`, and `deleted` counters describe applied changes and may all be zero during a preview. The preview uses local data. The live checks in apply can still reject a stale note ID or a model mismatch. Resolve unexpected changes before applying. Ask the user only when the intended scope or disposition of a note needs their judgment.

### Apply and verify

```powershell
& $py -m md2anki --vault-root $vault --file $file --verbose --apply-anki-changes
if ($LASTEXITCODE -ne 0) { throw "md2anki apply failed ($LASTEXITCODE)" }
```

If the preview has no changes to apply, proceed to verification. Reopen the Markdown to read IDs written back for new notes. Use existing IDs for updates and retain the original IDs from before apply for requested deletions. Query the affected notes with `notesInfo` using those actual IDs.

```powershell
# Set $noteIds to the affected IDs from the Markdown.
if (-not $noteIds) { throw 'Set $noteIds to the actual affected note IDs' }
Invoke-AnkiConnect 'notesInfo' @{ notes = @($noteIds | ForEach-Object { [long]$_ }) }
```

Match returned IDs and compare the affected fields with the expected content. For a requested deletion, confirm the original ID is absent. If apply fails, check which changes landed and whether the Markdown write-back completed before retrying. If a note ID is stale, verify it with `notesInfo` and ask before removing the anchor or recreating the note. Proceed to cloud sync only after the intended desktop state is confirmed.

### Sync to AnkiWeb

For a request to sync through this skill, run `Invoke-AnkiConnect 'sync'`. This is a bidirectional sync of the active Anki collection. The earlier `--file` only scopes the Markdown import. If Anki requires a choice between a full upload and a full download, ask the user to choose.

## Report the result

Name the file and H4 headings. Report the local apply counts and verification outcome, and report AnkiWeb sync separately using the API result or error. If cloud sync succeeded, mention that the phone will show the result after its next sync.
