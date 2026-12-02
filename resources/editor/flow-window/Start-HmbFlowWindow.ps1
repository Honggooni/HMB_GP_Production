param([int] $EditorProcessId = 0)
$ErrorActionPreference = 'Stop'
try {
    if (-not [Environment]::Is64BitProcess -or [Threading.Thread]::CurrentThread.GetApartmentState() -ne 'STA') {
        throw 'This viewer requires a 64-bit STA process.'
    }
    $core = Join-Path $PSScriptRoot 'Microsoft.Web.WebView2.Core.dll'
    $forms = Join-Path $PSScriptRoot 'Microsoft.Web.WebView2.WinForms.dll'
    Add-Type -AssemblyName System.Windows.Forms,System.Drawing,System.Web.Extensions
    Add-Type -Path $core
    Add-Type -Path $forms
    Add-Type -Path (Join-Path $PSScriptRoot 'HmbFlowWindow.cs') -ReferencedAssemblies @(
        'System.dll','System.Core.dll','System.Drawing.dll','System.Windows.Forms.dll','System.Web.Extensions.dll',
        $core,$forms
    )
    $map = Join-Path (Split-Path -Parent $PSScriptRoot) 'hmb-flow-map.html'
    [HmbFlowViewer]::Run($PSScriptRoot, $map, $EditorProcessId)
} catch {
    [Console]::Out.WriteLine('{"ready":false,"reason":"viewer_unavailable"}')
    exit 1
}
