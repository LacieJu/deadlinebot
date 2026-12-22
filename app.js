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
function appendMessage(role,text,typing=false){const row=node("div","message "+role+(typing?" typing":""));const icon=node("span","avatar",role==="user"?"B":"D");icon.setAttribute("aria-hidden","true");row.append(icon,node("div","bubble",text));$("conversation").append(row);row.scrollIntoView({block:"end"});return row}
function renderTasks(){const root=$("tasks");root.replaceChildren();const visible=tasks.filter(t=>filter==="all"||(filter==="done"?t.done:!t.done));$("task-count").textContent=visible.length;
 if(!visible.length){root.append(node("p","empty",filter==="done"?"Chưa có công việc đã hoàn thành.":"Chưa có công việc nào."));return}
 for(const t of visible){const card=node("article","task");card.append(node("h3","",t.id+". "+t.name),node("p","",t.time+" · "+t.date.split("-").reverse().join("/")));
  const priority=node("span","tag"+(t.priority==="Cao"?" high":""),"Ưu tiên "+t.priority.toLowerCase());
  const status=node("span","tag"+(t.done?" done":t.status==="Quá hạn"?" high":""),t.status);card.append(priority,status);
  const actions=node("div","task-buttons");
  if(!t.done){const complete=node("button","","Hoàn thành");complete.type="button";complete.onclick=()=>changeTask(t,"complete");actions.append(complete)}
  const del=node("button","danger","Xóa");del.type="button";del.onclick=()=>{if(confirm("Xóa công việc "+t.name+"?"))changeTask(t,"delete")};actions.append(del);card.append(actions);root.append(card)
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
(async()=>{hide($("loading"),false);try{show(await api("/api/session"))}catch(e){err($("login-error"),e.message)}finally{hide($("loading"),true)}})();
