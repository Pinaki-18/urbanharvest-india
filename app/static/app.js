
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
let currentUser = null;
function setAuthMode(mode){
  const registering = mode === "register";
  $("#loginForm").hidden = registering;
  $("#registerForm").hidden = !registering;
  $("#authTitle").textContent = registering ? "Create your account" : "Sign in";
  $("#authSubtitle").textContent = registering ? "Create an account to start planning your home farm." : "Sign in to continue to your UrbanHarvest dashboard.";
  $("#authSwitchText").textContent = registering ? "Already have an account?" : "New to UrbanHarvest?";
  $("#authSwitchBtn").textContent = registering ? "Sign in" : "Create an account";
}
function enterApp(user){
  currentUser = user;
  $("#accountEmail").textContent = user.email;
  document.body.classList.remove("signed-out");
  showView("dashboard");
}
async function initializeApp(){
  try{
    const user = await api("/api/auth/me");
    enterApp(user);
  }catch{
    document.body.classList.add("signed-out");
    setAuthMode("login");
  }
}
$("#authSwitchBtn").addEventListener("click",()=>setAuthMode($("#registerForm").hidden ? "register" : "login"));
$("#loginForm").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const fd=new FormData(form);
  try{
    const user=await api("/api/auth/login",{method:"POST",body:JSON.stringify({email:fd.get("email"),password:fd.get("password")})});
    enterApp(user);
    toast("Signed in successfully.");
  }catch(err){toast(err.message)}
});
$("#registerForm").addEventListener("submit",async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const fd=new FormData(form);
  try{
    const user=await api("/api/auth/register",{method:"POST",body:JSON.stringify({email:fd.get("email"),password:fd.get("password")})});
    enterApp(user);
    toast("Account created successfully.");
  }catch(err){toast(err.message)}
});
$("#logoutBtn").addEventListener("click",async()=>{
  try{await api("/api/auth/logout",{method:"POST"});currentUser=null;document.body.classList.add("signed-out");setAuthMode("login");toast("You have been logged out.");}
  catch(err){toast(err.message)}
});
let activeGardenId = localStorage.getItem("uh_active_garden") || "";
let deferredInstall = null;
const money = n => "₹" + Number(n||0).toLocaleString("en-IN");
function toast(msg){const el=$("#toast");el.textContent=msg;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),2600)}
async function api(url, opts={}) {
  const res = await fetch(url,{credentials:"same-origin",headers:{"Content-Type":"application/json"},...opts});
  if(!res.ok){let msg="Request failed";try{msg=(await res.json()).detail||msg}catch{};throw new Error(msg)}
  return res.json();
}
function showView(name){
  $$(".view").forEach(v=>v.classList.remove("active"));
  $("#view-"+name).classList.add("active");
  $$(".nav-link").forEach(b=>b.classList.toggle("active",b.dataset.view===name));
  if(name==="dashboard") loadDashboard();
  if(name==="tasks") loadTasks();
  if(name==="harvest") loadHarvests();
  window.scrollTo({top:0,behavior:"smooth"});
}
$$("[data-view]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
$$("[data-go]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.go)));
$("#today").textContent=new Date().toLocaleDateString("en-IN",{weekday:"long",day:"numeric",month:"short",year:"numeric"});

function getFormData(){
  const f=$("#plannerForm");
  const fd=new FormData(f);
  return {
    name:fd.get("name")||"My Home Farm", city:fd.get("city")||"", pin_code:fd.get("pin_code")||"",
    space_type:fd.get("space_type"), area_sqft:Number(fd.get("area_sqft")),
    sunlight:fd.get("sunlight"), water:fd.get("water"), electricity:fd.get("electricity"),
    household_size:Number(fd.get("household_size")||4), daily_minutes:Number(fd.get("daily_minutes")||15),
    budget:Number(fd.get("budget")||0), preferences:fd.getAll("preferences"),
    equipment:fd.getAll("equipment"), aquaculture_interest:false
  };
}
function renderPlan(plan, saved=false){
  const s=plan.summary;
  $("#planResult").hidden=false;
  $("#planResult").innerHTML=`
    <div class="plan-header"><p class="eyebrow">YOUR STARTER PLAN ${saved?"· SAVED":"· PREVIEW"}</p><h2>${escapeHtml(s.site)}</h2><p class="muted">${s.total_area_sqft} sq. ft. total · ${s.estimated_usable_area_sqft} sq. ft. estimated usable · household of ${s.household_size}</p></div>
    <div class="plan-columns">
      <article class="panel"><h3>Illustrative space allocation</h3>${plan.zones.map(z=>`<div class="zone-row"><span>${escapeHtml(z.name)}</span><b>${z.area_sqft} sq. ft.</b></div>`).join("")}<p class="muted">These are editable planning estimates, not construction drawings.</p></article>
      <article class="panel"><h3>Suggested crop mix</h3>${plan.crops.map(c=>`<div class="crop-card"><b>${escapeHtml(c.name)}</b> <span class="tag">${escapeHtml(c.category)}</span><p>${escapeHtml(c.why)}</p><p><b>Method:</b> ${escapeHtml(c.method)} · <b>Cycle:</b> approx. ${c.cycle} days</p></div>`).join("")}</article>
    </div>
    <div class="content-grid"><article class="panel"><h3>Phased setup checklist</h3><ol>${plan.setup_steps.map(x=>`<li class="task-meta" style="margin:10px 0;line-height:1.6">${escapeHtml(x)}</li>`).join("")}</ol></article>
    <article class="panel"><h3>Budget guidance</h3><p class="task-meta" style="line-height:1.7">${escapeHtml(plan.budget_guidance)}</p><h3 style="margin-top:18px">Safety gates</h3>${plan.safety.map(x=>`<p class="task-meta" style="line-height:1.6">• ${escapeHtml(x)}</p>`).join("")}</article></div>
    <div class="safety-strip"><b>Important</b><span>${escapeHtml(plan.aquaculture_note)}</span></div>`;
  $("#planResult").scrollIntoView({behavior:"smooth",block:"start"});
}
function escapeHtml(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
$("#previewBtn").addEventListener("click",async()=>{
  try{const data=getFormData();if(!data.area_sqft||data.area_sqft<=0)throw new Error("Enter a valid area.");const plan=await api("/api/plan",{method:"POST",body:JSON.stringify(data)});renderPlan(plan,false);toast("Recommendation preview generated.");}
  catch(e){toast(e.message)}
});
$("#plannerForm").addEventListener("submit",async e=>{
  e.preventDefault();
  try{const data=getFormData();if(!data.area_sqft||data.area_sqft<=0)throw new Error("Enter a valid area.");const result=await api("/api/gardens",{method:"POST",body:JSON.stringify(data)});activeGardenId=result.id;localStorage.setItem("uh_active_garden",activeGardenId);renderPlan(result.plan,true);toast("Your farm plan has been saved.");}
  catch(e){toast(e.message)}
});
async function loadDashboard(){
  try{
    const [gardens,tasks]=await Promise.all([api("/api/gardens"),api("/api/tasks")]);
    $("#statFarms").textContent=gardens.length;
    $("#statTasks").textContent=tasks.filter(t=>!t.done).length;
    const list=$("#gardenList");
    if(!gardens.length)list.innerHTML='<div class="empty">No farm yet. Create your first home farm.</div>';
    else list.innerHTML=gardens.map(g=>`<div class="garden-item"><div><b>${escapeHtml(g.name)}</b><small>${escapeHtml(g.city||"Location not set")} · ${escapeHtml(g.space_type)}</small></div><span class="garden-area">${g.area_sqft} sq. ft.</span></div>`).join("");
    let total=0;
    for(const g of gardens){const h=await api(`/api/gardens/${g.id}/harvests`);total+=h.reduce((a,x)=>a+Number(x.quantity_kg),0)}
    $("#statHarvest").textContent=total.toFixed(2)+" kg";
    const sel=$("#harvestGarden");sel.innerHTML=gardens.map(g=>`<option value="${g.id}">${escapeHtml(g.name)} · ${g.area_sqft} sq. ft.</option>`).join("");
    if(activeGardenId && gardens.some(g=>g.id===activeGardenId))sel.value=activeGardenId;
  }catch(e){toast(e.message)}
}
async function loadTasks(){
  try{const tasks=await api("/api/tasks");const el=$("#taskList");
    if(!tasks.length){el.innerHTML='<div class="empty">Create a farm to generate your first tasks.</div>';return}
    el.innerHTML=tasks.map(t=>`<label class="task-row ${t.done?"done":""}"><input type="checkbox" data-task="${t.id}" ${t.done?"checked":""}><div><div class="task-title">${escapeHtml(t.title)}</div><div class="task-meta">${escapeHtml(t.category)} · ${escapeHtml(t.due_date)}</div></div></label>`).join("");
    $$("[data-task]").forEach(cb=>cb.addEventListener("change",async()=>{try{await api(`/api/tasks/${cb.dataset.task}`,{method:"PATCH",body:JSON.stringify({done:cb.checked})});loadTasks();loadDashboard()}catch(e){toast(e.message)}}));
  }catch(e){toast(e.message)}
}
$("#harvestForm").addEventListener("submit",async e=>{
  e.preventDefault();const f=e.currentTarget;const gid=$("#harvestGarden").value;
  if(!gid){toast("Create a farm first.");return}
  const fd=new FormData(f);
  try{await api(`/api/gardens/${gid}/harvests`,{method:"POST",body:JSON.stringify({crop:fd.get("crop"),quantity_kg:Number(fd.get("quantity_kg")),harvest_date:fd.get("harvest_date")||null,notes:fd.get("notes")||""})});f.reset();toast("Harvest saved.");loadHarvests();loadDashboard()}
  catch(e){toast(e.message)}
});
async function loadHarvests(){
  try{const gardens=await api("/api/gardens");const sel=$("#harvestGarden");sel.innerHTML=gardens.map(g=>`<option value="${g.id}">${escapeHtml(g.name)}</option>`).join("");
    if(activeGardenId&&gardens.some(g=>g.id===activeGardenId))sel.value=activeGardenId;
    const all=[];for(const g of gardens){const h=await api(`/api/gardens/${g.id}/harvests`);h.forEach(x=>all.push({...x,garden:g.name}))}
    all.sort((a,b)=>b.harvest_date.localeCompare(a.harvest_date));
    $("#harvestList").innerHTML=all.length?all.map(h=>`<div class="harvest-entry"><span><b>${escapeHtml(h.crop)}</b><small class="task-meta" style="display:block">${escapeHtml(h.garden)} · ${h.harvest_date}</small></span><strong>${Number(h.quantity_kg).toFixed(2)} kg</strong></div>`).join(""):'<div class="empty">No harvests recorded yet.</div>';
  }catch(e){toast(e.message)}
}
let assistantImageData = "";
let readAssistantAnswers = true;
$("#assistantImage").addEventListener("change",async e=>{
  const file=e.target.files?.[0]; assistantImageData="";
  if(!file){$("#imagePreview").hidden=true;return}
  if(!["image/jpeg","image/png","image/webp"].includes(file.type)){toast("Choose a JPG, PNG or WebP image.");e.target.value="";return}
  if(file.size>5*1024*1024){toast("Choose an image smaller than 5 MB.");e.target.value="";return}
  const reader=new FileReader();
  reader.onload=()=>{assistantImageData=String(reader.result||"");$("#imagePreview").innerHTML=`<img src="${assistantImageData}" alt="Selected plant photo"><button type="button" id="removeAssistantImage" class="text-btn">Remove photo</button>`;$("#imagePreview").hidden=false;$("#removeAssistantImage").addEventListener("click",()=>{$("#assistantImage").value="";assistantImageData="";$("#imagePreview").hidden=true;$("#imagePreview").innerHTML=""})};
  reader.onerror=()=>toast("Could not read this image.");
  reader.readAsDataURL(file);
});
$("#readAloudBtn").addEventListener("click",()=>{readAssistantAnswers=!readAssistantAnswers;$("#readAloudBtn").textContent=readAssistantAnswers?"🔊 Read answers: On":"🔊 Read answers: Off";if(!readAssistantAnswers&&"speechSynthesis" in window)speechSynthesis.cancel()});
$("#voiceBtn").addEventListener("click",()=>{
  const SpeechRecognition=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!SpeechRecognition){toast("Voice input is not supported in this browser. Try Chrome.");return}
  const recognition=new SpeechRecognition();recognition.lang=({"English":"en-IN","Hindi":"hi-IN","Odia":"or-IN","Bengali":"bn-IN","Telugu":"te-IN","Tamil":"ta-IN","Marathi":"mr-IN","Gujarati":"gu-IN","Kannada":"kn-IN","Malayalam":"ml-IN","Punjabi":"pa-IN"})[$("#assistantLanguage").value]||"en-IN";
  recognition.interimResults=false;recognition.maxAlternatives=1;
  recognition.onresult=event=>{$("#chatForm").elements.question.value=event.results[0][0].transcript};
  recognition.onerror=()=>toast("Voice input could not start. Check microphone permission.");
  recognition.start();
});
async function sendAssistantMessage(translateOnly=false){
  const form=$("#chatForm");const input=form.elements.question;const original=input.value.trim();
  if(translateOnly&&!original){toast("Enter the text you want to translate.");return}
  if(!original&&!assistantImageData){toast("Enter a question or attach a plant photo.");return}
  const language=$("#assistantLanguage").value;
  const question=translateOnly
    ? "Translate the following text into "+language+". Preserve the meaning and agricultural terminology. Do not add new advice or facts:\\n\\n"+original
    : (original||"Please inspect this plant and describe visible symptoms, possible causes and safe next steps.");
  const messages=$("#chatMessages");
  messages.insertAdjacentHTML("beforeend",`<div class="bubble user">${escapeHtml(translateOnly?"Translate to "+language+": "+original:(original||"Please inspect this plant photo."))}${assistantImageData?" · 📷 Photo attached":""}</div>`);
  input.value="";
  const send=form.querySelector('button[type="submit"]');send.disabled=true;send.textContent="Thinking…";$("#translateBtn").disabled=true;
  try{
    const result=await api("/api/assistant",{method:"POST",body:JSON.stringify({question,language,image_data:translateOnly?null:(assistantImageData||null)})});
    messages.insertAdjacentHTML("beforeend",`<div class="bubble bot">${escapeHtml(result.answer).replace(/\\n/g,"<br>")}<br><small class="assistant-mode">${escapeHtml(result.mode==="ai"?"AI assistant":"Basic guidance")} · ${escapeHtml(result.prototype_notice)}</small></div>`);
    if(readAssistantAnswers&&"speechSynthesis" in window){speechSynthesis.cancel();const utterance=new SpeechSynthesisUtterance(result.answer);const voiceLang=({"English":"en-IN","Hindi":"hi-IN","Odia":"or-IN","Bengali":"bn-IN","Telugu":"te-IN","Tamil":"ta-IN","Marathi":"mr-IN","Gujarati":"gu-IN","Kannada":"kn-IN","Malayalam":"ml-IN","Punjabi":"pa-IN"})[language]||"en-IN";utterance.lang=voiceLang;speechSynthesis.speak(utterance)}
    assistantImageData="";$("#assistantImage").value="";$("#imagePreview").hidden=true;$("#imagePreview").innerHTML="";
    messages.scrollTop=messages.scrollHeight;
  }catch(err){toast(err.message)}
  finally{send.disabled=false;send.textContent="Send";$("#translateBtn").disabled=false}
}
$("#chatForm").addEventListener("submit",e=>{e.preventDefault();sendAssistantMessage(false)});
$("#translateBtn").addEventListener("click",()=>sendAssistantMessage(true));
window.addEventListener("beforeinstallprompt",e=>{e.preventDefault();deferredInstall=e;$("#installBtn").hidden=false});
$("#installBtn").addEventListener("click",async()=>{if(!deferredInstall){toast("Use your browser menu to install or add to home screen.");return}deferredInstall.prompt();deferredInstall=null;$("#installBtn").hidden=true});
if("serviceWorker" in navigator)window.addEventListener("load",()=>navigator.serviceWorker.register("/static/sw.js").catch(()=>{}));
initializeApp();
