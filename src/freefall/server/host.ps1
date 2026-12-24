# One hidden Windows PowerShell that talks to programs which offer themselves
# to others (COM): Explorer, Word, Excel. Requests come as JSON, one a line;
# only the functions written here can be asked for, and what the user said is
# always an argument, never code.
$ErrorActionPreference = 'Stop'
$utf8 = New-Object Text.UTF8Encoding $false
$in = New-Object IO.StreamReader([Console]::OpenStandardInput(), $utf8)
$out = New-Object IO.StreamWriter([Console]::OpenStandardOutput(), $utf8)
$out.AutoFlush = $true
$fns = @{}

function Shell { if (-not $script:sh) { $script:sh = New-Object -ComObject Shell.Application }; $script:sh }

function ExplorerWindow($handle) {
    foreach ($w in (Shell).Windows()) {
        if ($w -and "$($w.FullName)" -like '*\explorer.exe' -and (-not $handle -or [int64]$w.HWND -eq [int64]$handle)) { return $w }
    }
    throw 'no_explorer'
}

$fns['explorer.look'] = { param($a)
    $w = ExplorerWindow $a.handle; $d = $w.Document
    @{ handle = [int64]$w.HWND; sort = "$($d.SortColumns)"; folder = "$($d.Folder.Self.Path)"; selected = @($d.SelectedItems() | ForEach-Object { "$($_.Path)" }) }
}
$fns['explorer.select'] = { param($a)
    $w = ExplorerWindow $a.handle; $d = $w.Document; $how = 1 + 4 + 8 + 16; $n = 0
    foreach ($name in $a.names) {
        $item = $d.Folder.ParseName($name)
        if ($item) { $d.SelectItem($item, $how); $how = 1; $n++ }
    }
    $n
}
$fns['explorer.go'] = { param($a) (ExplorerWindow $a.handle).Navigate2($a.path); $true }
$fns['explorer.sort'] = { param($a) $d = (ExplorerWindow $a.handle).Document; $d.SortColumns = $a.by; "$($d.SortColumns)" }
$fns['explorer.view'] = { param($a)
    $d = (ExplorerWindow $a.handle).Document
    $d.CurrentViewMode = [int]$a.mode
    if ($a.size) { $d.IconSize = [int]$a.size }
    $d.CurrentViewMode
}
$fns['bin.restore'] = { param($a)
    $n = 0
    foreach ($item in @((Shell).Namespace(10).Items())) {
        $from = Join-Path "$($item.ExtendedProperty('System.Recycle.DeletedFrom'))" "$($item.Name)"
        foreach ($path in $a.paths) {
            if ($from -eq $path -or ($path.StartsWith($from) -and [IO.Path]::GetExtension($path) -and $path.Length - $from.Length -le 6)) { $item.InvokeVerb('undelete'); $n++; break }
        }
    }
    $n
}

# --- Excel and Word -------------------------------------------------------
# Office answers in the language of this thread; numbers and formulas are
# written the English way.
[Threading.Thread]::CurrentThread.CurrentCulture = [Globalization.CultureInfo]::GetCultureInfo('en-US')
$none = [Type]::Missing
$taken = New-Object Collections.ArrayList  # what "undo" takes back, the last one at the end

