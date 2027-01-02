const el = (id) => document.getElementById(id),
  out = el("output"),
  uuid = () => crypto.randomUUID();
const subjects = [
  "Octopus",
  "Cow",
  "Volcanoes",
  "Lake Baikal",
  "Wright brothers",
  "Apollo 11",
  "Moon",
  "Venus",
  "Mercury (planet)",
  "Diwali",
];
let reviewer = false,
  sequence = 0;
function node(tag, text, cls = "", parent = out) {
  const item = document.createElement(tag);
  item.className = cls;
  item.textContent = text;
  parent.append(item);
  return item;
}
function action(text, fn) {
  const b = node("button", text);
  b.onclick = fn;
}
const artwork = {
  Animals: "animals",
  "Solar System": "space",
  Geography: "geography",
  History: "history",
  Octopus: "octopus",
  Volcanoes: "volcanoes",
  Moon: "moon",
  Diwali: "diwali",
};
let visibleTopics = [];
let topicRequest = 0;
const form = el("controls");
let download;
function clearResult() {
  sequence++;
  for (const button of document.querySelectorAll("#submit,.explore button"))
    button.disabled = false;
  if (download) URL.revokeObjectURL(download);
  out.hidden = true;
  out.replaceChildren();
}
function heading(label, text) {
  out.hidden = false;
  out.replaceChildren();
  const close = node("button", "×", "close");
  close.setAttribute("aria-label", "Dismiss results");
  close.onclick = () => {
    clearResult();
    el("topic").focus();
  };
  node("small", label);
  if (text) node("h2", text);
  const top = out.getBoundingClientRect().top;
  if (top < 0 || top > innerHeight - 140) out.scrollIntoView({ block: "start" });
}
function choose(topic) {
  el("topic").value = topic;
  if (reviewer) {
    clearResult();
    if (topic !== "Venus") el("mode").value = "live";
    el("topic").focus();
  } else form.requestSubmit();
}
function view(flag) {
  clearResult();
  reviewer = flag;
  el("reader").setAttribute("aria-pressed", !flag);
  el("review").setAttribute("aria-pressed", flag);
  el("reviewFields").hidden = !flag;
  el("readFields").hidden = el("profile").hidden = el("surprise").hidden = flag;
  el("token").required = flag;
  el("title").textContent = flag ? "Check the evidence" : "What makes you curious?";
  el("verb").textContent = flag ? "Generate and verify" : "Find facts";
  el("topic").placeholder = flag ? "Enter a subject..." : "Search for a topic...";
  el("topic").value = "";
  el("mode").value = "live";
  el("browse").textContent = flag ? "Try a subject" : "Explore topics";
  el("hint").textContent = flag
    ? "Your token stays in this page."
    : "Demo readers last for this browser tab.";
  loadTopics();
}
async function loadTopics() {
  const request = ++topicRequest;
  el("topics").replaceChildren();
  el("more").replaceChildren();
  el("surprise").disabled = true;
  visibleTopics = [];
  let topics = subjects;
  if (!reviewer) {
    const params = new URLSearchParams({band: el("band").value, safety: el("safety").value});
    try {
      const response = await api("topics?" + params);
      if (request !== topicRequest) return;
      visibleTopics = topics = response.topics;
      el("surprise").disabled = !topics.length;
      el("hint").textContent = topics.length
        ? "Demo readers last for this browser tab."
        : "No topics match these settings yet.";
    } catch {
      if (request === topicRequest) el("hint").textContent = "Topics unavailable. You can still search.";
      return;
    }
  }
  for (const topic of topics) {
    const image = artwork[topic];
    const button = node("button", topic, image ? "tile" : "", el(image ? "topics" : "more"));
    button.onclick = () => choose(topic);
    if (image) {
      const img = node("img", "", "", button);
      img.alt = "";
      img.src = "/static/" + image + ".webp";
      const arrow = el("submit").querySelector("svg").cloneNode(true);
      arrow.setAttribute("aria-hidden", "true");
      button.append(arrow);
    }
  }
}
async function api(path, data, privateCall = false, readerKey) {
  const headers = { "Content-Type": "application/json" };
  if (readerKey) headers["X-Reader-Token"] = readerKey;
  if (privateCall) {
    if (location.protocol !== "https:" && !["127.0.0.1", "localhost"].includes(location.hostname))
      throw Error("Use HTTPS for reviewer access.");
    let demo = JSON.parse(sessionStorage.getItem("demo-session"));
    if (!demo || Number(demo.token.split(".")[1]) * 1000 <= Date.now()) {
      demo = await api("readers", {});
      sessionStorage.setItem("demo-session", JSON.stringify(demo));
    }
    headers["X-Reader-Token"] = demo.token;
    headers.Authorization = "Bearer " + el("token").value.trim();
    headers["Idempotency-Key"] = uuid();
  }
  const res = await fetch("/v1/" + path, {
    headers,
    method: data ? "POST" : "GET",
    body: data ? JSON.stringify(data) : undefined,
  });
  const json = await res.json();
  if (!res.ok) throw Error(typeof json.detail === "string" ? json.detail : "Check your input.");
  return json;
}
async function task(fn) {
  clearResult();
  const seq = sequence;
  const buttons = document.querySelectorAll("#submit,.explore button");
  for (const button of buttons) button.disabled = true;
  try {
    await fn(seq);
  } catch (e) {
    if (seq === sequence) heading("REQUEST STOPPED", e.message);
  } finally {
    if (seq === sequence) for (const button of buttons) button.disabled = false;
  }
}
async function read(seq, topic) {
  heading("Searching", topic);
  const person = el("person").value;
  const key = "session:" + person;
  let session = JSON.parse(sessionStorage.getItem(key));
  if (!session || Number(session.token.split(".")[1]) * 1000 <= Date.now()) {
    session = await api("readers", {});
    sessionStorage.setItem(key, JSON.stringify(session));
  }
  const { request_id } = await api("request-id", {}, false, session.token);
  if (seq !== sequence) return;
  const result = await api(
    "fetch",
    {
      topic,
      reader_id: session.reader_id,
      request_id,
      band: el("band").value,
      safety: el("safety").value,
    },
    false,
    session.token,
  );
  if (seq !== sequence) return;
  if (result.choices) {
    heading("CHOOSE A MEANING", "Which one did you mean?");
    for (const choice of result.choices)
      action(choice, () => {
        el("topic").value = choice;
        el("controls").requestSubmit();
      });
    return;
  }
  const label = person + "   /   " + topic;
  if (result.state === "preparing") {
    heading(label, "Preparing this topic");
    node("p", "Checking sources. Try again in " + result.retry_after + " seconds.");
    action("Check again", () => form.requestSubmit());
    return;
  }
  if (!result.facts.length) {
    if (result.status === "unknown_topic") {
      heading(label, "No matching topic");
      node("p", "Check the spelling or choose a topic below.");
    } else if (result.state === "filtered") {
      heading(label, "No facts match these settings");
      node("p", "Choose another topic or check your age and safety settings.");
    } else if (result.state === "exhausted") {
      heading(label, "No unseen facts here");
      node("p", "You’ve seen all the matching facts. Try a different topic.");
    } else {
      heading(label, "No facts published yet");
      node("p", "There are no published facts for this topic. Try another topic for now.");
    }
    return;
  }
  heading(label);
  for (const fact of result.facts) {
    node("h2", fact.sentence, "line");
    sourceLink(fact, out);
  }
  node(
    "p",
    result.facts.length +
      (result.facts.length === 1 ? " fact" : " facts") +
      " · Repeats filtered across topics",
    "muted",
  );
}
function sourceLink(item, parent) {
  const url = item.source || item.url;
  if (!url || !url.startsWith("https://")) return;
  const a = node(
    "a",
    [item.credit || item.publisher || "Source", item.license].filter(Boolean).join(" · ") + " ↗",
    "",
    parent,
  );
  a.href = url;
  a.target = "_blank";
  a.rel = "noreferrer";
}
async function review(seq, path, data) {
  heading("CHECKING", "Waiting for the worker…");
  const job = (await api(path, data, true)).job_id;
  for (let i = 0; i < 180 && seq === sequence; i++) {
    const run = await api("jobs/" + job, null, true);
    if (seq !== sequence) return;
    if (run.status === "failed") throw Error("Evidence unavailable. No new publication.");
    if (run.status === "complete") {
      const r = run.report;
      heading(
        run.input,
        r.kept ? r.kept.length + " kept · " + r.rejected.length + " rejected" : "Replay",
      );
      if (!r.items?.length) node("p", r.reason || "No supporting evidence");
      for (const item of [...(r.items || [])].sort(
        (a, b) => (a.rank ?? Infinity) - (b.rank ?? Infinity),
      )) {
        const row = node("details", "", "line");
        row.open = item.decision === "kept";
        node("summary", item.decision + " · " + item.text, "", row);
        for (const [key, value] of Object.entries(item.states))
          node("p", key + " · " + value + " — " + item.reasons[key], "muted", row);
        node("p", "Model API cost $" + item.cost.provider_usd, "muted", row);
        sourceLink(item.evidence, row);
        if (item.claim_id && item.decision === "kept") {
          const reason = node("input", "", "", row);
          reason.placeholder = "Reason for withdrawal";
          reason.maxLength = 200;
          const b = node("button", "Withdraw", "", row);
          b.onclick = async () => {
            if (!reason.value.trim()) {
              reason.focus();
              return;
            }
            b.disabled = true;
            try {
              await api(
                "admin/claims/" + item.claim_id + "/withdraw",
                { reason: reason.value.trim() },
                true,
              );
              b.textContent = "Withdrawn";
            } catch (e) {
              node("p", e.message, "", row);
              b.disabled = false;
            }
          };
        }
      }
      action("Replay checks", () => task((s) => review(s, "runs/" + job + "/replay", {})));
      const a = node("a", "Download audit record", "", out);
      a.href = download = URL.createObjectURL(
        new Blob([JSON.stringify(run, null, 2)], { type: "application/json" }),
      );
      a.download = job + ".json";
      return;
    }
    await new Promise((r) => setTimeout(r, 600));
  }
  if (seq === sequence) throw Error("Run pending. Check job " + job);
}
el("controls").onsubmit = (e) => {
  e.preventDefault();
  const topic = el("topic").value.trim();
  if (!topic) {
    el("topic").value = "";
    el("topic").reportValidity();
    return;
  }
  task((seq) =>
    reviewer ? review(seq, "generations", { topic, mode: el("mode").value }) : read(seq, topic),
  );
};
el("reader").onclick = () => view(false);
el("review").onclick = () => view(true);

el("person").onchange = () => {
  clearResult();
  el("avatar").textContent = el("person").value.slice(-1);
  el("avatar").classList.toggle("alt", el("person").selectedIndex === 1);
};
el("band").onchange = el("safety").onchange = () => {
  clearResult();
  loadTopics();
};
el("mode").onchange = () => {
  clearResult();
};
el("surprise").onclick = () => {
  if (!visibleTopics.length) return;
  const choices = visibleTopics.filter((t) => t !== el("topic").value);
  if (!choices.length) choices.push(visibleTopics[0]);
  choose(choices[Math.floor(Math.random() * choices.length)]);
};
view(false);
el("person").onchange();
