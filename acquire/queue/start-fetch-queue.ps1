# Start the fetch queue in WSL, hidden. The hidden wsl.exe also keeps WSL awake while the queue runs.
#   powershell -ExecutionPolicy Bypass -File start-fetch-queue.ps1 [-Repo '~/alexandria']
# Starting it twice does no harm: the second one sees the first and ends. The workbench drive must be mounted, or it waits.
param([string]$Repo = '~/alexandria')
$cmd = "exec python3 -u $Repo/acquire/queue/fetch-queue.py run >/tmp/fetch-queue.out 2>&1"
Start-Process -WindowStyle Hidden -FilePath wsl.exe -ArgumentList '--', 'bash', '-lc', ('"' + $cmd + '"')
Start-Sleep -Seconds 8
wsl.exe -- bash -lc "python3 $Repo/acquire/queue/fetch-queue.py status"
