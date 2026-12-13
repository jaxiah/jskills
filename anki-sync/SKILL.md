---
name: anki-sync
description: Publish approved Markdown Anki notes via the installed md2anki CLI, verify desktop Anki, or sync with AnkiWeb. Also use for read-only AnkiConnect queries about decks, due cards, note fields, media or review history.
---

# Anki Sync

Choose the requested operation. Editing Markdown alone ends at write-back. For combined requests, use `ankify` for new notes or `anki-refine` for existing notes, obtain approval for the complete proposal, then continue with the requested publication. For already edited files, go straight to publishing. A desktop-only request ends after local verification. A request to sync includes AnkiWeb unless explicitly limited.

## Connect to desktop Anki

Check whether Anki is running. If closed, start the installed desktop app (on the usual Windows machine, `%LOCALAPPDATA%\Programs\Anki\anki.exe`). Allow startup to finish. Confirm AnkiConnect `version` responds **before any md2anki invocation, including preview**. If the running app remains unreachable, report the connection error and stop.

Use AnkiConnect v6 JSON POST requests to the local endpoint. The following PowerShell example is self-contained. Use equivalent HTTP requests in other shells. If the shell resets, restore the function and variables.

```powershell
function Invoke-AnkiConnect($Action, $Params = @{}) {
    $ErrorActionPreference = 'Stop'
    $body = @{ action = $Action; version = 6; params = $Params } | ConvertTo-Json -Depth 8
    $reply = Invoke-RestMethod -Uri 'http://127.0.0.1:8765' -Method Post `
        -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body)) -ErrorAction Stop
    if ($null -eq $reply -or $null -eq $reply.PSObject.Properties['error'] -or $null -eq $reply.PSObject.Properties['result']) {
        throw "Unexpected AnkiConnect response for $Action"
    }
    if ($null -ne $reply.error) {
        throw "AnkiConnect ${Action}: $($reply.error)"
    }
    $reply.result
}

$ankiVersion = Invoke-AnkiConnect 'version'
if (-not $ankiVersion) { throw "AnkiConnect is not ready; do not run md2anki" }
```

## Read-only lookup

For queries, use only the relevant read actions. No import, scheduling changes or cloud sync. Check `deckNames` for the exact name. Quote the entire deck term in searches that include spaces. Example:

```powershell
$deck = 'HDLBits'
$term = '"deck:' + $deck + '" -is:suspended -is:buried'
$newIds = @(Invoke-AnkiConnect 'findCards' @{ query = "$term is:new" })
$dueIds = @(Invoke-AnkiConnect 'findCards' @{ query = "$term is:due" })
Invoke-AnkiConnect 'getDeckStats' @{ decks = @($deck) }
$ids = @($newIds) + @($dueIds)
for ($offset = 0; $offset -lt $ids.Count; $offset += 50) {
    $last = [Math]::Min($offset + 49, $ids.Count - 1)
    Invoke-AnkiConnect 'cardsInfo' @{ cards = @($ids[$offset..$last]) }
}
```

- Fetch `cardsInfo` in batches for requested card lists. Map each card's `note` to the Markdown `^anki-...` ID. Multiple Cloze cards may share a note. Use `notesInfo` for fields.
- Distinguish all eligible new cards from today's deck counts. Separate due learning/relearning (`is:due is:learn`) from reviews (`is:due is:review -is:learn`). For reviews, `prop:due<0` is overdue and `prop:due=0` is due today. State filters and subdeck coverage. Report discrepancies with deck counts rather than assuming both count the same thing.
- When asked about difficult cards, use actual review data if available, such as `getReviewsOfCards` with card IDs. Distinguish repeated lapses from slow answers. Neither alone establishes a bad prompt.

## Publish Markdown

If the user wants recent phone changes included, sync to desktop before finalizing the proposal and reconcile relevant edits with the proposed Markdown before applying. For cloud sync alone, skip the import.

Use the active vault root and the installed `md2anki` CLI. For JNote this is normally `D:\JNote`. Resolve the executable from the local environment. If the CLI is missing, report the missing publishing prerequisite. Never depend on another repository's source tree. Preserve existing note IDs and let the tool assign new ones. Leave `.md2anki-cache` to the tool. Basic/Cloze conversion requires a new H4 and agreement on the old note's disposition.

### Preview one file at a time

Keep `--file` on every import. Use a vault-relative Markdown path. For example, with a Python installation that provides the CLI:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$vault = 'D:\JNote'
$file = 'relative/path/to/notes.md'
python -m md2anki --vault-root $vault --file $file --verbose
if ($LASTEXITCODE -ne 0) { throw "md2anki preview failed ($LASTEXITCODE)" }
```

Match every `would_add`, `would_update`, `would_delete` and deck move against the requested notes. Inspect warnings. Preview summary counters for applied changes can all be zero. **A file filter can include other pending edits.** For a single-note request, if unrelated changes remain, list them and resolve the scope before applying. Earlier Markdown-only approvals do not authorize publication. Never hide other edits by temporarily rewriting the source. If the input changes, preview again.

### Apply and verify

Run only after inspecting the preview. If there are no pending changes, skip apply and verify the requested desktop state directly.

```powershell
python -m md2anki --vault-root $vault --file $file --verbose --apply-anki-changes
if ($LASTEXITCODE -ne 0) { throw "md2anki apply failed ($LASTEXITCODE)" }
```

Read back newly assigned IDs from Markdown. Use original IDs for updates and deletions. Compare actual fields to the approved content, verify intended deck changes via `cardsInfo`, and confirm requested deletions are absent.

```powershell
# Supply the affected note IDs, and the actual media name from the rendered field when relevant.
if (-not $noteIds) { throw 'Set the affected note IDs first' }
Invoke-AnkiConnect 'notesInfo' @{ notes = @($noteIds | ForEach-Object { [long]$_ }) }
if ($mediaName) {
    $encoded = Invoke-AnkiConnect 'retrieveMediaFile' @{ filename = $mediaName }
    if (-not $encoded) { throw "Missing Anki media: $mediaName" }
}
```

For important images and changed media, check each actual reference and retrieve its file. For replaced images, compare decoded bytes or hashes with the expected rendered asset when available. If apply fails, check which changes landed and which IDs were written before retrying. Re-preview the remaining changes. Verify stale IDs with `notesInfo` and ask before removing an ID or recreating a note.

### Sync to AnkiWeb

After local verification of all requested files, complete any requested cloud sync with `Invoke-AnkiConnect 'sync'`. This is bidirectional for the entire active collection. Only the Markdown import is file-scoped. Ask if Anki requires a full upload/download choice. If an operation is blocked, report exactly which step failed and what already succeeded.

Report affected files and headings, local changes and verification, and cloud status separately. After successful cloud sync the phone can fetch the result at its next sync.
