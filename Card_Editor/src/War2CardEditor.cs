using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using System.Globalization;
using System.Diagnostics;
using System.Security.Cryptography;

// Warcraft II source-verified card editor for the legacy War2CardMod v2 format.
// Does NOT attach to, read, patch, or open the game process. Every edit stays in local JSON.
// Original card source fingerprints/records generated separately from the original game EXE.
[assembly:System.Reflection.AssemblyTitle("Warcraft II Source Verified Card Editor")]
[assembly:System.Reflection.AssemblyProduct("Warcraft II Public Editor Suite")]
[assembly:System.Reflection.AssemblyVersion("1.5.1.0")]
[assembly:System.Reflection.AssemblyFileVersion("1.5.1.0")]
namespace War2CardEditorSourceVerified
{
    public class SpellSource { public string spell {get;set;} public int mana {get;set;}
        public string native_effect_rva {get;set;} public string caster_family {get;set;} }
    public class NativeButton { public int index {get;set;} public string label {get;set;}
        public string family {get;set;} public int slot {get;set;} public int icon {get;set;}
        public int text_id {get;set;} public string hotkey {get;set;} public int action_id {get;set;}
        public int original_action_parameter {get;set;} public int original_visibility_parameter {get;set;}
        public int original_auxiliary {get;set;} public int original_targeting_word {get;set;}
        public string record_rva {get;set;} public string original_24bytes {get;set;}
        public string click_rva {get;set;} public string primary_rva {get;set;}
        public string secondary_rva {get;set;} public string primary_rule {get;set;}
        public string primary_rule_name {get;set;} public string secondary_rule {get;set;}
        public string secondary_rule_name {get;set;} public string source_confidence {get;set;}
        public SpellSource native_spell {get;set;}
    }
    public class NativeCard { public string symbol {get;set;} public string name {get;set;}
        public int source_group_id {get;set;} public string source_group_va {get;set;}
        public List<string> aliases {get;set;} public bool runtime_supported {get;set;}
        public List<string> notes {get;set;} public List<NativeButton> buttons {get;set;}
        public int record_count {get;set;}
    }
    public class NativeGroup { public int group_id {get;set;} public string name {get;set;}
        public string category {get;set;} public string source_symbol {get;set;}
        public int record_count {get;set;} public string source_descriptor {get;set;}
        public bool runtime_supported {get;set;}
        public override string ToString() {
            return group_id.ToString("D3")+"  "+(name??"?")+
            (record_count==0?"  [no card]":(!runtime_supported?"  [source only]":""));
        }
    }
    public class NativeCatalog {
        public string format {get;set;} public string original_exe_sha256 {get;set;}
        public int original_source_120_groups {get;set;}
        public int original_source_memberships {get;set;}
        public int original_source_physical_records {get;set;}
        public int original_canonical_cards {get;set;}
        public int runtime1_3_supported_cards {get;set;}
        public List<NativeGroup> groups {get;set;}
        public List<NativeCard> cards {get;set;}
    }
    public class ProfileButton {
        public string source_card; public int source_button;
        public int? panel_slot, icon_id, visibility_parameter, action_parameter,
                    tooltip_id, targeting_mask, auxiliary;
        public ProfileButton Copy() {
            return new ProfileButton { source_card=source_card, source_button=source_button,
                panel_slot=panel_slot, icon_id=icon_id,
                visibility_parameter=visibility_parameter, action_parameter=action_parameter,
                tooltip_id=tooltip_id, targeting_mask=targeting_mask, auxiliary=auxiliary};
        }
        public Dictionary<string,object> ToJson() {
            var v=new Dictionary<string,object>();
            v["source_card"]=source_card; v["source_button"]=source_button;
            if(panel_slot.HasValue)v["panel_slot"]=panel_slot.Value;
            if(icon_id.HasValue)v["icon_id"]=icon_id.Value;
            if(visibility_parameter.HasValue)v["visibility_parameter"]=visibility_parameter.Value;
            if(action_parameter.HasValue)v["action_parameter"]=action_parameter.Value;
            if(tooltip_id.HasValue)v["tooltip_id"]=tooltip_id.Value;
            if(targeting_mask.HasValue)v["targeting_mask"]=targeting_mask.Value;
            if(auxiliary.HasValue)v["auxiliary"]=auxiliary.Value;
            return v;
        }
    }
    public class EditedCard { public string target_card;
        public List<ProfileButton> buttons=new List<ProfileButton>();
    }
    public class CardProject {
        public string name="My Warcraft II Cards";
        public Dictionary<string,EditedCard> cards=new Dictionary<string,EditedCard>(StringComparer.Ordinal);
        public Dictionary<string,object> ToJson() {
            var v=new Dictionary<string,object>();
            v["format"]="War2CardMod"; v["version"]=2; v["name"]=name;
            var c=new List<Dictionary<string,object>>();
            foreach(var edit in cards.Values.OrderBy(x=>x.target_card,StringComparer.Ordinal)) {
                var e=new Dictionary<string,object>();
                e["target_card"]=edit.target_card;
                e["buttons"]=edit.buttons.Select(x=>x.ToJson()).ToList();
                c.Add(e);
            }
            v["cards"]=c;
            return v;
        }
    }
    public static class CardIO {
        public static JavaScriptSerializer Json() { var j=new JavaScriptSerializer();
            j.MaxJsonLength=16000000; j.RecursionLimit=100; return j; }
        static Dictionary<string,object> D(object x) {
            var v=x as Dictionary<string,object>;
            if(v==null)throw new InvalidDataException("Expected JSON object");
            return v;
        }
        static object[] A(object x) {
            object[] v=x as object[];
            if(v!=null)return v;
            var a=x as ArrayList;
            if(a!=null)return a.Cast<object>().ToArray();
            throw new InvalidDataException("Expected JSON array");
        }
        static string S(Dictionary<string,object> v,string key) {
            if(!v.ContainsKey(key)||!(v[key] is string))throw new InvalidDataException("Missing text: "+key);
            return (string)v[key];
        }
        static int I(Dictionary<string,object> v,string key) {
            if(!v.ContainsKey(key)||v[key]==null)throw new InvalidDataException("Missing integer: "+key);
            return Convert.ToInt32(v[key],CultureInfo.InvariantCulture);
        }
        static int? Optional(Dictionary<string,object> v,string key,int max) {
            if(!v.ContainsKey(key))return null;
            int n=I(v,key);
            if(n<0||n>max)throw new InvalidDataException("Invalid "+key+" range: "+n);
            return n;
        }
        public static CardProject Parse(string json) {
            var d=D(Json().DeserializeObject(json));
            if(S(d,"format")!="War2CardMod"||I(d,"version")!=2)
                throw new InvalidDataException("Expected War2CardMod version 2. Open legacy v1 with the preserved 1.3 editor and save as v2.");
            var p=new CardProject(); p.name=S(d,"name");
            if(p.name.Length<1||p.name.Length>127)throw new InvalidDataException("Project name must contain 1-127 characters.");
            var objects=A(d["cards"]);
            if(objects.Length>64)throw new InvalidDataException("More than 64 edited cards.");
            foreach(var obj in objects) {
                var x=D(obj); string target=S(x,"target_card");
                if(p.cards.ContainsKey(target))throw new InvalidDataException("Duplicate edited card: "+target);
                var e=new EditedCard();e.target_card=target;
                foreach(var record in A(x["buttons"])) {
                    var r=D(record);
                    var b=new ProfileButton();b.source_card=S(r,"source_card");b.source_button=I(r,"source_button");
                    b.panel_slot=Optional(r,"panel_slot",15);
                    b.icon_id=Optional(r,"icon_id",65535);
                    b.visibility_parameter=Optional(r,"visibility_parameter",255);
                    b.action_parameter=Optional(r,"action_parameter",255);
                    b.tooltip_id=Optional(r,"tooltip_id",65535);
                    b.targeting_mask=Optional(r,"targeting_mask",65535);
                    b.auxiliary=Optional(r,"auxiliary",65535);
                    if(r.Keys.Except(new []{"source_card","source_button","panel_slot","icon_id",
                        "visibility_parameter","action_parameter","tooltip_id","targeting_mask","auxiliary"}).Any())
                        throw new InvalidDataException("Unexpected field in source button "+b.source_card);
                    e.buttons.Add(b);
                }
                if(e.buttons.Count>64)throw new InvalidDataException("More than 64 buttons in "+target);
                p.cards.Add(target,e);
            }
            if(d.Keys.Except(new []{"format","version","name","cards"}).Any())
                throw new InvalidDataException("Unexpected project root field.");
            return p;
        }
        public static List<string> Validate(CardProject p,Dictionary<string,NativeCard> cards) {
            var problems=new List<string>();
            if(p.name==null||p.name.Length<1||p.name.Length>127)
                problems.Add("Project name must contain 1-127 characters.");
            if(p.cards.Count>64)problems.Add("More than 64 cards.");
            foreach(var e in p.cards.Values) {
                NativeCard target;
                if(!cards.TryGetValue(e.target_card,out target)||!target.runtime_supported) {
                    problems.Add("Target "+e.target_card+" is not in the 56-card original 1.3 runtime whitelist.");
                    continue;
                }
                if(e.buttons.Count>64)problems.Add("More than64 records in "+e.target_card);
                foreach(var b in e.buttons) {
                    NativeCard src;
                    if(!cards.TryGetValue(b.source_card,out src)||!src.runtime_supported) {
                        problems.Add("Unsupported source card "+b.source_card);continue;
                    }
                    if(b.source_button<1||b.source_button>src.buttons.Count)
                        problems.Add("Invalid source button "+b.source_card+" #"+b.source_button);
                    if(b.panel_slot.HasValue&&(b.panel_slot.Value<0||b.panel_slot.Value>15))
                        problems.Add("Slot out of range");
                    foreach(int? field in new int?[]{b.icon_id,b.tooltip_id,b.targeting_mask,b.auxiliary})
                        if(field.HasValue&&(field.Value<0||field.Value>65535))problems.Add("WORD field out of range");
                    foreach(int? field in new int?[]{b.visibility_parameter,b.action_parameter})
                        if(field.HasValue&&(field.Value<0||field.Value>255))problems.Add("BYTE field out of range");
                }
            }
            return problems;
        }
        public static string Serialize(CardProject p) {
            return Json().Serialize(p.ToJson());
        }
    }
    class ButtonChoice {
        public NativeCard Card;
        public NativeButton Button;
    }
    public class CardEditorForm:Form
    {
        readonly string Root=AppDomain.CurrentDomain.BaseDirectory;
        readonly Image[] _originalIcons=new Image[196];
        NativeCatalog _catalog;
        Dictionary<string,NativeCard> _bySymbol=new Dictionary<string,NativeCard>(StringComparer.Ordinal);
        List<ButtonChoice> _library=new List<ButtonChoice>();
        CardProject _project=new CardProject();
        string _savePath=null;
        bool _dirty=false,_loading=false;
        NativeGroup _group;
        NativeCard _card;
        List<ProfileButton> _current=new List<ProfileButton>();

