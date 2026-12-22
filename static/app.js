"use strict";
const $=id=>document.getElementById(id);
let csrf=document.querySelector('meta[name="csrf-token"]').content;
let currentUser=null, tasks=[], filter="pending", authMode="login", busy=false;
const hide=(el,yes)=>el.classList.toggle("hidden",yes);
function setTheme(mode){document.documentElement.dataset.theme=mode;try{localStorage.setItem("deadlinebot-theme",mode)}catch{}; $("theme").textContent=mode==="dark"?"☀ Sáng":"☾ Tối";}
let theme="dark";try{theme=localStorage.getItem("deadlinebot-theme")||"dark"}catch{};setTheme(theme==="light"?"light":"dark");
$("theme").addEventListener("click",()=>setTheme(document.documentElement.dataset.theme==="dark"?"light":"dark"));
const smallScreen=window.matchMedia("(max-width: 760px)");
function syncSidebar(){
 const visible=smallScreen.matches?$("sidebar").classList.contains("open"):!$("workspace").classList.contains("sidebar-collapsed");
 const button=$("sidebar-toggle");
 button.setAttribute("aria-expanded",String(visible));
 button.setAttribute("aria-controls","sidebar");
 button.title=visible?"Ẩn danh sách công việc":"Hiện danh sách công việc";
 button.setAttribute("aria-label",button.title);
}
$("sidebar-toggle").addEventListener("click",()=>{
 if(smallScreen.matches) $("sidebar").classList.toggle("open");
 else $("workspace").classList.toggle("sidebar-collapsed");
 syncSidebar();
});
smallScreen.addEventListener("change",()=>{$("sidebar").classList.remove("open");syncSidebar()});
syncSidebar();
async function api(path,data){
 const opt={method:data===undefined?"GET":"POST",headers:{"X-CSRF-Token":csrf},credentials:"same-origin"};
 if(data!==undefined){opt.headers["Content-Type"]="application/json";opt.body=JSON.stringify(data)}
 const response=await fetch(path,opt);let result;
 try{result=await response.json()}catch{throw Error("Máy chủ chưa sẵn sàng. Bạn thử lại sau nhé.")}
 if(result.csrf)csrf=result.csrf;
 if(!response.ok)throw Error(result.error||"Có lỗi xảy ra. Bạn thử lại nhé.");
 return result;
}
function err(el,text){el.textContent=text||"";hide(el,!text)}
function setMode(mode){authMode=mode;const reg=mode==="register";$("tab-login").setAttribute("aria-selected",String(!reg));$("tab-register").setAttribute("aria-selected",String(reg));hide($("confirm-wrap"),!reg);$("confirm").required=reg;$("auth-submit").textContent=reg?"Đăng ký":"Đăng nhập";$("password").autocomplete=reg?"new-password":"current-password";err($("login-error"),"")}
$("tab-login").onclick=()=>setMode("login");$("tab-register").onclick=()=>setMode("register");
function node(tag,cls,text){const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el}
// Format known reply fields using text nodes only; user content is never interpreted as HTML.
function priorityTone(value){return value.toLowerCase().includes("trung bình")?"medium":value.toLowerCase().includes("cao")?"high":value.toLowerCase().includes("thấp")?"low":"neutral"}
function statusTone(value){
 const v=value.toLowerCase();
 if(v.includes("quá hạn"))return "overdue";
 if(v.includes("hôm nay"))return "today";
 if(!v.includes("chưa")&&(v.includes("hoàn thành")||v.includes("đã xong")))return "done";
 return "pending";
}
function formatReply(bubble,text){
 const lines=String(text).split("\n");
 for(let i=0;i<lines.length;i++){
  const line=lines[i], task=line.match(/^\s*(Công việc (?:cần làm|đã hoàn thành)):\s*(.*)$/i);
  if(task){
   const card=node("section","reply-task");
   card.append(node("span","reply-task-kicker",task[1]),node("strong","reply-task-name",task[2]));
   while(i+1<lines.length){
    const field=lines[i+1].match(/^\s*(Mã số|Hạn|Mức ưu tiên|Tình trạng):\s*(.*)$/i);
    if(!field)break;
    i++;
    const fieldName=field[1],value=field[2],type=fieldName.toLowerCase();
    const row=node("div","reply-field");
    row.append(node("strong","reply-label",fieldName+":"));
    const tone=type==="mức ưu tiên"?priorityTone(value):type==="tình trạng"?statusTone(value):"";
    if(type==="tình trạng")card.classList.add("state-"+tone);
    row.append(node("span","reply-value"+(type==="hạn"?" reply-due":"")+(tone?" tone-"+tone:""),value));
    card.append(row);
   }
   bubble.append(card);
   if(lines[i+1]==="")i++;
   continue;
  }
  const row=node("div","reply-line");
  if(!line.trim()){row.classList.add("reply-gap");bubble.append(row);continue}
  const guide=line.match(/^(\s*\d+\.\s*(?:Tạo deadline:|Xem danh sách công việc|Tra cứu deadline|Cập nhật ngày, giờ hoặc tên|Đặt mức ưu tiên:|Đánh dấu công việc đã hoàn thành|Xóa công việc))(.*)$/i);
  const greeting=line.match(/^(Chào bạn! Mình là DeadlineBot)(.*)$/i);
  const tip=line.match(/^(Khi sửa, xóa hoặc đánh dấu hoàn thành, bạn nhớ kèm )(mã số)(.*)$/i);
  const field=line.match(/^(\s*(?:\d+\.\s*)?[^:]{1,70}:)(.*)$/);
  if(guide){row.append(node("strong","reply-heading",guide[1]),document.createTextNode(guide[2]));}
  else if(greeting){row.append(node("strong","reply-heading",greeting[1]),document.createTextNode(greeting[2]));}
  else if(tip){row.append(document.createTextNode(tip[1]),node("strong","reply-heading",tip[2]),document.createTextNode(tip[3]));}
  else if(field){row.append(node("strong","reply-heading",field[1]),document.createTextNode(field[2]));}
  else if(i===0&&(lines[1]===""||lines.length>1))row.append(node("strong","reply-heading",line));
  else row.textContent=line;
  bubble.append(row);
 }
}
function appendMessage(role,text,typing=false){
 const row=node("div","message "+role+(typing?" typing":""));
 const icon=node("span","avatar",role==="user"?"B":"D");icon.setAttribute("aria-hidden","true");
 const bubble=node("div","bubble");
 if(role==="assistant"&&!typing)formatReply(bubble,text);else bubble.textContent=text;
 row.append(icon,bubble);$("conversation").append(row);row.scrollIntoView({block:"end"});return row;
}
function renderTasks(){
 const root=$("tasks");root.replaceChildren();const visible=tasks.filter(t=>filter==="all"||(filter==="done"?t.done:!t.done));$("task-count").textContent=visible.length;
 if(!visible.length){root.append(node("p","empty",filter==="done"?"Chưa có công việc đã hoàn thành.":"Chưa có công việc nào."));return}
 for(const t of visible){
  const state=t.done?"done":statusTone(t.status);
  const card=node("article","task state-"+state);
  const heading=node("div","task-heading");
  heading.append(node("span","task-number","#"+t.id),node("h3","task-name",t.name));card.append(heading);
  const due=node("div","task-due");
  due.append(node("span","task-due-label","Hạn"),node("strong","task-time",t.time),node("span","task-date",t.date.split("-").reverse().join("/")));
  card.append(due);
  const tags=node("div","task-tags");
  tags.append(node("span","tag tone-"+priorityTone(t.priority),"Ưu tiên "+t.priority.toLowerCase()),node("span","tag tone-"+state,t.status));card.append(tags);
  const actions=node("div","task-buttons");
  if(!t.done){const complete=node("button","complete-task","Hoàn thành");complete.type="button";complete.onclick=()=>changeTask(t,"complete");actions.append(complete)}
  const del=node("button","danger","Xóa");del.type="button";del.onclick=()=>{if(confirm("Xóa công việc "+t.name+"?"))changeTask(t,"delete")};actions.append(del);card.append(actions);root.append(card);
 }
}
document.querySelectorAll("[data-filter]").forEach(btn=>btn.onclick=()=>{filter=btn.dataset.filter;document.querySelectorAll("[data-filter]").forEach(b=>b.classList.toggle("active",b===btn));renderTasks()});
function show(result){
 currentUser=result.user||null;
 hide($("login"),!!currentUser);hide($("workspace"),!currentUser);hide($("sidebar-toggle"),!currentUser);
 $("sidebar").classList.remove("open");
 $("workspace").classList.remove("sidebar-collapsed");
 syncSidebar();
 $("welcome").textContent=currentUser?"Xin chào, "+currentUser.name:"Trợ lý quản lý công việc";
 $("logout").textContent=currentUser?.guest?"Thoát tài khoản khách":"Đăng xuất";
 $("conversation").replaceChildren();tasks=result.tasks||[];filter="pending";document.querySelectorAll("[data-filter]").forEach(b=>b.classList.toggle("active",b.dataset.filter===filter));renderTasks();
 if(currentUser){for(const [role,content] of (result.history||[]))appendMessage(role,content);$("message").focus()}else{$("auth-form").reset();setMode("login")}
}
async function enter(path,data){
 if(busy)return;busy=true;$("auth-submit").disabled=$("guest").disabled=true;err($("login-error"),"");
 try{show(await api(path,data))}catch(e){err($("login-error"),e.message)}
 finally{busy=false;$("auth-submit").disabled=$("guest").disabled=false}
}
$("auth-form").addEventListener("submit",e=>{e.preventDefault();enter("/api/auth",{mode:authMode,username:$("username").value,password:$("password").value,confirm:$("confirm").value})});
$("guest").addEventListener("click",()=>enter("/api/guest",{}));
$("logout").addEventListener("click",async()=>{if(busy)return;busy=true;$("logout").disabled=true;try{show(await api("/api/logout",{}))}catch(e){err($("chat-error"),e.message)}finally{busy=false;$("logout").disabled=false}});
async function changeTask(t,action){if(busy)return;busy=true;try{const result=await api("/api/tasks/"+t.id+"/"+action,{});tasks=result.tasks;renderTasks()}catch(e){err($("chat-error"),e.message)}finally{busy=false}}
$("message").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();$("chat-form").requestSubmit()}});

$("chat-form").addEventListener("submit",async e=>{
 e.preventDefault();if(busy||!currentUser)return;const message=$("message").value.trim();if(!message)return;
 busy=true;err($("chat-error"),"");$("message").value="";$("send").disabled=true;
 appendMessage("user",message);const typing=appendMessage("assistant","Đang xử lý…",true);
 try{const result=await api("/api/chat",{message});typing.remove();appendMessage("assistant",result.reply);tasks=result.tasks;renderTasks()}
 catch(ex){typing.remove();err($("chat-error"),ex.message);$("message").value=message}
 finally{busy=false;$("send").disabled=false;$("message").focus()}
});
(async()=>{hide($("loading"),false);try{show(await api("/api/session",{}))}catch(e){err($("login-error"),e.message)}finally{hide($("loading"),true)}})();
