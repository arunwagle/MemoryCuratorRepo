"use strict";
const app = "memory-curator";
const prompts = [
  ["Highlights","Create a photo album"], ["Complete book","Make a complete photo album"],
  ["Album bundle","Create an album bundle"], ["Slideshow","Make a floating photo slideshow"],
  ["Reels","Make Instagram reels"], ["One reel","Create a reel"],
  ["Themed reel","Create a portrait reel of waterfalls"], ["Timeline","Make a chronological video"],
  ["Documentary","Make a documentary"], ["Time capsule","Create a searchable archive"],
  ["Everything","Create all products"], ["Last run","What did my last run cost?"],
  ["Monthly usage","Show monthly token usage"], ["Estimate","Estimate a documentary"],
  ["Re-render","Re-render a photo album"]
];
const money = cents => "$" + (cents/100).toFixed(2);
let pending, sending = false, listening, lastList, lastJobs, ready = false, focused = false;
for (const [label,request] of prompts) {
  const b = node("button",label);
  b.type = "button";
  b.dataset.request = request;
  b.title = request;
  b.onclick = () => { el("request").value = request; mark(); };
  el("choices").append(b);
}
function mark() {
  for (const b of el("choices").children)
    b.setAttribute("aria-pressed",String(b.dataset.request === el("request").value.trim()));
}
mark();
el("request").oninput = mark;
function lock() { location.replace("/"); }
function update() {
  el("submit").disabled = !ready || sending || !!listening;
  el("mic").disabled = !ready || sending || !!listening;
  el("stop").hidden = !listening;
  el("mic").setAttribute("aria-pressed",String(!!listening));
  el("mic-label").textContent = listening ? "Listening…" : "Speak & send";
  el("submit").textContent = sending ? "Sending…" : "Send request";
}
function display({apps,jobs}) {
  const collections = apps.find(a => a.id === app).state.collections;
  if (JSON.stringify(collections) !== lastList) {
    const select = el("collection"), prior = select.value;
    select.replaceChildren(...collections.map(name => new Option(name,name)));
    if (prior) select.value = prior;
    else if (collections.includes("Sample trip")) select.value = "Sample trip";
    lastList = JSON.stringify(collections);
  }
  ready = true;
  update();
  const mine = jobs.filter(j => j.app === app);
  const key = JSON.stringify(mine);
  if (key === lastJobs) return;
  const open = new Set([...el("jobs").querySelectorAll("details[open]")].map(n => n.id));
  el("jobs").replaceChildren(...(mine.length ? mine.map(card) : [node("p","Your first request will appear here.","empty")]));
  for (const id of open) if (el(id)) el(id).open = true;
  lastJobs = key;
  if (!focused && location.hash) {
    el(location.hash.slice(1))?.scrollIntoView();
    focused = true;
  }
}
function card(j) {
  const box = node("article","","job " + j.status);
  box.id = "job-" + j.id;
  const head = node("div","","job-head");
  head.append(node("h3",j.payload.title),node("span",j.status === "approval" ? "Needs approval" :
    j.status[0].toUpperCase() + j.status.slice(1),"badge"));
  box.append(head,node("p",j.payload.request),node("p",[j.payload.collection,new Date(j.created*1000).toLocaleString()].filter(Boolean).join(" · "),"meta"));
  const q = j.quote;
  if (q) {
    const limit = j.approved ? q.upper : q.cap;
    box.append(node("p","Estimated total " + money(q.total),"quote"),
      node("p","Planning allowance " + money(q.upper) + (j.approved ? " · Approved " : " · Budget ") + money(limit)),
      node("p",q.upper > limit ? "Over budget by " + money(q.upper-limit) : money(limit-q.upper) + " remaining"),
      node("p","API equivalent only. Local processing has no API fee. Host billing is separate.","meta"));
    const d = node("details");
    d.id = "estimate-" + j.id;
    d.append(node("summary","Estimate details"),node("p",q.basis + " · " + q.calibration.matching_runs + " matching runs"));
    for (const [stage,cost] of Object.entries(q.stages)) d.append(node("p",stage + " · " + cost));
    for (const m of q.models) {
      d.append(node("p",m.model + " · " + m.context + " context"));
      for (const [key,n] of Object.entries(m.tokens))
        d.append(node("p",key.replace("_"," ") + " · " + n + " tokens at " + m.rates_usd_per_million[key] + " per million"));
    }
    box.append(d);
  }
  box.append(node("p",j.message));
  if (j.status === "approval") {
    for (const [action,label] of [["approve","Approve " + money(q.upper)],["cancel","Cancel request"]]) {
      const b = node("button",label,action === "cancel" ? "secondary" : "");
      b.onclick = async () => {
        b.disabled = true;
        try {
          await api("jobs/" + j.id + "/decision",{decision:action,quote:q.id});
          await refresh();
        } catch(e) { b.disabled = false; box.append(node("p",e.message,"error")); }
      };
      box.append(b);
    }
  }
  if (j.details?.runs && !j.details.coverage)
    for (const id of j.details.runs) box.append(node("p","Run " + id,"meta"));
  if (j.details?.coverage) {
    const r = j.details;
    box.append(node("p","Measured API equivalent · " + (r.api_equivalent_usd ?? "Unknown")),
      node("p",r.coverage.measured_runs + " measured · " + r.coverage.unmetered_runs + " unmetered"),
      node("p",r.basis));
    for (const [period,v] of Object.entries(r.periods)) box.append(node("p",period + " · " + v.api_equivalent_usd));
    for (const m of r.breakdown) {
      box.append(node("p",m.model + " · " + m.context + " context"));
      for (const [key,v] of Object.entries(m.items)) box.append(node("p",key.replace("_"," ") + " · " + v.tokens + " tokens at " + v.usd_per_million + " per million"));
    }
    for (const id of r.unmetered_run_ids) box.append(node("p","Unmetered run · " + id));
    for (const r1 of r.runs) box.append(node("p","Edition " + r1.edition + " · " + r1.run_id + " · " + r1.api_equivalent_usd));
  }
  j.files.forEach((name,i) => {
    const a = node("a",j.files.length === 1 && name.endsWith(".pdf") ? "Open PDF" : name,"pdf");
    a.href = "/api/jobs/" + j.id + "/files/" + i;
    box.append(a);
  });
  return box;
}
el("create").onsubmit = async e => {
  e.preventDefault();
  if (sending || !ready || listening) return;
  const data = {app,collection:el("collection").value,request:el("request").value.trim(),
                budget:Math.round(el("budget").valueAsNumber*100)};
  const body = JSON.stringify(data);
  if (pending?.body !== body) pending = {body,key:crypto.randomUUID()};
  sending = true;
  update();
  message("job-error");
  try {
    const result = await api("jobs",{...data,key:pending.key});
    pending = null;
    await refresh();
    el("job-" + result.id)?.scrollIntoView({block:"nearest"});
  } catch(e) {
    if (e.status === 401 || e.status === 403) lock();
    else message("job-error",e.status ? e.message : "Connection lost. Retry the same request.");
  } finally { sending = false; update(); }
};
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!Speech) {
  el("mic").hidden = true;
  message("voice-help","For voice input, tap the keyboard microphone in Your request, then Send request.");
}
function cancelVoice() {
  const rec = listening;
  listening = null;
  rec?.abort();
  message("heard");
  update();
}
el("stop").onclick = cancelVoice;
document.addEventListener("visibilitychange",() => { if (document.hidden && listening) cancelVoice(); });
el("mic").onclick = () => {
  if (listening || sending) return;
  const rec = new Speech();
  rec.lang = "en-US";
  rec.continuous = false;
  rec.interimResults = true;
  listening = rec;
  update();
  message("heard","Listening for one request…");
  rec.onresult = e => {
    if (listening !== rec) return;
    const result = e.results[e.resultIndex];
    const text = result[0].transcript.trim();
    message("heard",text);
    if (!result.isFinal || !text) return;
    listening = null;
    rec.stop();
    update();
    el("request").value = text;
    mark();
    el("create").requestSubmit();
  };
  rec.onerror = rec.onend = () => {
    if (listening !== rec) return;
    listening = null;
    update();
    message("heard","No final phrase received. Check speech access or use keyboard dictation.");
  };
  try { rec.start(); } catch { rec.onerror(); }
};
