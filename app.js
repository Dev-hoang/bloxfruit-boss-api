async function api(path, data) {
  const opts = {method: data === undefined ? "GET" : "POST", headers: {}};
  if (data !== undefined) { opts.headers["Content-Type"]="application/json"; opts.body=JSON.stringify(data); }
  const r=await fetch(path,opts); let j={};
  try{j=await r.json()}catch{}
  if(!r.ok) throw new Error(j.error || ("HTTP "+r.status));
  return j;
}
function msg(s){const el=document.querySelector("#msg");if(el)el.textContent=s;}
async function login(){
  try{const j=await api("/api/login",{username:username.value,password:password.value});location.href="/dashboard.html";}
  catch(e){msg(e.message);}
}
async function register(){
  try{await api("/api/register",{username:username.value,password:password.value});msg("Tạo tài khoản thành công. Hãy đăng nhập.");}
  catch(e){msg(e.message);}
}
async function logout(){await api("/api/logout",{});location.href="/";}
async function loadDashboard(){
  try{
    const me=await api("/api/me"); document.querySelector("#who").textContent=`${me.username} · ${me.role}`;
    const j=await api("/api/files"); const box=document.querySelector("#files"); box.innerHTML="";
    for(const f of j.files){
      const d=document.createElement("div");d.className="item";
      const title=document.createElement("div");title.textContent=`${f.name} (${f.size} bytes)`;d.append(title);
      const raw=document.createElement("button");raw.textContent="Copy raw link";
      raw.onclick=async()=>{const x=await api("/api/rawlink",{name:f.name});await navigator.clipboard.writeText(x.url);msg("Đã sao chép link (cần đăng nhập và đúng quyền để mở).");};
      const down=document.createElement("a");down.href="/api/download/"+encodeURIComponent(f.name);down.textContent="Download";
      d.append(raw,down);box.append(d);
    }
    if(me.role==="owner"||me.role==="admin")document.querySelector("#adminLink").hidden=false;
  }catch(e){location.href="/login.html";}
}
async function upload(){
  try{await api("/api/upload",{name:document.querySelector("#filename").value,content:document.querySelector("#content").value});msg("Upload thành công.");loadDashboard();}
  catch(e){msg(e.message);}
}
async function loadUsers(){
  try{
    const me=await api("/api/me");if(me.role!=="owner"&&me.role!=="admin")throw Error("Không có quyền quản trị");
    const j=await api("/api/admin/users"), box=document.querySelector("#users");box.innerHTML="";
    for(const u of j.users){
      const d=document.createElement("div");d.className="item";
      const title=document.createElement("b");title.textContent=`${u.username} — ${u.role}`;d.append(title);
      if(u.role!=="owner"){
        if(me.role==="owner"){
          const sel=document.createElement("select");sel.innerHTML='<option value="user">user</option><option value="admin">admin</option>';sel.value=u.role;
          const b=document.createElement("button");b.textContent="Đổi role";b.onclick=async()=>{try{await api("/api/admin/setrole",{username:u.username,role:sel.value});loadUsers();}catch(e){msg(e.message);}};
          d.append(sel,b);
        }
        const perms=document.createElement("div");
        for(const p of ["api","upload","admin"]){const l=document.createElement("label"),c=document.createElement("input");c.type="checkbox";c.checked=u.perms.includes(p);c.style.width="auto";c.onchange=async()=>{const next=[...perms.querySelectorAll("input:checked")].map(x=>x.value);try{await api("/api/admin/setperm",{username:u.username,perms:next});msg("Đã cập nhật quyền.");}catch(e){msg(e.message);c.checked=!c.checked;}};c.value=p;l.append(c,document.createTextNode(" "+p));perms.append(l);}
        d.append(perms);
      }
      box.append(d);
    }
  }catch(e){msg(e.message);}
}

const WEBHOOK_BOSSES = [
  "SaberExpert","ThunderGod","IceAdmiral","RareBoss",
  "CursedCaptain","Darkbeard","SwordLegendary",
  "Elite","DoughKing","RipIndra","CakePrince","TyrantOfTheSkies",
  "CastleRaid","SoulReaper","Fullmoon","NearMoon","Mirage",
  "PrehistoricIsland","KitsuneIsland","HakiLegendary","Berry","Fruits"
];

async function loadWebhooks(){
  try{
    const me=await api("/api/me");
    if(me.role!=="owner") throw Error("Chỉ Owner mới được quản lý Webhook.");
    const j=await api("/api/admin/webhooks");
    const box=document.querySelector("#webhookFields"); box.innerHTML="";
    for(const boss of WEBHOOK_BOSSES){
      const row=document.createElement("div"); row.className="item";
      const label=document.createElement("label"); label.textContent=boss;
      const input=document.createElement("input"); input.type="url"; input.id="wh_"+boss;
      input.placeholder="https://discord.com/api/webhooks/…";
      input.autocomplete="off"; input.spellcheck=false;
      const status=document.createElement("div"); status.className="muted";
      status.textContent=j.webhooks[boss]?"Đã cấu hình (URL được ẩn)":"Chưa cấu hình";
      const removeLabel=document.createElement("label");
      const remove=document.createElement("input"); remove.type="checkbox"; remove.id="del_"+boss; remove.style.width="auto";
      removeLabel.append(remove,document.createTextNode(" Xóa webhook đang lưu"));
      row.append(label,input,status,removeLabel); box.append(row);
    }
    document.querySelector("#webhookStatus").textContent="Đã tải trạng thái cấu hình. Có thể thêm URL riêng cho từng boss.";
  }catch(e){msg(e.message);}
}
async function saveWebhooks(){
  try{
    const webhooks={};
    for(const boss of WEBHOOK_BOSSES){
      const value=document.querySelector("#wh_"+boss).value.trim();
      const remove=document.querySelector("#del_"+boss).checked;
      if(value) webhooks[boss]=value;
      else if(remove) webhooks[boss]="";
    }
    const j=await api("/api/admin/webhooks",{webhooks});
    msg("Đã lưu cấu hình. Số webhook đang lưu: "+j.configured);
    loadWebhooks();
  }catch(e){msg(e.message);}
}
