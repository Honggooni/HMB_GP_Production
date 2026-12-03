param(
    [string] $LibraryRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path,
    [string] $ReopenFrom
)
$ErrorActionPreference = 'Stop'
$sdk = Join-Path $LibraryRoot 'resources/editor/flow-window'
$core = Join-Path $sdk 'Microsoft.Web.WebView2.Core.dll'
$forms = Join-Path $sdk 'Microsoft.Web.WebView2.WinForms.dll'
Add-Type -AssemblyName System.Windows.Forms,System.Drawing,System.Web.Extensions
Add-Type -Path $core
Add-Type -Path $forms
Add-Type -Path (Join-Path $sdk 'HmbFlowWindow.cs') -ReferencedAssemblies @(
    'System.dll','System.Core.dll','System.Drawing.dll','System.Windows.Forms.dll','System.Web.Extensions.dll',$core,$forms
)
$static = [Reflection.BindingFlags]'Static,NonPublic'
$pick = [HmbFlowViewer].GetMethod('SelectDisplay',$static)
$bounds = [HmbFlowViewer].GetMethod('CenteredBounds',$static)
$memoryType = [HmbFlowViewer].GetNestedType('PlacementMemory',[Reflection.BindingFlags]'NonPublic')
$load = $memoryType.GetMethod('Load',[Reflection.BindingFlags]'Static,Public,NonPublic')
$instance = [Reflection.BindingFlags]'Instance,Public,NonPublic'
$save = $memoryType.GetMethod('Save',$instance)
$resolve = $memoryType.GetMethod('Resolve',$instance)
$script:preferred = ''
$script:passed = 0
function Assert-Resolved($Memory,[string[]]$Ids,[int]$Owner,[int]$Primary,[int]$Expected,[int]$Automatic) {
    $values=[object[]]::new(4)
    $values[0]=$Ids; $values[1]=$Owner; $values[2]=$Primary; $values[3]=0
    $selected=$resolve.Invoke($Memory,$values)
    if ($selected -ne $Expected -or $values[3] -ne $Automatic) {
        throw "Displays [$Ids]: expected selected/automatic $Expected/$Automatic, received $selected/$($values[3])"
    }
    $script:passed++
}
function Assert-Geometry($Memory,[string]$Id,[Drawing.Rectangle]$Expected) {
    if (!$Memory.Bounds.ContainsKey($Id) -or !$Expected.Equals($Memory.Bounds[$Id])) {
        throw "Stored geometry for $Id differs from $Expected"
    }
    $script:passed++
}
function Assert-EmptyPlacement([string]$Path) {
    $record=$load.Invoke($null,[object[]]@($Path))
    if ($null -eq $record -or $record.PreferredDisplay -or $record.ManualDisplay -or
        $record.ManualContext -or $record.MaximizedDisplay -or $record.Bounds.Count -ne 0) {
        throw 'A missing or damaged state must start with a fresh placement.'
    }
    $script:passed++
}
$main='display-main'
$sub='display-sub'
$mainBounds=[Drawing.Rectangle]::new(80,75,960,640)
$subBounds=[Drawing.Rectangle]::new(125,160,1180,710)
if ($ReopenFrom) {
    $restored=$load.Invoke($null,[object[]]@($ReopenFrom))
    if ($restored.PreferredDisplay -cne $sub -or $restored.ManualDisplay -cne $sub -or
        $restored.ManualContext -cne $sub -or $restored.MaximizedDisplay -cne $sub) {
        throw 'The new process did not restore the monitor or maximized preference.'
    }
    $script:passed++
    Assert-Geometry $restored $main $mainBounds
    Assert-Geometry $restored $sub $subBounds
    Assert-Resolved $restored @($sub,$main) 1 1 0 0
    [pscustomobject]@{passed=$script:passed;pid=$PID} | ConvertTo-Json -Compress
    return
}
function Assert-Display([string[]]$Ids, [int]$Owner, [int]$Primary, [int]$Expected, [string]$Remembered) {
    $values = [object[]]::new(4)
    $values[0]=$Ids; $values[1]=$Owner; $values[2]=$Primary; $values[3]=$script:preferred
    $actual = $pick.Invoke($null,$values)
    if ($actual -ne $Expected -or $values[3] -cne $Remembered) {
        throw "Display selection ($Ids) returned index $actual and preference $($values[3])"
    }
    $script:preferred=$values[3]
    $script:passed++
}
function Assert-Rectangle([int[]]$Area,[uint32]$DpiX,[uint32]$DpiY,[int[]]$Expected) {
    $areaRect = [Drawing.Rectangle]::new($Area[0],$Area[1],$Area[2],$Area[3])
    $expectedRect = [Drawing.Rectangle]::new($Expected[0],$Expected[1],$Expected[2],$Expected[3])
    $actual = $bounds.Invoke($null,[object[]]@($areaRect,$DpiX,$DpiY))
    if(!$actual.Equals($expectedRect)) { throw "Expected $expectedRect and received $actual" }
    $script:passed++
}
Assert-Display @('monitor-a') 0 0 0 ''
Assert-Display @('monitor-a','monitor-b') 0 0 1 'monitor-b'
Assert-Display @('monitor-a') 0 0 0 'monitor-b'
Assert-Display @('monitor-a','monitor-c') 0 0 1 'monitor-b'
Assert-Display @('monitor-c','monitor-a','monitor-b') 1 1 2 'monitor-b'
Assert-Display @('monitor-b','monitor-a') 0 1 1 'monitor-b'
$script:preferred=''
Assert-Display @('monitor-a','monitor-b') 1 0 0 'monitor-a'
Assert-Display @() -1 -1 -1 'monitor-a'
Assert-Rectangle @(0,0,3840,2080) 192 192 @(500,170,2840,1740)
Assert-Rectangle @(-1920,0,1920,1040) 96 96 @(-1670,85,1420,870)
Assert-Rectangle @(0,-1200,1600,1160) 120 120 @(0,-1164,1600,1088)
Assert-Rectangle @(-1280,-1024,1280,984) 144 144 @(-1280,-1024,1280,984)
$fit = [HmbFlowViewer].GetMethod('FitRememberedBounds',$static)
foreach ($case in @(
    @{Area=@(3840,0,3840,2160);Relative=@(140,250,1350,900);Expected=@(3980,250,1350,900)},
    @{Area=@(-1280,-900,1280,860);Relative=@(880,790,1000,660);Expected=@(-1000,-700,1000,660)},
    @{Area=@(0,40,800,560);Relative=@(-42,-12,1460,870);Expected=@(0,40,800,560)}
)) {
    $rects=@(foreach($dims in @($case.Area,$case.Relative,$case.Expected)) {
        [Drawing.Rectangle]::new($dims[0],$dims[1],$dims[2],$dims[3])
    })
    if(!$fit.Invoke($null,[object[]]@($rects[0],$rects[1])).Equals($rects[2])) { throw 'Manual Flow bounds were not restored inside the monitor work area.' }
    $script:passed++
}
$state=[IO.Path]::Combine([IO.Path]::GetTempPath(),('hmb-flow-placement-'+[Guid]::NewGuid().ToString('N')+'.json'))
try {
    Assert-EmptyPlacement $state
    $single=[Activator]::CreateInstance($memoryType,$true)
    $single.ManualDisplay=$main; $single.ManualContext=$main
    $single.Bounds[$main]=$mainBounds
    Assert-Resolved $single @($main) 0 0 0 0
    [void]$save.Invoke($single,[object[]]@($state))
    $single=$load.Invoke($null,[object[]]@($state))
    Assert-Resolved $single @($main) 0 0 0 0
    Assert-Geometry $single $main $mainBounds
    Assert-Resolved $single @($main,$sub) 0 0 1 1

    $record=[Activator]::CreateInstance($memoryType,$true)
    $record.PreferredDisplay=$sub; $record.ManualDisplay=$sub; $record.ManualContext=$sub
    $record.MaximizedDisplay=$sub
    $record.Bounds[$main]=$mainBounds
    $record.Bounds[$sub]=$subBounds
    Assert-Resolved $record @($main,$sub) 0 0 1 1
    Assert-Resolved $record @($main) 0 0 0 0
    # Closing on a temporary fallback must preserve the missing monitor for the next process.
    [void]$save.Invoke($record,[object[]]@($state))
    $hostExe=[Diagnostics.Process]::GetCurrentProcess().MainModule.FileName
    $childResult=& $hostExe -NoProfile -NonInteractive -STA -File $PSCommandPath -LibraryRoot $LibraryRoot -ReopenFrom $state
    if ($LASTEXITCODE -ne 0) { throw 'The isolated reopen process failed.' }
    $receipt=$childResult | ConvertFrom-Json
    if ($receipt.pid -eq $PID -or $receipt.passed -ne 4) { throw 'Invalid separate-process placement result.' }
    $script:passed+=$receipt.passed
    $restored=$load.Invoke($null,[object[]]@($state))
    Assert-Resolved $restored @($main,'temporary-display') 0 0 1 1
    Assert-Resolved $restored @($sub,$main) 1 1 0 0
    # The reattached monitor moved to the left and its taskbar reduced the work area.
    $area=[Drawing.Rectangle]::new(-1000,-900,1000,700)
    $clamped=$fit.Invoke($null,[object[]]@($area,$restored.Bounds[$sub]))
    if (!$clamped.Equals($area)) { throw 'Restored Flow escaped the changed work area.' }
    Assert-Geometry $restored $sub $subBounds
    $script:passed++
    $restored.ManualDisplay=$main; $restored.ManualContext=$sub
    Assert-Resolved $restored @($main,$sub) 0 0 0 1

    [IO.File]::WriteAllText($state,'{"broken":')
    Assert-EmptyPlacement $state
    [IO.File]::WriteAllText($state,'null')
    Assert-EmptyPlacement $state
} finally {
    if ([IO.File]::Exists($state)) { Remove-Item -LiteralPath $state }
}
[pscustomobject]@{passed=$script:passed;scope='native placement, modeled display topologies and separate-process persistence'} | ConvertTo-Json -Compress
