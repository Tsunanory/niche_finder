# Live view of a niche_finder run on this PC: every 30 seconds the task state, the anomalies of the newest saved run
# (a run saves its search results first, then every anomaly the crawl finds) and the new lines of finder.log. It
# stops by itself when the run ends; Ctrl+C stops only the watching, the run goes on. -Once prints one round and exits.
param([switch]$Once, [string]$Python = 'C:\Program Files\Python312\python.exe', [string]$Task = 'niche_finder_trial')
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Set-Location $PSScriptRoot
$count = "import sqlite3, datetime; c = sqlite3.connect('file:finder.db?mode=ro', uri=True, timeout=5); " +
         "r = c.execute('SELECT max(run_at) FROM runs').fetchone()[0]; " +
         "n = c.execute('SELECT count(*) FROM snapshots WHERE run_at = ?', (r,)).fetchone()[0]; " +
         "print(datetime.datetime.fromisoformat(r).astimezone().strftime('%d.%m %H:%M'), 'has', n, 'anomalies')"
Get-Content finder.log -Tail 5 -Encoding UTF8
$seen = (Get-Content finder.log -Encoding UTF8).Count
while ($true) {
    $state = (Get-ScheduledTask -TaskName $Task).State
    $found = & $Python -c $count 2>$null
    $lines = @(Get-Content finder.log -Encoding UTF8)
    if ($lines.Count -gt $seen) { $lines[$seen..($lines.Count - 1)]; $seen = $lines.Count }
    "{0:HH:mm:ss}  task: {1}  newest saved run {2}" -f (Get-Date), $state, $found
    if ($state -ne 'Running') { 'The run has ended.'; break }
    if ($Once) { break }
    Start-Sleep 30
}