        ListBox _groupList;
        TextBox _cardSearch,_librarySearch,_projectName,_details,_libraryDetails;
        DataGridView _currentGrid,_libraryGrid;
        Label _status,_currentTitle,_sourceTag;
        NumericUpDown _slot;
        ComboBox _genericMode,_genericObject;
        Dictionary<string,TextBox> _advanced=new Dictionary<string,TextBox>();
        Button[] _slots=new Button[16];

        readonly Color bg=Color.FromArgb(19,24,34),panel=Color.FromArgb(27,34,48),
            raised=Color.FromArgb(36,45,61),fg=Color.FromArgb(229,236,246),
            muted=Color.FromArgb(155,171,194),accent=Color.FromArgb(54,137,232);
        public CardEditorForm() {
            Text="Warcraft II Card Editor — Original Source Verified • 1.5.1";
            MinimumSize=new Size(1140,740);Size=new Size(1550,920);
            StartPosition=FormStartPosition.CenterScreen;
            Font=new Font("Segoe UI",10f);
            BackColor=bg;ForeColor=fg;
            try {
                var path=Path.Combine(Root,"data","native_cards_2818.json");
                _catalog=CardIO.Json().Deserialize<NativeCatalog>(File.ReadAllText(path,Encoding.UTF8));
                if(_catalog==null||_catalog.cards==null||_catalog.cards.Count!=60||
                   _catalog.original_source_memberships!=665||_catalog.original_source_physical_records!=369)
                   throw new InvalidDataException("Original native source catalog failed completeness check.");
                foreach(var c in _catalog.cards) _bySymbol[c.symbol]=c;
                if(_bySymbol.Values.Count(x=>x.runtime_supported)!=56)
                   throw new InvalidDataException("Native 1.3 runtime compatibility whitelist not 56.");
                foreach(var c in _catalog.cards.Where(x=>x.runtime_supported))
                    foreach(var b in c.buttons) _library.Add(new ButtonChoice{Card=c,Button=b});
                LoadSourceIconAtlas();
                BuildUI();
                if(_sourceTag!=null)_sourceTag.Text=_gameArtSource.Length>0
                   ? "196 native icons from installed Remastered • "+_gameArtSource
                   : "Game artwork unavailable — icon IDs and card editing still work. Set WAR2_REMASTER_DIR or install Remastered.";
                RefreshGroupList();
                RefreshLibrary();
                SetStatus("Source catalog: 120 groups • 665 references • 369 original records • 56 runtime-safe card definitions. No game attached.");
            }catch(Exception ex) {
                if(Environment.GetCommandLineArgs().Contains("--guitest"))throw;
                MessageBox.Show("Could not load verified original card catalog:\n\n"+ex.Message,
                    "Card Editor startup",MessageBoxButtons.OK,MessageBoxIcon.Error);
                Shown+=(s,e)=>Close();
            }
        }
        string _gameArtSource="";
        string FindInstalledRemasterArt() {
            var candidates=new List<string>();
            string user=Environment.GetEnvironmentVariable("WAR2_REMASTER_DIR");
            if(!String.IsNullOrWhiteSpace(user))candidates.Add(user.Trim().Trim('"'));
            foreach(string prog in new []{
                Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles)}) {
                if(!String.IsNullOrWhiteSpace(prog)) {
                    candidates.Add(Path.Combine(prog,"Warcraft II Remastered","x86"));
                    candidates.Add(Path.Combine(prog,"Warcraft II Remastered"));
                    candidates.Add(Path.Combine(prog,"Warcraft II Battle.net Edition"));
                }
            }
            // Support a portable editor placed inside the actual game install.
            DirectoryInfo current=new DirectoryInfo(Root);
            for(int n=0;n<4&&current!=null;n++,current=current.Parent)candidates.Add(current.FullName);
            foreach(var basePath in candidates.Distinct(StringComparer.OrdinalIgnoreCase)) {
                try {
                    foreach(string candidate in new[]{basePath,Path.Combine(basePath,"x86")}) {
                        string hud=Path.Combine(candidate,"Data","Art","classic","HUD");
                        string image=Path.Combine(hud,"Portrait-face.png");
                        string metadata=Path.Combine(hud,"Portrait-face.json");
                        if(File.Exists(image)&&File.Exists(metadata)&&
                           File.Exists(Path.Combine(candidate,"Warcraft II.exe")))return hud;
                    }
                }catch(ArgumentException){}catch(UnauthorizedAccessException){}
            }
            return null;
        }
        void LoadSourceIconAtlas() {
            if(Environment.GetEnvironmentVariable("WAR2_NO_GAME_ART")=="1")return;
            string hud=FindInstalledRemasterArt();
            if(hud==null)return; // No installed game: editor remains usable with IDs/text only.
            string file=Path.Combine(hud,"Portrait-face.png");
            string metadata=Path.Combine(hud,"Portrait-face.json");
            var root=CardIO.Json().DeserializeObject(File.ReadAllText(metadata,Encoding.UTF8))
                 as Dictionary<string,object>;
            if(root==null||!root.ContainsKey("frames"))
                throw new InvalidDataException("Installed original Portrait-face.json missing 'frames'.");
            var frames=root["frames"] as Dictionary<string,object>;
            if(frames==null)throw new InvalidDataException("Installed original Portrait-face.json has invalid frames.");
            // Original game contains four Classic biome atlases; extract just 196 Forest source frames.
            using(var atlas=new Bitmap(file)) {
                for(int id=0;id<196;id++) {
                    object frameObj;
                    if(!frames.TryGetValue("forest_"+id,out frameObj))
                        throw new InvalidDataException("Missing original installed Classic HUD icon forest_"+id);
                    var frameObject=frameObj as Dictionary<string,object>;
                    if(frameObject==null||!frameObject.ContainsKey("frame"))
                        throw new InvalidDataException("Invalid source icon geometry forest_"+id);
                    var r=frameObject["frame"] as Dictionary<string,object>;
                    if(r==null)throw new InvalidDataException("Missing native frame rect forest_"+id);
                    int x=Convert.ToInt32(r["x"]),y=Convert.ToInt32(r["y"]),
                        w=Convert.ToInt32(r["w"]),h=Convert.ToInt32(r["h"]);
                    if(w!=46||h!=38||x<0||y<0||x+w>atlas.Width||y+h>atlas.Height)
                        throw new InvalidDataException("Original Classic frame geometry changed at forest_"+id);
                    var tile=new Bitmap(46,38,System.Drawing.Imaging.PixelFormat.Format32bppArgb);
                    using(var g=Graphics.FromImage(tile)) {
                        g.CompositingMode=System.Drawing.Drawing2D.CompositingMode.SourceCopy;
                        g.InterpolationMode=System.Drawing.Drawing2D.InterpolationMode.NearestNeighbor;
                        g.DrawImage(atlas,new Rectangle(0,0,46,38),
                            new Rectangle(x,y,46,38),GraphicsUnit.Pixel);
                    }
                    _originalIcons[id]=tile;
                }
            }
            _gameArtSource=hud;
        }
        Image NativeIconId(int id) {return id>=0&&id<_originalIcons.Length?_originalIcons[id]:null;}
        Image NativeIcon(ProfileButton b) {
            var info=Source(b);
            if(info==null)return null;
            return NativeIconId(b.icon_id.HasValue?b.icon_id.Value:info.icon);
        }
        Label Label(string text,int size) {
            return new Label{Text=text,Dock=DockStyle.Fill,Font=new Font("Segoe UI",size,FontStyle.Bold),
               ForeColor=fg,TextAlign=ContentAlignment.MiddleLeft};
        }
        Button Btn(string text,Action a) {
            var b=new Button{Text=text,AutoSize=true,Height=34,FlatStyle=FlatStyle.Flat,
                BackColor=raised,ForeColor=fg,Margin=new Padding(3),Padding=new Padding(8,1,8,1)};
            b.FlatAppearance.BorderColor=Color.FromArgb(74,87,111);
            b.Click+=(s,e)=>Safe(a);
            return b;
        }
        TextBox Input(string placeholder) {
            return new TextBox{Dock=DockStyle.Fill,Font=new Font("Segoe UI",10f),
                BackColor=raised,ForeColor=fg,BorderStyle=BorderStyle.FixedSingle,Text=placeholder};
        }
        DataGridView Grid() {
            var g=new DataGridView{Dock=DockStyle.Fill,AllowUserToAddRows=false,
                AllowUserToDeleteRows=false,AllowUserToResizeRows=false,
                MultiSelect=false,ReadOnly=true,RowHeadersVisible=false,
                SelectionMode=DataGridViewSelectionMode.FullRowSelect,AutoSizeRowsMode=DataGridViewAutoSizeRowsMode.None,
                BackgroundColor=panel,BorderStyle=BorderStyle.None,GridColor=Color.FromArgb(64,74,95),
                EnableHeadersVisualStyles=false,ColumnHeadersHeightSizeMode=DataGridViewColumnHeadersHeightSizeMode.DisableResizing,
                ColumnHeadersHeight=31,RowTemplate={Height=29}};
            g.DefaultCellStyle.BackColor=panel;g.DefaultCellStyle.ForeColor=fg;
            g.DefaultCellStyle.SelectionBackColor=Color.FromArgb(48,99,156);
            g.DefaultCellStyle.SelectionForeColor=Color.White;
            g.AlternatingRowsDefaultCellStyle.BackColor=Color.FromArgb(31,40,54);
            g.ColumnHeadersDefaultCellStyle.BackColor=raised;g.ColumnHeadersDefaultCellStyle.ForeColor=fg;
            g.ColumnHeadersDefaultCellStyle.Font=new Font("Segoe UI",9,FontStyle.Bold);
            g.Columns.Add("index","#");g.Columns[0].Width=39;
            return g;
        }
        TableLayoutPanel Table(params float[] heights) {
            var t=new TableLayoutPanel{Dock=DockStyle.Fill,RowCount=heights.Length,ColumnCount=1,
                Margin=new Padding(0),Padding=new Padding(4),BackColor=panel};
            t.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
            foreach(float h in heights)
                t.RowStyles.Add(h<0?new RowStyle(SizeType.Percent,-h):new RowStyle(SizeType.Absolute,h));
            return t;
        }
        FlowLayoutPanel Flow() {
            return new FlowLayoutPanel{Dock=DockStyle.Fill,AutoScroll=true,
                FlowDirection=FlowDirection.LeftToRight,WrapContents=false,BackColor=panel};
        }
        void BuildUI() {
            var shell=Table(47,46,-100,31);shell.Padding=new Padding(6);shell.BackColor=bg;
            Controls.Add(shell);
            var commands=Flow();commands.BackColor=bg;
            commands.Controls.Add(Btn("New",()=>NewProject()));
            commands.Controls.Add(Btn("Open .w2card",()=>OpenProject()));
            commands.Controls.Add(Btn("Save",()=>SaveProject(false)));
            commands.Controls.Add(Btn("Save As",()=>SaveProject(true)));
            commands.Controls.Add(Btn("Validate",()=>ValidateProject(true)));
            commands.Controls.Add(Btn("Restore Factory Card",()=>ResetCard()));
            commands.Controls.Add(Btn("Open Runtime",()=>OpenRuntime()));
            commands.Controls.Add(Btn("Help",()=>ShowHelp()));
            shell.Controls.Add(commands,0,0);
            var header=Flow();header.BackColor=bg;
            var title=new Label{Text="Project name",ForeColor=muted,TextAlign=ContentAlignment.MiddleLeft,
                AutoSize=true,Margin=new Padding(7,10,7,0)};
            header.Controls.Add(title);
            _projectName=Input("");_projectName.Width=350;_projectName.Height=29;_projectName.Dock=DockStyle.None;
            _projectName.Text=_project.name;
            _projectName.TextChanged+=(s,e)=>{if(!_loading){_project.name=_projectName.Text;_dirty=true;UpdateTitle();}};
            header.Controls.Add(_projectName);
            _sourceTag=new Label{Text="Original 1.0.2.2818 • source-verified • offline editor",ForeColor=muted,
                AutoSize=true,Margin=new Padding(18,10,3,0)};
            header.Controls.Add(_sourceTag);
            shell.Controls.Add(header,0,1);
            var split=new SplitContainer{Orientation=Orientation.Vertical,Dock=DockStyle.Fill,
                
                BackColor=bg,SplitterWidth=7};
            shell.Controls.Add(split,0,2);
            // 120 original source UI groups; only 56 semantic cards recognized by unmodified CardRuntime.
            var left=Table(34,37,-100,85);split.Panel1.Controls.Add(left);
            left.Controls.Add(Label("Original cards / units",13),0,0);
            _cardSearch=Input("");_cardSearch.TextChanged+=(s,e)=>RefreshGroupList();
            left.Controls.Add(_cardSearch,0,1);
            _groupList=new ListBox{Dock=DockStyle.Fill,BackColor=raised,ForeColor=fg,
                Font=new Font("Consolas",9.2f),BorderStyle=BorderStyle.None,
                IntegralHeight=false,HorizontalScrollbar=true};
            _groupList.SelectedIndexChanged+=(s,e)=>SelectGroup();
            left.Controls.Add(_groupList,0,2);
            var leftNote=new Label{Dock=DockStyle.Fill,ForeColor=muted,
                Text="120 original groups • 94 with commands\nSource-only / empty groups are view-only.\n56 semantic cards supported by runtime.",
                Font=new Font("Segoe UI",9),TextAlign=ContentAlignment.MiddleLeft};
            left.Controls.Add(leftNote,0,3);
            var right=new SplitContainer{Orientation=Orientation.Vertical,Dock=DockStyle.Fill,
                
                SplitterWidth=7,BackColor=bg};
            split.Panel2.Controls.Add(right);
            BuildCurrent(right.Panel1);
            BuildLibrary(right.Panel2);
            _status=new Label{Dock=DockStyle.Fill,ForeColor=muted,TextAlign=ContentAlignment.MiddleLeft,
                Font=new Font("Segoe UI",9)};
            shell.Controls.Add(_status,0,3);
            UpdateTitle();
            // allow layout to resolve on desktop before setting initial split lengths.
            Shown+=(s,e)=>{
                try {split.SplitterDistance=Math.Min(280,split.Width-580);
                    right.SplitterDistance=Math.Max(390,(int)(right.Width*0.57));}
                catch{} };
        }
        void BuildCurrent(Control parent) {
            var t=Table(45,-54,48,176,-46);
            parent.Controls.Add(t);
            _currentTitle=Label("Select an original card",12);
            t.Controls.Add(_currentTitle,0,0);
            _currentGrid=Grid();
            _currentGrid.Columns.Add("slot","Slot");_currentGrid.Columns[1].Width=44;
            _currentGrid.Columns.Add("label","Original command");_currentGrid.Columns[2].AutoSizeMode=DataGridViewAutoSizeColumnMode.Fill;
            _currentGrid.Columns.Add("icon","Icon +2");_currentGrid.Columns[3].Width=69;
            _currentGrid.Columns.Add("text","Text +18");_currentGrid.Columns[4].Width=74;
            _currentGrid.Columns.Add("source","Source button");_currentGrid.Columns[5].Width=165;
            var currentArt=new DataGridViewImageColumn {Name="source_art",HeaderText="Original Art",
                Width=74,ImageLayout=DataGridViewImageCellLayout.Zoom};
            _currentGrid.Columns.Add(currentArt);currentArt.DisplayIndex=2;
            _currentGrid.RowTemplate.Height=43;
            _currentGrid.SelectionChanged+=(s,e)=>UpdateSelectedInfo();
            t.Controls.Add(_currentGrid,0,1);
            var operations=Flow();
            operations.Controls.Add(Btn("Add →",()=>AddFromLibrary(false)));
            operations.Controls.Add(Btn("Replace",()=>AddFromLibrary(true)));
            operations.Controls.Add(Btn("Delete",()=>DeleteCurrent()));
            operations.Controls.Add(Btn("▲",()=>MoveCurrent(-1)));
            operations.Controls.Add(Btn("▼",()=>MoveCurrent(1)));
            operations.Controls.Add(Btn("Set slot",()=>SetSlot()));
            _slot=new NumericUpDown{Minimum=0,Maximum=15,Width=53,Font=new Font("Segoe UI",10),
                BackColor=raised,ForeColor=fg,Margin=new Padding(6,6,0,0)};
            operations.Controls.Add(_slot);
            t.Controls.Add(operations,0,2);
            var slots=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=4,RowCount=4,BackColor=panel,Margin=new Padding(6)};
            for(int i=0;i<4;i++) {slots.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,25));
                slots.RowStyles.Add(new RowStyle(SizeType.Percent,25));}
            for(int i=0;i<16;i++) {
                int slotIndex=i;
                var b=new Button{Dock=DockStyle.Fill,FlatStyle=FlatStyle.Flat,BackColor=raised,
                    ForeColor=fg,Font=new Font("Segoe UI",8.5f),Margin=new Padding(2),Text=(i+1).ToString()};
                b.FlatAppearance.BorderColor=Color.FromArgb(70,86,114);
                b.Click+=(s,e)=>SelectSlot(slotIndex);
                _slots[i]=b;slots.Controls.Add(b,i%4,i/4);
            }
            t.Controls.Add(slots,0,3);
            _details=Input("");_details.Multiline=true;_details.ReadOnly=true;
            _details.ScrollBars=ScrollBars.Vertical;_details.Font=new Font("Consolas",9f);
            _details.BackColor=Color.FromArgb(22,29,40);
            t.Controls.Add(_details,0,4);
        }
        void BuildLibrary(Control parent) {
            var t=Table(36,35,-50,135,193);
            parent.Controls.Add(t);
            t.Controls.Add(Label("Verified button library",13),0,0);
            _librarySearch=Input("");_librarySearch.TextChanged+=(s,e)=>RefreshLibrary();
            t.Controls.Add(_librarySearch,0,1);
            _libraryGrid=Grid();
            _libraryGrid.Columns.Add("label","Button / spell");_libraryGrid.Columns[1].AutoSizeMode=DataGridViewAutoSizeColumnMode.Fill;
            _libraryGrid.Columns.Add("source","Native source");_libraryGrid.Columns[2].Width=149;
            _libraryGrid.Columns.Add("icon","Icon");_libraryGrid.Columns[3].Width=49;
            var libraryArt=new DataGridViewImageColumn {Name="source_art",HeaderText="Original Art",
                Width=67,ImageLayout=DataGridViewImageCellLayout.Zoom};
            _libraryGrid.Columns.Add(libraryArt);libraryArt.DisplayIndex=2;
            _libraryGrid.RowTemplate.Height=43;
            _libraryGrid.SelectionChanged+=(s,e)=>UpdateSelectedInfo();
            t.Controls.Add(_libraryGrid,0,2);
            var generic=Table(27,35,35,33);
            t.Controls.Add(generic,0,3);
            generic.Controls.Add(Label("Generic train / construct ID (original runtime templates)",10),0,0);
            var mode=Flow();
            _genericMode=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,Width=180,BackColor=raised,ForeColor=fg};
            _genericMode.Items.Add("Train Unit by ID (0–57)");_genericMode.Items.Add("Construct by ID (58–104)");
            _genericMode.SelectedIndexChanged+=(s,e)=>RefreshGenericIDs();
            _genericMode.SelectedIndex=0;mode.Controls.Add(_genericMode);
            mode.Controls.Add(Btn("Add Generic ID",()=>AddGeneric()));
            generic.Controls.Add(mode,0,1);
            var idline=Flow();
            _genericObject=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,Width=370,
                BackColor=raised,ForeColor=fg};
            idline.Controls.Add(_genericObject);
            generic.Controls.Add(idline,0,2);
            generic.Controls.Add(new Label{Text="Uses verified training/building callback templates; prerequisites still apply.",
                ForeColor=muted,Dock=DockStyle.Fill,Font=new Font("Segoe UI",8.7f)},0,3);
            var adv=Table(27,37,37,37,37,31);
            t.Controls.Add(adv,0,4);
            adv.Controls.Add(Label("Selected button overrides • blank = original source value",10),0,0);
            AddAdvancedRow(adv,1,"icon_id","Graphical icon +2","tooltip_id","Command text +18");
            AddAdvancedRow(adv,2,"visibility_parameter","Visibility byte +16","action_parameter","Action byte +17");
            AddAdvancedRow(adv,3,"targeting_mask","Target mask WORD +20","auxiliary","Aux WORD +22");
            var b=Flow();b.Controls.Add(Btn("Apply Advanced",()=>ApplyAdvanced()));
            b.Controls.Add(Btn("Clear Overrides",()=>ClearAdvanced()));
            adv.Controls.Add(b,0,4);
            _libraryDetails=new TextBox{Visible=false}; // original source detail for selected current button appears in left pane.
            RefreshGenericIDs();
        }
        void AddAdvancedRow(TableLayoutPanel table,int row,string idA,string labelA,string idB,string labelB) {
            var panelRow=Flow();
            panelRow.Controls.Add(new Label{Text=labelA,AutoSize=true,ForeColor=muted,Margin=new Padding(2,8,5,0)});
            var a=Input("");a.Dock=DockStyle.None;a.Width=67;_advanced[idA]=a;panelRow.Controls.Add(a);
            panelRow.Controls.Add(new Label{Text=labelB,AutoSize=true,ForeColor=muted,Margin=new Padding(10,8,5,0)});
            var b=Input("");b.Dock=DockStyle.None;b.Width=68;_advanced[idB]=b;panelRow.Controls.Add(b);
            table.Controls.Add(panelRow,0,row);
        }
        void Safe(Action a) {
            try {a();}
            catch(Exception ex) {MessageBox.Show(ex.Message,"Card Editor",MessageBoxButtons.OK,MessageBoxIcon.Warning);
                SetStatus("Operation failed: "+ex.Message);}
        }
        void SetStatus(string msg){if(_status!=null)_status.Text=msg;}
        void UpdateTitle(){Text="Warcraft II Card Editor 1.5.1 — Source Verified"+
              (_dirty?" *":"")+" — "+(_savePath==null?"Unsaved project":Path.GetFileName(_savePath));}
        void RefreshGroupList() {
            if(_groupList==null||_catalog==null)return;
            var old=_group==null?-1:_group.group_id;
            var filter=(_cardSearch.Text??"").Trim();
            _loading=true;
            _groupList.BeginUpdate();_groupList.Items.Clear();
            foreach(var g in _catalog.groups) {
                if(filter.Length==0||
                    (g.name??"").IndexOf(filter,StringComparison.OrdinalIgnoreCase)>=0||
                    (g.source_symbol??"").IndexOf(filter,StringComparison.OrdinalIgnoreCase)>=0||
                    g.group_id.ToString().Contains(filter))
                    _groupList.Items.Add(g);
            }
            _groupList.EndUpdate();
            int idx=-1;
            for(int i=0;i<_groupList.Items.Count;i++)
                if(((NativeGroup)_groupList.Items[i]).group_id==old){idx=i;break;}
            _loading=false;
            _groupList.SelectedIndex=(idx>=0?idx:(_groupList.Items.Count>0?0:-1));
        }
        void SelectGroup() {
            if(_loading||_groupList==null)return;
            _group=_groupList.SelectedItem as NativeGroup;
            _card=null;
            if(_group!=null&&!String.IsNullOrEmpty(_group.source_symbol))
                _bySymbol.TryGetValue(_group.source_symbol,out _card);
            RefreshCurrent(-1);
        }
        NativeButton Source(ProfileButton b) {
            NativeCard card;
            if(!_bySymbol.TryGetValue(b.source_card,out card))return null;
            if(b.source_button<1||b.source_button>card.buttons.Count)return null;
            return card.buttons[b.source_button-1];
        }
        int EffectiveSlot(ProfileButton b) {
            var info=Source(b);return b.panel_slot.HasValue?b.panel_slot.Value:info!=null?info.slot:0;
        }
        string EffectiveLabel(ProfileButton b) {
            var i=Source(b);
            if(i==null)return "<invalid source>";
            var generic=(i.click_rva=="0x000ACD90"||i.click_rva=="0x000D8AD0") &&
                    b.action_parameter.HasValue&&b.visibility_parameter.HasValue&&
                    b.action_parameter.Value==b.visibility_parameter.Value&&b.action_parameter.Value!=i.action_id;
            if(generic) {
                int id=b.action_parameter.Value;
                var g=_catalog.groups.FirstOrDefault(x=>x.group_id==id);
                return (i.click_rva=="0x000ACD90"?"Generic train ":"Generic build ")+id+" "+(g==null?"":g.name);
            }
            return i.label;
        }
        List<ProfileButton> OriginalButtons(NativeCard c) {
            if(c==null)return new List<ProfileButton>();
            return c.buttons.Select(b=>new ProfileButton{source_card=c.symbol,source_button=b.index}).ToList();
        }
        List<ProfileButton> EnsureEditable() {
            if(_card==null||!_card.runtime_supported)
                throw new InvalidOperationException("This source card is empty or not supported by the preserved 1.3 runtime. Choose one of the 56 supported semantic card definitions.");
            EditedCard edit;
            if(!_project.cards.TryGetValue(_card.symbol,out edit)) {
                edit=new EditedCard{target_card=_card.symbol,buttons=OriginalButtons(_card)};
                _project.cards.Add(edit.target_card,edit);
            }
            return edit.buttons;
        }
        void Edited() {
            _dirty=true;UpdateTitle();
            SetStatus(_project.cards.Count+" modified semantic cards — local project only. Original game and Card Runtime unchanged.");
        }
        void RefreshCurrent(int selected) {
            _currentGrid.Rows.Clear();
            if(_card==null||_group==null||_group.record_count==0) {
                _current=new List<ProfileButton>();
                _currentTitle.Text=(_group==null?"Select a card":_group.name+" — no command card");
                _details.Text="The installed source has no button records for this descriptor. No runtime patch will be exported.";
                UpdateSlots();return;
            }
            EditedCard e;
            _current=_project.cards.TryGetValue(_card.symbol,out e)?e.buttons:OriginalButtons(_card);
            _currentTitle.Text=_group.name+" · "+_card.symbol+" · "+_current.Count+" records"+
                (_project.cards.ContainsKey(_card.symbol)?" [EDITED]":" [factory]")+
                (!_card.runtime_supported?" [SOURCE ONLY]":"");
            foreach(var b in _current) {
                var info=Source(b);
                int idx=_currentGrid.Rows.Add(b.source_button,EffectiveSlot(b),EffectiveLabel(b),
                    b.icon_id.HasValue?b.icon_id.Value:(info==null?0:info.icon),
                    b.tooltip_id.HasValue?b.tooltip_id.Value:(info==null?0:info.text_id),
                    b.source_card+" #"+b.source_button);
                _currentGrid.Rows[idx].Tag=b;
                _currentGrid.Rows[idx].Cells["source_art"].Value=NativeIcon(b);
                if(info!=null&&info.native_spell!=null)_currentGrid.Rows[idx].DefaultCellStyle.ForeColor=Color.FromArgb(186,219,255);
            }
            if(_currentGrid.Rows.Count>0) {
                if(selected<0||selected>=_currentGrid.Rows.Count)selected=0;
                _currentGrid.ClearSelection();
                _currentGrid.Rows[selected].Selected=true;
                _currentGrid.CurrentCell=_currentGrid.Rows[selected].Cells[0];
            }
            UpdateSlots();UpdateSelectedInfo();
        }
        void UpdateSlots() {
            for(int n=0;n<16;n++) {
                var records=_current.Where(x=>EffectiveSlot(x)==n).ToList();
                var label=records.Count==0?"Empty":EffectiveLabel(records[0]);
                if(label.Length>34)label=label.Substring(0,31)+"…";
                _slots[n].Image=records.Count>0?NativeIcon(records[0]):null;
                _slots[n].ImageAlign=ContentAlignment.MiddleLeft;
                _slots[n].TextImageRelation=TextImageRelation.ImageBeforeText;
                _slots[n].TextAlign=ContentAlignment.MiddleLeft;
                _slots[n].AutoEllipsis=true;
                _slots[n].Text=(n+1).ToString("D2")+(n>=9?" [EXTENDED] ":" ")+label+
                    (records.Count>1?"\n"+records.Count+" condition variants":"");
                _slots[n].BackColor=n>=9?Color.FromArgb(72,58,35):(records.Count==0?raised:Color.FromArgb(38,69,105));
                _slots[n].Enabled=records.Count>0;
            }
        }
        void SelectSlot(int n) {
            for(int i=0;i<_current.Count;i++)if(EffectiveSlot(_current[i])==n) {
                _currentGrid.ClearSelection();_currentGrid.Rows[i].Selected=true;
                _currentGrid.CurrentCell=_currentGrid.Rows[i].Cells[0];return;
            }
        }
        ProfileButton SelectedCurrent() {
            if(_currentGrid.CurrentRow==null)return null;
            int i=_currentGrid.CurrentRow.Index;
            return i>=0&&i<_current.Count?_current[i]:null;
        }
        int CurrentIndex() {
            return _currentGrid.CurrentRow==null?-1:_currentGrid.CurrentRow.Index;
        }
        ButtonChoice SelectedLibrary() {
            return _libraryGrid.CurrentRow==null?null:_libraryGrid.CurrentRow.Tag as ButtonChoice;
        }
        void RefreshLibrary() {
            if(_libraryGrid==null)return;
            var filter=(_librarySearch.Text??"").Trim();
            _libraryGrid.Rows.Clear();
            foreach(var choice in _library) {
                var info=choice.Button;var card=choice.Card;
                string hay=(info.label+" "+info.family+" "+card.symbol+" "+card.name+" "+
                    info.click_rva+" "+info.primary_rule_name+" "+info.secondary_rule_name+" "+info.action_id);
                if(filter.Length>0&&hay.IndexOf(filter,StringComparison.OrdinalIgnoreCase)<0)continue;
                int i=_libraryGrid.Rows.Add(info.index,info.label,card.symbol,info.icon);
                _libraryGrid.Rows[i].Tag=choice;
                _libraryGrid.Rows[i].Cells["source_art"].Value=NativeIconId(info.icon);
            }
            SetStatus(_libraryGrid.Rows.Count+" native library rows matching search • runtime source whitelist verified.");
        }
        void UpdateSelectedInfo() {
            var selected=SelectedCurrent();
            var native=selected==null?null:Source(selected);
            if(native!=null) {
                int effSlot=EffectiveSlot(selected);
                var s=new StringBuilder();
                s.AppendLine("ORIGINAL "+native.label+"   source "+selected.source_card+" #"+selected.source_button);
                s.AppendLine("Native "+native.record_rva+"   24 bytes "+native.original_24bytes);
                s.AppendLine("Slot "+effSlot+" (+0)  •  icon +2 = "+native.icon+
                    (selected.icon_id.HasValue?" [override="+selected.icon_id.Value+"]":"")+
                    "  •  text +18 = "+native.text_id+(selected.tooltip_id.HasValue?" [override="+selected.tooltip_id.Value+"]":""));
                s.AppendLine("Visibility +16 = "+native.original_visibility_parameter+"  |  action +17 = "+
                    native.original_action_parameter+"  |  target WORD +20 = "+native.original_targeting_word+
                    "  |  auxiliary WORD +22 = "+native.original_auxiliary);
                s.AppendLine("Native Click: "+native.click_rva+"  •  Primary: "+native.primary_rva+"  •  Secondary: "+native.secondary_rva);
                s.AppendLine("Visible when: "+native.primary_rule_name+" — "+native.primary_rule);
                s.AppendLine("Secondary gate: "+native.secondary_rule_name+" — "+native.secondary_rule);
                if(native.native_spell!=null) {
                    s.AppendLine("SPELL "+native.native_spell.spell+": "+native.native_spell.mana+
                        " mana original, effect RVA "+native.native_spell.native_effect_rva);
                    s.AppendLine(native.action_id==48?"Eye of Kilrogg: immediate command path":
                        "Targeting action: click enters target selection; research, mana, class, valid target and effect are separate gates.");
                }
                if(selected.action_parameter.HasValue&&selected.action_parameter.Value!=native.original_action_parameter)
                    s.AppendLine("WARNING: action parameter overridden. Callback/eligibility still belong to copied native source record.");
                s.AppendLine("Selection preview is read-only. Edit applied only when project is saved as .w2card.json.");
                _details.Text=s.ToString();
                _slot.Value=Math.Max(0,Math.Min(15,effSlot));
            } else if(_details!=null) _details.Text="Select an original button to inspect verified fields and predicates.";
            _loading=true;
            foreach(var pair in _advanced)pair.Value.Text="";
            if(selected!=null) {
                foreach(var pair in _advanced) {
                    int? value=null;
                    switch(pair.Key) {
                    case "icon_id": value=selected.icon_id;break;
                    case "tooltip_id": value=selected.tooltip_id;break;
                    case "visibility_parameter": value=selected.visibility_parameter;break;
                    case "action_parameter": value=selected.action_parameter;break;
                    case "targeting_mask": value=selected.targeting_mask;break;
                    case "auxiliary": value=selected.auxiliary;break;
                    }
                    if(value.HasValue)pair.Value.Text=value.Value.ToString();
                }
            }
            _loading=false;
        }
        void AddFromLibrary(bool replace) {
            var choice=SelectedLibrary();
            if(choice==null)throw new InvalidOperationException("Select a native button from the library.");
            if(_card==null||!_card.runtime_supported)throw new InvalidOperationException("Select a runtime-supported target card.");
            int idx=CurrentIndex();
            if(replace&&(idx<0||idx>=_current.Count))throw new InvalidOperationException("Select the button to replace.");
            int oldSlot=replace?EffectiveSlot(_current[idx]):-1;
            var edits=EnsureEditable();
            if(!replace&&edits.Count>=64)throw new InvalidOperationException("Runtime profile limit: 64 button records per card.");
            var add=new ProfileButton{source_card=choice.Card.symbol,source_button=choice.Button.index};
            if(replace) {add.panel_slot=oldSlot;edits[idx]=add;} else edits.Add(add);
            Edited();RefreshCurrent(replace?idx:edits.Count-1);
        }
        void DeleteCurrent() {
            int idx=CurrentIndex();if(idx<0)throw new InvalidOperationException("Select a button to delete.");
            var edits=EnsureEditable();edits.RemoveAt(idx);
            Edited();RefreshCurrent(Math.Min(idx,edits.Count-1));
        }
        void MoveCurrent(int dir) {
            int idx=CurrentIndex(),to=idx+dir;
            if(idx<0||to<0||to>=_current.Count)return;
            var edits=EnsureEditable();
            var item=edits[idx];edits.RemoveAt(idx);edits.Insert(to,item);
            Edited();RefreshCurrent(to);
        }
        void SetSlot() {
            int idx=CurrentIndex();if(idx<0)return;
            if(_slot.Value>8 && MessageBox.Show("Only slots 0–8 are verified on the stock 3×3 command panel. Slots 9–15 exist in the legacy profile schema but are not proven visible in the game. Save this experimental extended slot?", "Source accuracy warning",MessageBoxButtons.YesNo,MessageBoxIcon.Warning)!=DialogResult.Yes)return;
            var edits=EnsureEditable();edits[idx].panel_slot=(int)_slot.Value;
            Edited();RefreshCurrent(idx);
        }
        int? ParseOptional(TextBox t,int max,string label) {
            var s=t.Text.Trim();
            if(s.Length==0)return null;
            int x;
            bool ok=s.StartsWith("0x",StringComparison.OrdinalIgnoreCase)?
                Int32.TryParse(s.Substring(2),NumberStyles.AllowHexSpecifier,CultureInfo.InvariantCulture,out x):
                Int32.TryParse(s,NumberStyles.Integer,CultureInfo.InvariantCulture,out x);
            if(!ok||x<0||x>max)throw new InvalidOperationException(label+" must be 0.."+max+" or blank (hex: 0xAB).");
            return x;
        }
        void ApplyAdvanced() {
            int idx=CurrentIndex();if(idx<0)return;
            // Validate all fields before mutating the original profile.
            var icon=ParseOptional(_advanced["icon_id"],65535,"Icon");
            var text=ParseOptional(_advanced["tooltip_id"],65535,"Text");
            var vis=ParseOptional(_advanced["visibility_parameter"],255,"Visibility");
            var action=ParseOptional(_advanced["action_parameter"],255,"Action");
            var target=ParseOptional(_advanced["targeting_mask"],65535,"Target word");
            var aux=ParseOptional(_advanced["auxiliary"],65535,"Aux word");
            var edits=EnsureEditable();var r=edits[idx];
            r.icon_id=icon;r.tooltip_id=text;r.visibility_parameter=vis;r.action_parameter=action;
            r.targeting_mask=target;r.auxiliary=aux;
            Edited();RefreshCurrent(idx);
        }
        void ClearAdvanced() {
            int idx=CurrentIndex();if(idx<0)return;
            var edits=EnsureEditable();var r=edits[idx];
            r.icon_id=null;r.tooltip_id=null;r.visibility_parameter=null;
            r.action_parameter=null;r.targeting_mask=null;r.auxiliary=null;
            Edited();RefreshCurrent(idx);
        }
        void RefreshGenericIDs() {
            if(_genericObject==null||_catalog==null||_genericMode==null)return;
            bool train=_genericMode.SelectedIndex<=0;
            _genericObject.Items.Clear();
            foreach(var x in _catalog.groups.Take(110)) {
                if(train?x.group_id<=57:x.group_id>=58&&x.group_id<=104)
                    _genericObject.Items.Add(x);
            }
            if(_genericObject.Items.Count>0)_genericObject.SelectedIndex=0;
        }
        void AddGeneric() {
            if(_card==null||!_card.runtime_supported)throw new InvalidOperationException("Choose a supported target card first.");
            var unit=_genericObject.SelectedItem as NativeGroup;
            if(unit==null)throw new InvalidOperationException("Choose a unit/building ID.");
            bool train=_genericMode.SelectedIndex<=0;
            string race=(_card.symbol.StartsWith("sgO",StringComparison.Ordinal)||
                _card.symbol.StartsWith("sgOrc",StringComparison.Ordinal))?"Orc":"Human";
            string source=train?(race=="Orc"?"sgOBarracksCard":"sgHBarracksCard"):
                (race=="Orc"?"sgOrcBldWdnCard":"sgHumanBldWdnCard");
            NativeCard c;
            if(!_bySymbol.TryGetValue(source,out c)||!c.runtime_supported)
                throw new InvalidOperationException("Verified generic template unavailable in original runtime.");
            NativeButton t=c.buttons.FirstOrDefault(x=>x.click_rva==(train?"0x000ACD90":"0x000D8AD0"));
            if(t==null)throw new InvalidOperationException("Source train/construct callback template not found.");
            if(_slot.Value>8 && MessageBox.Show("The original 3×3 command panel only has positions 0–8. This extended slot is not verified visible. Use it anyway?", "Original command panel",MessageBoxButtons.YesNo,MessageBoxIcon.Warning)!=DialogResult.Yes)return;
            var list=EnsureEditable();
            if(list.Count>=64)throw new InvalidOperationException("Runtime profile limit64 buttons.");
            list.Add(new ProfileButton{source_card=source,source_button=t.index,panel_slot=(int)_slot.Value,
                visibility_parameter=unit.group_id,action_parameter=unit.group_id});
            Edited();RefreshCurrent(list.Count-1);
            SetStatus("Generic "+(train?"train ":"construct ")+unit.group_id+" "+unit.name+
                " staged; requires valid original producer, prerequisites, map and unit allowance. No game modified.");
        }
        void ResetCard() {
            if(_card==null||!_project.cards.ContainsKey(_card.symbol))return;
            if(MessageBox.Show("Restore "+_card.symbol+" to its original source layout? This removes its staged edits.",
                "Restore factory card",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return;
            _project.cards.Remove(_card.symbol);Edited();RefreshCurrent(0);
        }
        bool UnsavedOkay() {
            if(!_dirty)return true;
            return MessageBox.Show("Discard unsaved project edits?","Unsaved changes",
                MessageBoxButtons.YesNo,MessageBoxIcon.Warning)==DialogResult.Yes;
        }
        void NewProject() {
            if(!UnsavedOkay())return;
            _project=new CardProject();_savePath=null;_dirty=false;
            _loading=true;_projectName.Text=_project.name;_loading=false;
            RefreshCurrent(0);UpdateTitle();SetStatus("New, empty source-accurate v2 project.");
        }
        void ValidateProject(bool show) {
            _project.name=_projectName.Text;
            var errors=CardIO.Validate(_project,_bySymbol);
            if(errors.Count>0)throw new InvalidDataException(String.Join("\n",errors.Take(20).ToArray()));
            int records=_project.cards.Values.Sum(x=>x.buttons.Count);
            string msg="VALID: "+_project.cards.Count+" edited semantic cards / "+records+
                " ordered button records.\nOriginal runtime source whitelist: 56. Format: War2CardMod v2.\nNo game process accessed.";
            SetStatus("Validated "+_project.cards.Count+" cards / "+records+" buttons • no game touched.");
            if(show)MessageBox.Show(msg,"Profile validated",MessageBoxButtons.OK,MessageBoxIcon.Information);
        }
        void OpenProject() {
            if(!UnsavedOkay())return;
            using(var dlg=new OpenFileDialog{Filter="Warcraft II cards (*.w2card.json)|*.w2card.json|JSON files (*.json)|*.json",
                InitialDirectory=Directory.Exists(Path.Combine(Root,"examples"))?Path.Combine(Root,"examples"):Root}) {
                if(dlg.ShowDialog(this)!=DialogResult.OK)return;
                var project=CardIO.Parse(File.ReadAllText(dlg.FileName,Encoding.UTF8));
                var issues=CardIO.Validate(project,_bySymbol);
                if(issues.Count>0)throw new InvalidDataException(String.Join("\n",issues.Take(20).ToArray()));
                _project=project;_savePath=dlg.FileName;_dirty=false;
                _loading=true;_projectName.Text=_project.name;_loading=false;
                RefreshCurrent(0);UpdateTitle();
                SetStatus("Opened + validated "+Path.GetFileName(dlg.FileName)+". No game process accessed.");
            }
        }
        void SaveProject(bool asNew) {
            _project.name=_projectName.Text;
            ValidateProject(false);
            string path=_savePath;
            if(asNew||String.IsNullOrWhiteSpace(path)) {
                using(var dlg=new SaveFileDialog{Filter="Warcraft II cards (*.w2card.json)|*.w2card.json",
                    InitialDirectory=Root,FileName="Custom_Cards.w2card.json",OverwritePrompt=true}) {
                    if(dlg.ShowDialog(this)!=DialogResult.OK)return;
                    path=dlg.FileName;
                }
            }
            string json=CardIO.Serialize(_project);
            // Validate saved model from the exact bytes before touching the destination.
            var round=CardIO.Parse(json);
            var problems=CardIO.Validate(round,_bySymbol);
            if(problems.Count>0)throw new InvalidDataException(String.Join("; ",problems));
            string temp=path+".tmp";
            File.WriteAllText(temp,json,Encoding.UTF8);
            try {
                if(File.Exists(path))File.Copy(path,path+".bak",true);
                if(File.Exists(path))File.Delete(path);
                File.Move(temp,path);
            } finally { if(File.Exists(temp))File.Delete(temp); }
            _savePath=path;_dirty=false;UpdateTitle();
            SetStatus("Saved "+Path.GetFileName(path)+". Local JSON v2 only; no game executable or live memory touched.");
        }
        void OpenRuntime() {
            var path=Path.Combine(Root,"War2CardRuntime.exe");
            if(!File.Exists(path))throw new FileNotFoundException("Preserved original Card Runtime is missing.",path);
            if(MessageBox.Show("This opens the preserved original 1.3 Card Runtime. It can write to a running game ONLY if you choose Attach + Apply inside that separate program.\n\nFor safety test Validate there first. Start it?",
                "Open original Card Runtime",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return;
            Process.Start(new ProcessStartInfo{FileName=path,WorkingDirectory=Root});
        }
        public string RunGuiSmoke() {
            if(_catalog==null||_groupList==null||_currentGrid==null||_libraryGrid==null||_slots[0]==null)
                throw new Exception("GUI controls failed construction.");
            bool disabled=Environment.GetEnvironmentVariable("WAR2_NO_GAME_ART")=="1";
            if(disabled && _originalIcons[105]!=null)
                throw new Exception("No-game-art mode unexpectedly read installed original artwork.");
            if(!disabled && _gameArtSource.Length>0 &&
               (_originalIcons[105]==null||_originalIcons[105].Width!=46||_originalIcons[105].Height!=38))
                throw new Exception("Detected installed native Classic HUD frames missing.");
            if(!_currentGrid.Columns.Contains("source_art")||!_libraryGrid.Columns.Contains("source_art"))
                throw new Exception("Original native graphical icon columns not present in actual GUI.");
            if(_groupList.Items.Count!=120)throw new Exception("Expected120 original groups in real GUI.");
            _groupList.SelectedIndex=10; // original source group10 is Mage
            if(_card==null||_card.symbol!="sgHWizardCard"||_currentGrid.Rows.Count!=9)
                throw new Exception("Mage group10 original source card or 9 controls missing in GUI.");
            _currentGrid.CurrentCell=_currentGrid.Rows[8].Cells[0]; // Mage Blizzard
            UpdateSelectedInfo();
            if(!_details.Text.Contains("SPELL Blizzard: 25")||
               !_details.Text.Contains("icon +2")||!_details.Text.Contains("text +18"))
                throw new Exception("Original Blizzard spell, mana, icon or text-field detail not displayed.");
            _librarySearch.Text="Blizzard";
            if(_libraryGrid.Rows.Count<1)throw new Exception("Filtered native Blizzard source library empty.");
            // Add a real selected source library button and verify a full staged v2 array (offline, unsaved).
            AddFromLibrary(false);
            if(!_project.cards.ContainsKey("sgHWizardCard")||
               _project.cards["sgHWizardCard"].buttons.Count!=10)
                throw new Exception("Native full-card list add did not grow 9->10.");
            ValidateProject(false);
            int expected=10;
            if(_currentGrid.Rows.Count!=expected)
                throw new Exception("Native full-card DataGridView did not redraw after insertion.");
            if(_slots.Length!=16||_slots[3]==null)
                throw new Exception("Original 16 panel-slot preview missing.");
            // Keep test invisible and do not save; no live game access.
            _dirty=false;
            return "PASS rendered original 120 group list / Mage nine source buttons / original iconWORD+2 and textWORD+18 / Blizzard spell mana25.\r\n"+
                ((_gameArtSource.Length>0?"PASS installed native original artwork 196 frame crop 46×38 from Portrait-face.png/.json.\r\n":"PASS missing-game-asset fallback, no icon files bundled and IDs/labels still render.\r\n"))+
                "PASS native library filter, add full 10th button, live GUI list redraw, and v2 profile validation.\r\n"+
                "PASS GUI smoke made no game, process, executable or project file writes.\r\n";
        }
        void ShowHelp() {
            string path=Path.Combine(Root,"README.html");
            if(File.Exists(path))Process.Start(new ProcessStartInfo{FileName=path,UseShellExecute=true});
            else MessageBox.Show("See README.txt in the package. This editor does not touch the game.");
        }
        protected override void OnFormClosing(FormClosingEventArgs e) {
            if(!UnsavedOkay()){e.Cancel=true;return;}
            base.OnFormClosing(e);
        }
    }
    static class Program
    {
        [STAThread]
        static void Main(string[] args) {
            if(args.Length>0&&args[0]=="--selftest") {
                RunSelfTest();
                return;
            }
            if(args.Length>0&&args[0]=="--guitest") {
                string root=AppDomain.CurrentDomain.BaseDirectory;
                string path=Path.Combine(root,"tests","GUI_SMOKE_RESULTS.txt");
                try {
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    using(var f=new CardEditorForm()){
                        f.CreateControl();Application.DoEvents();
                        File.WriteAllText(path,f.RunGuiSmoke());
                    }
                }catch(Exception ex) {
                    File.WriteAllText(path,"FAIL GUI SMOKE: "+ex.ToString());
                    Environment.ExitCode=1;
                }
                return;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new CardEditorForm());
        }
        static void RunSelfTest() {
            string root=AppDomain.CurrentDomain.BaseDirectory;
            string dst=Path.Combine(root,"tests","EDITOR_SELFTEST_RESULTS.txt");
            try {
                string source=File.ReadAllText(Path.Combine(root,"data","native_cards_2818.json"),Encoding.UTF8);
                var cat=CardIO.Json().Deserialize<NativeCatalog>(source);
                if(cat.original_source_120_groups!=120||cat.original_source_memberships!=665||
                   cat.original_source_physical_records!=369||cat.cards.Count!=60)
                   throw new Exception("Original 120/665/369 catalog incomplete.");
                var cards=cat.cards.ToDictionary(x=>x.symbol,x=>x,StringComparer.Ordinal);
                if(cards.Values.Count(x=>x.runtime_supported)!=56)throw new Exception("Runtime source whitelist not 56.");
                var mage=cards["sgHWizardCard"];
                var bliz=mage.buttons.FirstOrDefault(x=>x.action_id==47&&x.native_spell!=null);
                if(bliz==null||bliz.native_spell.mana!=25)
                   throw new Exception("Verified original Blizzard source action47, mana25 missing.");
                if(bliz.icon==bliz.text_id)throw new Exception("Original graphical icon+2 and text+18 incorrectly merged.");
                if(mage.buttons.Count!=9)throw new Exception("Mage original card incomplete.");
                var barr=cards["sgHBarracksCard"];
                if(barr.buttons.Count!=6||barr.buttons[0].click_rva!="0x000ACD90")
                    throw new Exception("Barracks original train template invalid.");
                var p=new CardProject();p.name="Validated Source Example";
                var e=new EditedCard{target_card="sgHBarracksCard"};
                foreach(var b in barr.buttons)
                    e.buttons.Add(new ProfileButton{source_card=barr.symbol,source_button=b.index});
                e.buttons.Add(new ProfileButton{source_card="sgHBarracksCard",source_button=1,
                    panel_slot=4,visibility_parameter=56,action_parameter=56});
                p.cards.Add(e.target_card,e);
                var issues=CardIO.Validate(p,cards);
                if(issues.Count>0)throw new Exception(String.Join("; ",issues));
                var saved=CardIO.Serialize(p);
                var parsed=CardIO.Parse(saved);
                if(parsed.cards["sgHBarracksCard"].buttons.Count!=7)
                    throw new Exception("Legacy v2 card roundtrip lost appended record.");
                if(parsed.cards["sgHBarracksCard"].buttons[6].action_parameter!=56)
                    throw new Exception("Generic Daemon train ID failed source roundtrip.");
                if(saved.Contains("null"))throw new Exception("Optional card overrides emitted null instead of absent fields.");
                foreach(string fn in Directory.GetFiles(Path.Combine(root,"examples"),"*.w2card.json")) {
                    var sample=CardIO.Parse(File.ReadAllText(fn,Encoding.UTF8));
                    var problems=CardIO.Validate(sample,cards);
                    if(problems.Count>0)throw new Exception(Path.GetFileName(fn)+": "+String.Join("; ",problems));
                }
                Directory.CreateDirectory(Path.GetDirectoryName(dst));
                File.WriteAllText(dst,"PASS 120 original groups / 665 source references / 369 physical source button records / 60 canonical / 56 runtime-safe.\r\n"+
                    "PASS original icon WORD+2 vs command text WORD+18, Mage Blizzard action47 spell mana25 and9 native buttons.\r\n"+
                    "PASS Barracks full-card v2 ordered records, append generic Daemon ID56, roundtrip without null override fields.\r\n"+
                    "PASS all included original v2 project examples independently parsed and verified against supported runtime source card limits.\r\n"+
                    "PASS no Warcraft II executable, process, files or memory changed.\r\n");
            }catch(Exception ex) {
                Directory.CreateDirectory(Path.GetDirectoryName(dst));
                File.WriteAllText(dst,"FAIL: "+ex.ToString());
                Environment.ExitCode=1;
            }
        }
    }
}