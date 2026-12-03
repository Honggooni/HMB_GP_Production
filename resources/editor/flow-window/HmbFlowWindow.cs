using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// The engine owns the pipe. This window owns only a read-only copy of the map.
public sealed class HmbFlowViewer : Form
{
    private readonly WebView2 browser = new WebView2();
    private readonly System.Windows.Forms.Timer displayTimer = new System.Windows.Forms.Timer();
    private readonly string mapFile;
    private readonly IntPtr editor;
    private readonly object inbox = new object();
    private readonly Dictionary<string,Rectangle> manualBounds = new Dictionary<string,Rectangle>(StringComparer.OrdinalIgnoreCase);
    private string latest, preferredDisplay = "";
    private string lastTarget = "", manualDisplay = "";
    private bool drainQueued, ready, ending, repositionWhenRestored, sizing, displayChangedWhileSizing;

    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool IsWindow(IntPtr handle);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr handle, out uint pid);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int w, int h, uint flags);
    [DllImport("shcore.dll")] static extern int GetDpiForMonitor(IntPtr monitor, int type, out uint horizontal, out uint vertical);
    [DllImport("user32.dll")] static extern IntPtr MonitorFromPoint(Point point, uint flags);

    private HmbFlowViewer(string map, int editorPid)
    {
        mapFile = map;
        editor = FindEditor(editorPid);
        Text = "HMB Flow";
        StartPosition = FormStartPosition.Manual;
        FormBorderStyle = FormBorderStyle.None;
        AutoScaleMode = AutoScaleMode.None;
        BackColor = Color.FromArgb(21,25,28);
        browser.DefaultBackgroundColor = BackColor;
        browser.Dock = DockStyle.Fill;
        Controls.Add(browser);
        displayTimer.Interval = 250;
        displayTimer.Tick += delegate { displayTimer.Stop(); Place(); };
    }

    protected override CreateParams CreateParams
    {
        get {
            var style = base.CreateParams;
            style.Style |= 0x00040000; // WS_THICKFRAME: native resize borders without a second title bar.
            return style;
        }
    }

    private static IntPtr FindEditor(int requestedPid)
    {
        IntPtr focused = GetForegroundWindow();
        uint pid;
        GetWindowThreadProcessId(focused, out pid);
        foreach (var process in Process.GetProcessesByName("griptape-nodes-desktop")) {
            using (process) {
                if ((requestedPid == 0 || requestedPid == process.Id) && process.Id == pid)
                    return focused;
            }
        }
        foreach (var process in Process.GetProcessesByName("griptape-nodes-desktop")) {
            using (process) {
                if ((requestedPid == 0 || requestedPid == process.Id) && process.MainWindowHandle != IntPtr.Zero)
                    return process.MainWindowHandle;
            }
        }
        return focused;
    }

    protected override bool ShowWithoutActivation { get { return true; } }

    // QueryDisplayConfig maps transient DISPLAYn names to stable monitor device paths.
    static class DisplayIdentities
    {
        [DllImport("user32.dll")] static extern int GetDisplayConfigBufferSizes(uint flags,out uint paths,out uint modes);
        [DllImport("user32.dll")] static extern int QueryDisplayConfig(uint flags,ref uint paths,IntPtr pathData,ref uint modes,IntPtr modeData,IntPtr topology);
        [DllImport("user32.dll")] static extern int DisplayConfigGetDeviceInfo(IntPtr request);

        [StructLayout(LayoutKind.Sequential)] struct Adapter { public uint Low; public int High; }
        [StructLayout(LayoutKind.Sequential)] struct Source { public Adapter Adapter; public uint Id, ModeIndex, Flags; }
        [StructLayout(LayoutKind.Sequential)] struct Target {
            public Adapter Adapter; public uint Id, ModeIndex, Technology, Rotation, Scaling, Numerator, Denominator, ScanLine, Available, Flags;
        }
        [StructLayout(LayoutKind.Sequential)] struct DisplayPath { public Source Source; public Target Target; public uint Flags; }
        [StructLayout(LayoutKind.Sequential)] struct Header { public uint Type, Size; public Adapter Adapter; public uint Id; }

        static string Name(uint type, Adapter adapter, uint id, bool target)
        {
            // DISPLAYCONFIG_SOURCE_DEVICE_NAME and DISPLAYCONFIG_TARGET_DEVICE_NAME.
            int size = target ? 420 : 84, offset = target ? 164 : 20;
            IntPtr request = Marshal.AllocHGlobal(size);
            try {
                Marshal.StructureToPtr(new Header { Type=type,Size=(uint)size,Adapter=adapter,Id=id },request,false);
                if (DisplayConfigGetDeviceInfo(request)!=0) return "";
                return (Marshal.PtrToStringUni(IntPtr.Add(request,offset),target?128:32)??"").TrimEnd('\0');
            } finally { Marshal.FreeHGlobal(request); }
        }
        public static Dictionary<string,string> Read()
        {
            var result=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
            uint paths,modes;
            if(GetDisplayConfigBufferSizes(2,out paths,out modes)!=0 || paths==0 || paths>256 || modes>1024) return result;
            int stride=Marshal.SizeOf(typeof(DisplayPath));
            IntPtr pathData=Marshal.AllocHGlobal(checked((int)paths*stride));
            IntPtr modeData=Marshal.AllocHGlobal(checked((int)modes*64)); // DISPLAYCONFIG_MODE_INFO
            try {
                if(QueryDisplayConfig(2,ref paths,pathData,ref modes,modeData,IntPtr.Zero)!=0) return result;
                for(int i=0;i<paths;i++) {
                    var p=(DisplayPath)Marshal.PtrToStructure(IntPtr.Add(pathData,i*stride),typeof(DisplayPath));
                    string gdi=Name(1,p.Source.Adapter,p.Source.Id,false), stable=Name(2,p.Target.Adapter,p.Target.Id,true);
                    // Remote/EDID-less outputs may expose no monitor path. Their adapter
                    // and target connection still identify them independently of DISPLAYn.
                    if(stable.Length==0) stable=String.Format("target:{0:X8}:{1:X8}:{2}",p.Target.Adapter.High,p.Target.Adapter.Low,p.Target.Id);
                    if(gdi.Length!=0) result[gdi]=stable;
                }
            } finally { Marshal.FreeHGlobal(modeData); Marshal.FreeHGlobal(pathData); }
            return result;
        }
    }

    internal static int SelectDisplay(string[] ids, int owner, int primary, ref string preferred)
    {
        if (ids.Length == 0) return -1;
        int other = -1;
        for (int i=0; i<ids.Length; i++) {
            if(i==owner) continue;
            if(other<0) other=i;
            if(preferred.Length>0 && String.Equals(ids[i],preferred,StringComparison.OrdinalIgnoreCase)) return i;
        }
        if(other<0) return primary;
        // Temporary substitutes must not erase the original monitor preference.
        if(preferred.Length==0) preferred=ids[other];
        return other;
    }

    internal static Rectangle CenteredBounds(Rectangle area, uint dpiX, uint dpiY)
    {
        int width=Math.Min(area.Width,(int)Math.Round(1420*dpiX/96.0));
        int height=Math.Min(area.Height,(int)Math.Round(870*dpiY/96.0));
        return new Rectangle(area.Left+(area.Width-width)/2,area.Top+(area.Height-height)/2,width,height);
    }

    internal static Rectangle FitRememberedBounds(Rectangle area, Rectangle relative)
    {
        int width=Math.Min(area.Width,relative.Width), height=Math.Min(area.Height,relative.Height);
        int x=Math.Max(0,Math.Min(relative.X,area.Width-width));
        int y=Math.Max(0,Math.Min(relative.Y,area.Height-height));
        return new Rectangle(area.Left+x,area.Top+y,width,height);
    }

    private static string DisplayId(Screen display, Dictionary<string,string> keys)
    {
        string id;
        return keys.TryGetValue(display.DeviceName,out id) ? id : display.DeviceName;
    }

    protected override void OnResizeBegin(EventArgs e)
    {
        sizing=true;
        base.OnResizeBegin(e);
    }

    protected override void OnResizeEnd(EventArgs e)
    {
        base.OnResizeEnd(e);
        sizing=false;
        if (!ready || WindowState!=FormWindowState.Normal) return;
        var display=Screen.FromHandle(Handle);
        manualDisplay=DisplayId(display,DisplayIdentities.Read());
        var relative=Bounds;
        relative.Offset(-display.WorkingArea.Left,-display.WorkingArea.Top);
        manualBounds[manualDisplay]=relative;
        if(displayChangedWhileSizing) {
            displayChangedWhileSizing=false;
            displayTimer.Stop(); displayTimer.Start();
        }
    }

    private void Place()
    {
        if(ending) return;
        if(sizing) { displayChangedWhileSizing=true; return; }
        if(WindowState==FormWindowState.Minimized) { repositionWhenRestored=true; return; }
        repositionWhenRestored=false;
        var all=Screen.AllScreens;
        if(all.Length==0) return;
        var owner=IsWindow(editor)?Screen.FromHandle(editor):Screen.PrimaryScreen;
        var keys=DisplayIdentities.Read();
        string[] ids=all.Select(s=>DisplayId(s,keys)).ToArray();
        int primary=Array.FindIndex(all,s=>s.Primary);
        if(primary<0) primary=0;
        int ownerIndex=owner==null ? primary : Array.FindIndex(all,s=>s.DeviceName==owner.DeviceName);
        int target=SelectDisplay(ids,ownerIndex<0?primary:ownerIndex,primary,ref preferredDisplay);
        if(ids[target]!=lastTarget) manualDisplay="";
        lastTarget=ids[target];
        int manualIndex=Array.IndexOf(ids,manualDisplay);
        int index=manualIndex>=0 ? manualIndex : target;
        var display=all[index];
        var area=display.WorkingArea;
        uint dx,dy;
        var monitor=MonitorFromPoint(new Point(area.Left+area.Width/2,area.Top+area.Height/2),2);
        if(monitor==IntPtr.Zero || GetDpiForMonitor(monitor,0,out dx,out dy)!=0) dx=dy=96;
        MinimumSize=new Size(Math.Min(area.Width,(int)(420*dx/96)),Math.Min(area.Height,(int)(260*dy/96)));
        Rectangle relative;
        var desired=(manualIndex>=0 || ids[index]==preferredDisplay) && manualBounds.TryGetValue(ids[index],out relative)
            ? FitRememberedBounds(area,relative) : CenteredBounds(area,dx,dy);
        if(WindowState==FormWindowState.Maximized && Screen.FromHandle(Handle).DeviceName==display.DeviceName) return;
        if(WindowState==FormWindowState.Maximized) WindowState=FormWindowState.Normal;
        if(Bounds!=desired) SetWindowPos(Handle,IntPtr.Zero,desired.X,desired.Y,desired.Width,desired.Height,0x14); // NOZORDER | NOACTIVATE
    }

    protected override void WndProc(ref Message m)
    {
        base.WndProc(ref m);
        bool restored=m.Msg==0x0005 && m.WParam==IntPtr.Zero && repositionWhenRestored;
        if((restored || m.Msg==0x007e || m.Msg==0x02e0 || m.Msg==0x001a) && displayTimer!=null && !ending) {
            displayTimer.Stop(); displayTimer.Start();
        }
    }

    private void Schedule(Action action)
    {
        try { if(!IsDisposed && IsHandleCreated) BeginInvoke(action); }
        catch (InvalidOperationException) { /* The window was closed between reads. */ }
    }

    private void ReadPipe()
    {
        try {
            using(var reader=new StreamReader(Console.OpenStandardInput(),new UTF8Encoding(false,true))) {
                string line;
                while((line=reader.ReadLine())!=null) {
                    if(line.Length==0 || line.Length>16000000) break;
                    if(line=="{\"show\":true}") {
                        Schedule(delegate {
                            if(!ready || ending) return;
                            if(WindowState==FormWindowState.Minimized) WindowState=FormWindowState.Normal;
                            Place(); Show(); BringToFront(); Activate();
                        });
                        continue;
                    }
                    lock(inbox) {
                        latest=line;
                        if(drainQueued) continue;
                        drainQueued=true;
                    }
                    Schedule(Drain);
                }
            }
        } catch(IOException) {} catch(DecoderFallbackException) {}
        Schedule(Close);
    }

    private void Drain()
    {
        string message;
        lock(inbox) {
            drainQueued=false;
            if(!ready || ending || latest==null) return;
            message=latest; latest=null;
        }
        // Post as data, never as executable JavaScript.
        browser.CoreWebView2.PostWebMessageAsString(message);
    }

    private async void Initialize()
    {
        try {
            var profile=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"HMB_GP_Production","flow-webview");
            var env=await CoreWebView2Environment.CreateAsync(null,profile,null);
            if(ending) return;
            await browser.EnsureCoreWebView2Async(env);
            if(ending) return;
            var core=browser.CoreWebView2;
            browser.AllowExternalDrop=false;
            core.Settings.AreDevToolsEnabled=false;
            core.Settings.AreDefaultContextMenusEnabled=false;
            core.Settings.AreHostObjectsAllowed=false;
            core.Settings.IsStatusBarEnabled=false;
            core.Settings.IsWebMessageEnabled=true;
            core.Settings.IsNonClientRegionSupportEnabled=true;
            core.NewWindowRequested+=delegate(object s,CoreWebView2NewWindowRequestedEventArgs e){ e.Handled=true; };
            core.DownloadStarting+=delegate(object s,CoreWebView2DownloadStartingEventArgs e){ e.Cancel=true; };
            core.PermissionRequested+=delegate(object s,CoreWebView2PermissionRequestedEventArgs e){ e.State=CoreWebView2PermissionState.Deny; };
            var html=File.ReadAllText(mapFile,Encoding.UTF8);
            var csp="<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'\">";
            var page="data:text/html;charset=utf-8;base64,"+Convert.ToBase64String(Encoding.UTF8.GetBytes(html.Replace("<head>","<head>"+csp)));
            bool firstNavigation=true;
            core.NavigationStarting+=delegate(object s,CoreWebView2NavigationStartingEventArgs e){
                if(!firstNavigation || !String.Equals(e.Uri,page,StringComparison.Ordinal)) { e.Cancel=true; return; }
                firstNavigation=false;
            };
            core.WebMessageReceived+=delegate(object s,CoreWebView2WebMessageReceivedEventArgs e){
                if(e.WebMessageAsJson=="\"hmb-flow-close\"") Close();
            };
            core.ProcessFailed+=delegate(object s,CoreWebView2ProcessFailedEventArgs e){
                if(e.ProcessFailedKind==CoreWebView2ProcessFailedKind.BrowserProcessExited ||
                   e.ProcessFailedKind==CoreWebView2ProcessFailedKind.RenderProcessExited) Close();
            };
            await core.AddScriptToExecuteOnDocumentCreatedAsync(
                "window.__HMB_FLOW_INSTALLED__=true;"+
                "addEventListener('hmb-flow-close',e=>{e.preventDefault();chrome.webview.postMessage('hmb-flow-close')});"+
                "chrome.webview.addEventListener('message',e=>{let m=JSON.parse(e.data);if(m.snapshot)window.HMBFlowPreview.connectLive(m.snapshot)});");
            core.NavigationCompleted+=async delegate(object s,CoreWebView2NavigationCompletedEventArgs e){
                if(ending || ready) return;
                if(!e.IsSuccess) { Close(); return; }
                try {
                    if(await core.ExecuteScriptAsync("typeof window.HMBFlowPreview?.connectLive==='function'")!="true" || ending || ready) return;
                    ready=true; Drain(); Place(); Show();
                    Console.Out.WriteLine("{\"ready\":true}"); Console.Out.Flush();
                } catch { if(!ending) Close(); }
            };
            core.Navigate(page);
        } catch {
            if(!ending) Close();
        }
    }

    protected override void OnFormClosed(FormClosedEventArgs e)
    {
        ending=true;
        if(!ready) { Console.Out.WriteLine("{\"ready\":false,\"reason\":\"viewer_unavailable\"}"); Console.Out.Flush(); }
        displayTimer.Stop(); displayTimer.Dispose();
        base.OnFormClosed(e);
        Application.ExitThread();
    }

    public static void Run(string sdkFolder,string map,int editorPid)
    {
        SetProcessDpiAwarenessContext(new IntPtr(-4)); // Per-monitor aware, including negative desktop origins.
        SetThreadDpiAwarenessContext(new IntPtr(-4));
        CoreWebView2Environment.SetLoaderDllFolderPath(sdkFolder);
        Application.EnableVisualStyles();
        using(var form=new HmbFlowViewer(map,editorPid)) {
            IntPtr formHandle=form.Handle, browserHandle=form.browser.Handle;
            form.Place();
            var reader=new Thread(form.ReadPipe); reader.IsBackground=true; reader.Start();
            form.BeginInvoke((Action)form.Initialize);
            Application.Run();
        }
    }
}
