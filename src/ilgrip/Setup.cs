using System;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

class Setup {
    [STAThread]
    static int Main(string[] args) {
        bool test = args.Length==2 && args[0]=="--test";
        string folder = test ? Path.GetFullPath(args[1]) : Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"IL-LABS","IL-GRIP-1.0-R2");
        string menu = test ? folder : Environment.GetFolderPath(Environment.SpecialFolder.Programs);
        string target=Path.Combine(folder,"IL-GRIP.html");
        string shortcut=Path.Combine(menu,"IL GRIP 1.0 R2.url");
        try {
            string url="[InternetShortcut]\r\nURL="+new Uri(target).AbsoluteUri+"\r\n";
            byte[] data;
            using(var s=Assembly.GetExecutingAssembly().GetManifestResourceStream("app"))
            using(var m=new MemoryStream()){s.CopyTo(m);data=m.ToArray();}
            bool installed=File.Exists(target);
            if ((installed && !System.Linq.Enumerable.SequenceEqual(File.ReadAllBytes(target),data))
                || (File.Exists(shortcut) && File.ReadAllText(shortcut)!=url))
                throw new Exception("Existing files differ. Please review manually.");
            if (!test && MessageBox.Show((installed ? "Remove IL GRIP 1.0 R2? / 제거할까요?" : "Install IL GRIP 1.0 R2? / 설치할까요?")+"\n"+folder,
                "IL GRIP",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return 0;
            if(installed){
                File.Delete(shortcut);
                File.Delete(target);
                if(!test && Directory.GetFileSystemEntries(folder).Length==0)Directory.Delete(folder);
            }else{
                Directory.CreateDirectory(folder);
                File.WriteAllBytes(target,data);
                File.WriteAllText(shortcut,url);
            }
            if(!test)MessageBox.Show(installed?"Removed / 제거 완료":"Open IL GRIP 1.0 R2 in Start. Run Setup again to remove.\n시작 메뉴에서 IL GRIP 1.0 R2를 실행하세요. 다시 설치 파일을 열면 제거합니다.","IL GRIP");
            return 0;
        }catch(Exception e){if(!test)MessageBox.Show(e.Message);return 1;}
    }
}