# The program behind a window: the one in front when it is the right kind, else
# the first there is. Excel tells Windows of itself only after a while.
function Office($id) {
    if (-not ('Freefall.Native' -as [type])) {
        Add-Type -TypeDefinition @'
using System; using System.Text; using System.Runtime.InteropServices;
namespace Freefall {
  public static class Native {
    delegate bool Each(IntPtr w, IntPtr p);
    [DllImport("user32.dll")] static extern bool EnumWindows(Each f, IntPtr p);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr w, Each f, IntPtr p);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr w, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr w);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr w, uint id, ref Guid iid, [MarshalAs(UnmanagedType.IDispatch)] out object o);
    static string Class(IntPtr w) { var s = new StringBuilder(80); GetClassName(w, s, 80); return s.ToString(); }
    static object Of(IntPtr top, string inner) {
      object found = null;
      EnumChildWindows(top, (w, p) => {
        if (Class(w) != inner) return true;
        var iid = new Guid("00020400-0000-0000-C000-000000000046"); object o;
        if (AccessibleObjectFromWindow(w, 0xFFFFFFF0, ref iid, out o) != 0 || o == null) return true;
        found = o; return false;
      }, IntPtr.Zero);
      return found;
    }
    public static object Find(string outer, string inner) {
      var front = GetForegroundWindow();
      if (Class(front) == outer) { var o = Of(front, inner); if (o != null) return o; }
      object found = null;
      EnumWindows((w, p) => { if (Class(w) != outer || !IsWindowVisible(w)) return true; found = Of(w, inner); return found == null; }, IntPtr.Zero);
      return found;
    }
  }
}
'@
    }
    $w = if ($id -eq 'Excel') { [Freefall.Native]::Find('XLMAIN', 'EXCEL7') } else { [Freefall.Native]::Find('OpusApp', '_WwG') }
    if ($w) { return $w.Application }
    try { [Runtime.InteropServices.Marshal]::GetActiveObject("$id.Application") } catch { throw 'not_open' }
}
function Excel {
    $x = Office 'Excel'
    if (-not $x.ActiveWorkbook) { throw 'no_document' }
    if (-not $x.Ready) { throw 'busy' }
    $x
}
function Cells($x, $at) {
    if (-not $at -or $at -eq 'selection') {
        $s = $x.Selection
        if (-not $s.Address) { throw 'no_cells' }
        return , $s
    }
    , $x.ActiveSheet.Range("$at")
}
# A place is shown when it can be; what was written stays either way.
function Show($x, $r) { try { [void]$x.Goto($r, $false) } catch { } }
function At($r) { "$($r.Address($false, $false))" }
function Region($x, $at) {
    if ($at) { $r = Cells $x $at } else { $r = $x.ActiveCell }
    if ($r.Count -gt 1) { return , $r }
    if ($r.ListObject) { return , $r.ListObject.Range }
    $area = $r.CurrentRegion
    if ($area.Count -le 1) { $area = $x.ActiveSheet.UsedRange }
    , $area
}
function Texts($r, $rows, $columns) {
    $out = @()
    $n = [Math]::Min($r.Rows.Count, $rows); $m = [Math]::Min($r.Columns.Count, $columns)
    for ($i = 1; $i -le $n; $i++) {
        $row = @(); for ($j = 1; $j -le $m; $j++) { $row += "$($r.Cells.Item($i, $j).Text)" }
        $out += , $row
    }
    , $out
}
function Letter($n) { $s = ''; while ($n -gt 0) { $r = ($n - 1) % 26; $s = [char](65 + $r) + $s; $n = [Math]::Floor(($n - 1) / 26) }; $s }

$fns['excel.look'] = { param($a)
    $x = Excel; $ws = $x.ActiveSheet; $cell = $x.ActiveCell
    if (-not $cell) { throw 'no_cells' }
    $region = Region $x $null; $m = [Math]::Min($region.Columns.Count, 26)
    $heads = @(); for ($j = 1; $j -le $m; $j++) { $heads += @{ column = (Letter ($region.Column + $j - 1)); name = "$($region.Cells.Item(1, $j).Text)" } }
    $look = @{
        title = "$($x.Caption)"; book = "$($x.ActiveWorkbook.Name)"; sheet = "$($ws.Name)"; sheets = @($x.ActiveWorkbook.Sheets | ForEach-Object { "$($_.Name)" })
        cell = (At $cell); text = "$($cell.Text)"; formula = "$($cell.Formula)"; selected = "$(try { At $x.Selection } catch { '' })"
        region = (At $region); used = (At $ws.UsedRange); heads = $heads; rows = (Texts $region 6 12); filtered = [bool]$ws.FilterMode; undo = $taken.Count
    }
    $look
}
$fns['excel.sums'] = { param($a)
    $x = Excel; $r = Cells $x $a.at; $f = $x.WorksheetFunction
    $n = [int]$f.Count($r)
    $o = @{ at = (At $r); numbers = $n; filled = [int]$f.CountA($r) }
    if ($n) { $o.sum = [double]$f.Sum($r); $o.average = [double]$f.Average($r); $o.max = [double]$f.Max($r); $o.min = [double]$f.Min($r) }
    $o
}

