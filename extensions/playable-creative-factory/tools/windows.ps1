# windows.ps1: liet ke cua so top-level (ke ca cua so an) cua tien trinh Cocos / Edge / Chrome, de chan doan
# "cua so thua trong Alt+Tab". Chi doc, khong dong / giet gi.
#   powershell -NoProfile -ExecutionPolicy Bypass -File .pcf/tools/windows.ps1 [-Pattern 'Cocos|msedge|Playable'] [-All]
# Cot: Proc (ten tien trinh, DEAD = tien trinh da chet), Vis (hien), Cloak (bi DWM che), Title.
# Cua so Alt+Tab hien nhung KHONG co o day (hoac tieu de khac han) = muc "ma" Explorer con giu: xem muc "Su co" cua skill.
# File nay co y viet khong dau: PowerShell 5.1 doc file khong BOM theo bang ma cu, tieng Viet co dau se hong.
param([string]$Pattern = 'Cocos|msedge|chrome|Edge|Playable', [switch]$All)
Add-Type @"
using System; using System.Text; using System.Runtime.InteropServices;
public class PcfWin { public delegate bool P(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] public static extern bool EnumWindows(P p, IntPtr l);
 [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr h, int a, out int v, int s); }
"@
$procs = @{}; Get-Process | ForEach-Object { $procs[[int]$_.Id] = $_.ProcessName }
$rows = New-Object System.Collections.ArrayList
[PcfWin]::EnumWindows({ param($h, $l)
  $t = New-Object Text.StringBuilder 300; [void][PcfWin]::GetWindowTextW($h, $t, 300)
  if ($t.Length -gt 0) {
    $p = 0; [void][PcfWin]::GetWindowThreadProcessId($h, [ref]$p); $cl = 0; [void][PcfWin]::DwmGetWindowAttribute($h, 14, [ref]$cl, 4)
    $n = $procs[[int]$p]; if (-not $n) { $n = 'DEAD' }
    [void]$rows.Add([pscustomobject]@{ Proc = $n; PID = $p; Vis = [PcfWin]::IsWindowVisible($h); Cloak = $cl; Title = $t.ToString().Substring(0, [Math]::Min(70, $t.Length)) })
  }
  $true }, [IntPtr]::Zero) | Out-Null
$sel = if ($All) { $rows } else { $rows | Where-Object { $_.Proc -match $Pattern -or $_.Title -match $Pattern } }
"Cua so co tieu de: $($rows.Count) | khop '$Pattern': $(@($sel).Count)"
$sel | Where-Object { $_.Title -notmatch '^(Default IME|MSCTFIME UI)$' } | Sort-Object Proc, PID | Format-Table -AutoSize
