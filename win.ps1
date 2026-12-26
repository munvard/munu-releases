$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force out | Out-Null
$fail = 0
function Say($ok, $what) { $m = $ok ? 'PASS' : 'FAIL'; if (-not $ok) { $script:fail++ }; "$m $what" | Tee-Object -Append out/result.txt }
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
function Shot($name) {
  $b = [System.Windows.Forms.SystemInformation]::VirtualScreen
  $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  try { [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size); $bmp.Save("$PWD\out\$name.png") } catch { "no picture: $_" | Add-Content out/result.txt }
}
"$((Get-CimInstance Win32_OperatingSystem).Caption) $([Environment]::OSVersion.Version) cores $env:NUMBER_OF_PROCESSORS" | Tee-Object out/result.txt
function Get-Setup($v) {
  $f = "Munu-$v-windows-x64-setup.exe"
  $tag = ((Test-Path tag.txt) -and $v -eq $new) ? (Get-Content tag.txt).Trim() : "v$v"  # a test build of the new version
  Invoke-WebRequest "https://github.com/munvard/munu-releases/releases/download/$tag/$f" -OutFile $f
  $sig = Get-AuthenticodeSignature $f
  "signature of ${v}: $($sig.Status)" | Tee-Object -Append out/result.txt | Out-Host
  $f
}
function Install($f) {
  $t = Measure-Command { $p = Start-Process ".\$f" -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-',"/LOG=$PWD\out\setup-$((Get-ChildItem out/setup-*.txt).Count).txt" -Wait -PassThru; $script:code = $p.ExitCode }
  Say ($script:code -eq 0) "install $f, exit $($script:code), $([int]$t.TotalSeconds) s"
}
function Run-Check($arg) {
  $p = Start-Process $exe -ArgumentList $arg -PassThru -RedirectStandardOutput out/$arg.txt -RedirectStandardError out/$arg.err.txt
  if (-not $p.WaitForExit(180000)) { $p.Kill(); Say $false "$arg hung for 180 s"; return }
  Say ($p.ExitCode -eq 0) "$arg exit $($p.ExitCode): $(Get-Content out/$arg.txt -Raw)"
}
$exe = "$env:LOCALAPPDATA\Programs\Munu\Munu.exe"
$new = $null
$new = $new ? $new.TrimStart('v') : (Get-Content version.txt).Trim()
"newest version $new" | Tee-Object -Append out/result.txt
$old = (Get-Content old-version.txt).Trim()

# a profile folder with a space and letters outside English, like many people's user names
$env:MUNU_HOME = Join-Path $env:RUNNER_TEMP "Մունու é 用户\munu"
New-Item -ItemType Directory -Force (Split-Path $env:MUNU_HOME) | Out-Null

function Watch-App($label, $seconds) {
  $t0 = Get-Date
  Start-Process $exe
  $seen = $null; $cpu0 = 0; $marks = 4, 12, 30, 60, $seconds
  while (((Get-Date) - $t0).TotalSeconds -lt $seconds) {
    Start-Sleep -Milliseconds 500
    $s = ((Get-Date) - $t0).TotalSeconds
    $p = Get-Process Munu -ErrorAction SilentlyContinue
    if (-not $p) { if ($s -gt 20) { Say $false "$label is not running after $([int]$s) s"; Shot "$label-gone"; return } else { continue } }
    if (-not $seen -and ($p | Where-Object MainWindowHandle -ne 0)) { $seen = $s; "$label first window after $([math]::Round($s,1)) s" | Tee-Object -Append out/result.txt }
    if ($marks.Count -and $s -ge $marks[0]) { Shot "$label-$($marks[0])s"; $marks = @($marks | Select-Object -Skip 1) }
  }
  $a = (Get-Process Munu | Measure-Object CPU -Sum).Sum; Start-Sleep 20; $b = (Get-Process Munu | Measure-Object CPU -Sum).Sum
  $mb = [int]((Get-Process Munu | Measure-Object WorkingSet64 -Sum).Sum / 1MB)
  Say $true "$label alive after $seconds s, memory $mb MB, idle processor $([math]::Round(($b-$a)/20*100,1)) % of one core"
  Shot "$label-end"
  $hung = Get-Process Munu | Where-Object { -not $_.Responding }
  Say (-not $hung) "$label answers Windows"
}

# 1. a fresh install of the newest version
Install (Get-Setup $new)
Say (Test-Path $exe) 'the program is where it should be'
Run-Check '--version'; Run-Check '--selftest'
Watch-App 'fresh' 90
# 2. started twice: one Munu, not two
$n1 = (Get-Process Munu).Count; Start-Process $exe; Start-Sleep 12; $n2 = (Get-Process Munu).Count
Say ($n2 -le $n1) "started a second time: $n1 processes, then $n2"
Shot 'second-start'
# 3. installed again over the running app, as an update does
Install "Munu-$new-windows-x64-setup.exe"
Watch-App 'again' 40
# 4. removed
$un = Get-ChildItem "$env:LOCALAPPDATA\Programs\Munu\unins*.exe" | Select-Object -First 1
$p = Start-Process $un.FullName -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART' -Wait -PassThru; Start-Sleep 5
Say ($p.ExitCode -eq 0) "uninstall exit $($p.ExitCode)"
Say (-not (Get-Process Munu -ErrorAction SilentlyContinue)) 'nothing of Munu still runs'
$left = Get-ChildItem "$env:LOCALAPPDATA\Programs\Munu" -Recurse -File -ErrorAction SilentlyContinue
Say (-not $left) "files left behind: $($left.Count) $($left | Select-Object -First 5 -ExpandProperty Name)"
$run = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -ErrorAction SilentlyContinue
Say (-not ($run.PSObject.Properties.Name -match 'Munu')) 'no start entry left behind'
# 5. from an older version to the newest one, while it runs
if ($old) {
  $env:MUNU_HOME = Join-Path $env:RUNNER_TEMP 'updated'
  Install (Get-Setup $old); Start-Process $exe; Start-Sleep 30; Shot 'old'
  Install "Munu-$new-windows-x64-setup.exe"
  Run-Check '--version'
  Watch-App 'updated' 40
}
Copy-Item -Recurse -ErrorAction SilentlyContinue "$env:RUNNER_TEMP\Մունու é 用户\munu\logs" out/logs
Get-ChildItem $env:RUNNER_TEMP -Recurse -Filter *.log -ErrorAction SilentlyContinue | Where-Object FullName -match 'munu|updated' | ForEach-Object { Copy-Item $_.FullName "out/$($_.Directory.Name)-$($_.Name)" -ErrorAction SilentlyContinue }
Get-WinEvent -FilterHashtable @{LogName='Application'; Level=2; StartTime=(Get-Date).AddMinutes(-30)} -ErrorAction SilentlyContinue | Where-Object Message -match 'Munu' | Select-Object -First 5 -ExpandProperty Message | Add-Content out/result.txt
Get-Content out/result.txt
exit $fail