function KeepWords($r) {
    $ws = $r.Worksheet; $at = At $r; $was = $r.Formula
    { $ws.Range($at).Formula = $was }.GetNewClosure()
}
$looks = @(@('Interior', 'Color'), @('Font', 'Color'), @('Font', 'Bold'), @('Font', 'Italic'), @('Font', 'Underline'), @('Font', 'Size'), @('Font', 'Name'), @('', 'NumberFormat'), @('', 'HorizontalAlignment'), @('', 'WrapText'))
function KeepLook($r) {
    $ws = $r.Worksheet; $parts = @()
    if ($r.Count -le 400) { $each = @($r.Cells) } else { $each = New-Object Collections.ArrayList; [void]$each.Add($r) }
    foreach ($c in $each) {
        $was = @{ at = (At $c); plain = ("$($c.Interior.ColorIndex)" -eq '-4142') }
        foreach ($l in $looks) { $was["$($l[0]).$($l[1])"] = if ($l[0]) { $c.($l[0]).($l[1]) } else { $c.($l[1]) } }
        $parts += $was
    }
    $looks = $script:looks
    {
        foreach ($was in $parts) {
            $c = $ws.Range($was.at)
            foreach ($l in $looks) {
                $v = $was["$($l[0]).$($l[1])"]
                if ($null -eq $v -or $v -is [DBNull]) { continue }
                if ($l[0]) { $c.($l[0]).($l[1]) = $v } else { $c.($l[1]) = $v }
            }
            if ($was.plain) { $c.Interior.ColorIndex = -4142 }
        }
    }.GetNewClosure()
}
function Colour($hex) { $v = [Convert]::ToInt32("$hex".TrimStart('#'), 16); (($v -band 255) -shl 16) -bor ($v -band 0xFF00) -bor ($v -shr 16) }

$formats = @{ number = '#,##0.00'; whole = '#,##0'; percent = '0%'; euro = '#,##0.00 [$€-40C]'; dollar = '$#,##0.00'; pound = '[$£-809]#,##0.00'; date = 'dd/mm/yyyy'; time = 'hh:mm'; text = '@'; general = 'General' }
$charts = @{ column = 51; bar = 57; line = 4; pie = 5; area = 1; scatter = -4169; doughnut = -4120 }

