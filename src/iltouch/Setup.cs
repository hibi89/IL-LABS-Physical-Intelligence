using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

[assembly: AssemblyTitle("IL TOUCH 1.1.0")]
[assembly: AssemblyProduct("IL TOUCH")]
[assembly: AssemblyVersion("1.1.0.0")]
[assembly: AssemblyCompany("IL LABS")]

internal static class Setup {
    const string Product = "IL TOUCH 1.1.0";
    static byte[] Payload() {
        using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("app"))
        using (MemoryStream m = new MemoryStream()) {
            s.CopyTo(m);
            return m.ToArray();
        }
    }
    static void Create(string path, byte[] bytes) {
        using (FileStream f = new FileStream(path, FileMode.CreateNew, FileAccess.Write)) {
            f.Write(bytes, 0, bytes.Length);
        }
    }
    static bool Matches(string path, byte[] bytes) {
        if (!File.Exists(path)) return false;
        if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
            throw new IOException("Linked file. / 연결된 파일입니다.");
        if (new FileInfo(path).Length != bytes.Length || !File.ReadAllBytes(path).SequenceEqual(bytes))
            throw new IOException("A different file exists. No changes made. / 기존 파일이 달라 중단했습니다.\n" + path);
        return true;
    }
    [STAThread]
    static int Main(string[] args) {
        bool test = args.Length == 2 && args[0] == "--test";
        if (!test && args.Length != 0) return 2;
        try {
            string folder = test ? Path.GetFullPath(args[1]) : Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "IL-LABS", "IL-TOUCH-1.1.0");
            string menu = test ? folder : Environment.GetFolderPath(Environment.SpecialFolder.Programs);
            string target = Path.Combine(folder, "IL-TOUCH.html");
            string link = Path.Combine(menu, Product + ".url");
            if (Directory.Exists(folder) && (File.GetAttributes(folder) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("Linked folder. / 연결된 폴더입니다.");
            byte[] app = Payload();
            byte[] shortcut = Encoding.ASCII.GetBytes("[InternetShortcut]\r\nURL=" + new Uri(target).AbsoluteUri + "\r\n");
            bool installed = Matches(target, app), ownLink = Matches(link, shortcut);
            if (test && Path.GetFileName(folder).StartsWith("touch-test-", StringComparison.Ordinal) == false) return 2;
            if (!test) {
                string text = installed
                    ? "실행판과 시작 메뉴 바로가기를 제거할까요? 저장한 프로젝트는 유지합니다.\nRemove the app and shortcut? Saved projects stay in place."
                    : "현재 사용자용 실행판과 시작 메뉴 바로가기를 설치할까요?\nInstall the app and Start shortcut for the current user?";
                if (MessageBox.Show(text + "\n\n" + folder, Product, MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return 0;
            }
            if (installed) {
                if (ownLink) File.Delete(link);
                File.Delete(target);
                if (!test && Directory.GetFileSystemEntries(folder).Length == 0) Directory.Delete(folder);
            } else {
                Directory.CreateDirectory(folder);
                Create(target, app);
                try { if (!ownLink) Create(link, shortcut); }
                catch { if (Matches(target, app)) File.Delete(target); throw; }
            }
            if (!test) MessageBox.Show(installed ? "제거했습니다. / Removed." :
                "시작 메뉴에서 IL TOUCH 1.1.0을 여세요. 제거할 때 설치 파일을 다시 실행하세요.\nOpen IL TOUCH 1.1.0 from Start. Run this installer again to remove.",Product);
            return 0;
        } catch (Exception ex) {
            if (!test) MessageBox.Show(ex.Message, Product, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
    }
}
