param([string] $LibraryRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path)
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
$script:preferred = ''
$script:passed = 0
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
[pscustomobject]@{passed=$script:passed;scope='production placement methods with modeled display topologies'} | ConvertTo-Json -Compress