$bad = New-Object Collections.ArrayList
function Errors($r) {
    if ($r.Count -gt 600) { return }
    foreach ($c in $r.Cells) { $t = "$($c.Text)"; if ($t -match '^#[A-Z]') { [void]$bad.Add("$(At $c) ($t)") } }
}
$xl = @{}
$xl['select'] = { param($x, $o) $r = Cells $x $o.at; [void]$x.Goto($r, $false); $null }
$xl['put'] = { param($x, $o)
    $rows = @($o.values); $n = $rows.Count; $m = 1
    foreach ($row in $rows) { $m = [Math]::Max($m, @($row).Count) }
    $first = Cells $x $o.at; $r = $first.Cells.Item(1, 1).Resize($n, $m)
    $keep = KeepWords $r; $keepLook = $null
    $all = New-Object 'object[,]' $n, $m
    for ($i = 0; $i -lt $n; $i++) { $row = @($rows[$i]); for ($j = 0; $j -lt $m; $j++) { $all[$i, $j] = if ($j -lt $row.Count) { $row[$j] } else { $null } } }
    $blank = ([int]$x.WorksheetFunction.CountA($r) -eq 0)
    $r.Formula = $all
    if ($blank -and $n -gt 1) { [void]$r.EntireColumn.AutoFit() }
    Show $x $r
    Errors $r
    $keep
}
$xl['fill'] = { param($x, $o)
    $from = Cells $x $o.at; $to = Cells $x $o.to; $keep = KeepWords $to
    [void]$from.AutoFill($to, 0); Errors $to; $keep
}
$xl['clear'] = { param($x, $o) $r = Cells $x $o.at; $keep = KeepWords $r; [void]$r.ClearContents(); $keep }
$xl['format'] = { param($x, $o)
    $r = Cells $x $o.at
    if ($r.Count -gt 100000) { $r = $x.Intersect($r, $x.ActiveSheet.UsedRange) }
    $keep = KeepLook $r
    if ($null -ne $o.bold) { $r.Font.Bold = [bool]$o.bold }
    if ($null -ne $o.italic) { $r.Font.Italic = [bool]$o.italic }
    if ($null -ne $o.underline) { $r.Font.Underline = $(if ($o.underline) { 2 } else { -4142 }) }
    if ($o.size) { $r.Font.Size = [double]$o.size }
    if ($o.font) { $r.Font.Name = "$($o.font)" }
    if ($o.color) { $r.Font.Color = (Colour $o.color) }
    if ($o.fill -eq 'none') { $r.Interior.ColorIndex = -4142 } elseif ($o.fill) { $r.Interior.Color = (Colour $o.fill) }
    if ($o.number) { $r.NumberFormat = $formats["$($o.number)"] }
    if ($o.align) { $r.HorizontalAlignment = @{ left = -4131; center = -4108; right = -4152 }["$($o.align)"] }
    if ($null -ne $o.wrap) { $r.WrapText = [bool]$o.wrap }
    if ($o.number) { [void]$r.EntireColumn.AutoFit() }
    $keep
}
$xl['fit'] = { param($x, $o) if ($o.at) { $r = Cells $x $o.at } else { $r = $x.ActiveSheet.UsedRange }; [void]$r.EntireColumn.AutoFit(); {} }
$xl['border'] = { param($x, $o) $r = Region $x $o.at; $r.Borders.LineStyle = 1; { $r.Borders.LineStyle = -4142 }.GetNewClosure() }
$xl['sort'] = { param($x, $o)
    $r = Region $x $o.at; $ws = $x.ActiveSheet; $keep = KeepWords $r
    $key = $x.Intersect($r, $ws.Range("$($o.by):$($o.by)"))
    if (-not $key) { throw "no column $($o.by) in the table" }
    $s = $ws.Sort; $s.SortFields.Clear()
    [void]$s.SortFields.Add($key, 0, $(if ($o.down) { 2 } else { 1 }))
    $s.SetRange($r); $s.Header = $(if ($o.heads -eq $false) { 2 } else { 1 }); $s.Apply(); $s.SortFields.Clear()
    $keep
}
$xl['filter'] = { param($x, $o)
    $r = Region $x $o.at; $ws = $x.ActiveSheet
    $field = $ws.Range("$($o.by)1").Column - $r.Column + 1
    if ($field -lt 1 -or $field -gt $r.Columns.Count) { throw "no column $($o.by) in the table" }
    $had = $ws.AutoFilterMode
    if ($o.above -ne $null -and $o.below -ne $null) { [void]$r.AutoFilter($field, ">$($o.above)", 1, "<$($o.below)") }
    elseif ($null -ne $o.above) { [void]$r.AutoFilter($field, ">$($o.above)") }
    elseif ($null -ne $o.below) { [void]$r.AutoFilter($field, "<$($o.below)") }
    elseif ($null -ne $o.has) { [void]$r.AutoFilter($field, "=*$($o.has)*") }
    else { [void]$r.AutoFilter($field, "=$($o.is)") }
    { if ($ws.FilterMode) { $ws.ShowAllData() }; if (-not $had) { $ws.AutoFilterMode = $false } }.GetNewClosure()
}
$xl['unfilter'] = { param($x, $o) $ws = $x.ActiveSheet; if ($ws.FilterMode) { $ws.ShowAllData() }; {} }
$xl['insert'] = { param($x, $o)
    $ws = $x.ActiveSheet; $r = Cells $x $o.at; $n = [Math]::Max(1, [int]$o.count)
    # Assigned in each branch: the value of an "if" would be taken apart into cells.
    if ($o.what -eq 'column') { $lines = $r.Cells.Item(1, 1).EntireColumn.Resize($none, $n) } else { $lines = $r.Cells.Item(1, 1).EntireRow.Resize($n) }
    $at = At $lines; [void]$lines.Insert(); { [void]$ws.Range($at).Delete() }.GetNewClosure()
}
$xl['remove'] = { param($x, $o)
    $ws = $x.ActiveSheet; $r = Cells $x $o.at
    if ($o.what -eq 'column') { $lines = $r.EntireColumn } else { $lines = $r.EntireRow }
    $at = At $lines; $part = $x.Intersect($lines, $ws.UsedRange); $words = $null; $look = $null
    if ($part) { $words = KeepWords $part; if ($part.Count -le 400) { $look = KeepLook $part } }
    [void]$lines.Delete()
    { [void]$ws.Range($at).Insert(); if ($words) { & $words }; if ($look) { & $look } }.GetNewClosure()
}
$xl['chart'] = { param($x, $o)
    $ws = $x.ActiveSheet; $r = Region $x $o.at; $used = $ws.UsedRange
    $shape = $ws.Shapes.AddChart2(-1, $charts["$($o.kind)"], $used.Left + $used.Width + 24, $r.Top + 6, 440, 270)
    $shape.Chart.SetSourceData($r)
    if ($o.title) { $shape.Chart.HasTitle = $true; $shape.Chart.ChartTitle.Text = "$($o.title)" }
    { $shape.Delete() }.GetNewClosure()
}
$xl['table'] = { param($x, $o)
    $ws = $x.ActiveSheet; $r = Region $x $o.at
    if ($r.ListObject) { return {} }
    $list = $ws.ListObjects.Add(1, $r, $none, 1); [void]$r.EntireColumn.AutoFit()
    { $list.TableStyle = ''; $list.Unlist() }.GetNewClosure()
}
$xl['sheet'] = { param($x, $o)
    $wb = $x.ActiveWorkbook; $was = $x.ActiveSheet
    if ($o.how -eq 'go') { $wb.Sheets.Item("$($o.name)").Activate(); return { $was.Activate() }.GetNewClosure() }
    if ($o.how -eq 'rename') { $old = $was.Name; $was.Name = "$($o.name)"; return { $was.Name = $old }.GetNewClosure() }
    $new = $wb.Worksheets.Add($none, $was)
    if ($o.name) { $new.Name = "$($o.name)" }
    { $new.Application.DisplayAlerts = $false; try { $new.Delete() } finally { $was.Application.DisplayAlerts = $true }; $was.Activate() }.GetNewClosure()
}
$xl['freeze'] = { param($x, $o)
    $w = $x.ActiveWindow; $rows = [int]$o.rows; $columns = [int]$o.columns
    $w.FreezePanes = $false; $w.ScrollRow = 1; $w.ScrollColumn = 1
    if ($rows -or $columns) { $w.SplitRow = $rows; $w.SplitColumn = $columns; $w.FreezePanes = $true } else { $w.SplitRow = 0; $w.SplitColumn = 0 }
    { $w.FreezePanes = $false; $w.SplitRow = 0; $w.SplitColumn = 0 }.GetNewClosure()
}

function Back($steps) { for ($i = $steps.Count - 1; $i -ge 0; $i--) { if ($steps[$i]) { [void](& $steps[$i]) } } }

$fns['excel.do'] = { param($a)
    $x = Excel; $steps = New-Object Collections.ArrayList; $bad.Clear()
    foreach ($o in @($a.ops)) {
        $do = $xl["$($o.do)"]
        if (-not $do) { throw 'unknown_request' }
        try { $undo = & $do $x $o; if ($undo) { [void]$steps.Add(@($undo)[-1]) } }
        catch { $why = $_.Exception.Message; try { Back $steps } catch { }; throw "$($o.do): $why" }
    }
    if ($steps.Count) { [void]$taken.Add(@{ steps = $steps; app = 'Excel' }); while ($taken.Count -gt 15) { $taken.RemoveAt(0) } }
    @{ selected = "$(try { At $x.Selection } catch { '' })"; undo = $taken.Count; bad = @($bad) }
}
$fns['office.undo'] = { param($a)
    if (-not $taken.Count) { throw 'nothing' }
    $last = $taken[$taken.Count - 1]; $taken.RemoveAt($taken.Count - 1)
    if ($last.app -eq 'Word') { [void]$last.doc.Undo(1) } else { Back $last.steps }
    $taken.Count
}
$fns['excel.value'] = { param($a)
    $x = Excel; $v = $x.ActiveSheet.Evaluate("$($a.formula)")
    if ($v -is [__ComObject]) { $v = $v.Cells.Item(1, 1).Value2 }
    if ($v -is [array]) { $v = @($v)[0] }
    # Errors of Excel arrive as these numbers.
    if ($v -is [int] -and $v -le -2146826200 -and $v -ge -2146826300) { return @{ error = $v } }
    @{ value = $v }
}

$out.WriteLine('{"ready":true}')
while ($null -ne ($line = $in.ReadLine())) {
    $q = $null
    try {
        $q = $line | ConvertFrom-Json
        $fn = $fns["$($q.fn)"]
        if (-not $fn) { throw 'unknown_request' }
        $value = & $fn $q.args
        $reply = @{ id = $q.id; ok = $true; value = $value }
    }
    catch { $reply = @{ id = $(if ($q) { $q.id } else { 0 }); ok = $false; error = "$($_.Exception.Message)" } }
    $out.WriteLine(($reply | ConvertTo-Json -Depth 8 -Compress))
}
