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
const categories = [
  "Animals",
  "Solar System",
  "Geography",
  "History",
  "Nature",
  "Chemistry",
  "Festivals",
];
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
  if (flag === reviewer && el("topics").children.length) return;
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
  el("topics").replaceChildren();
  el("more").replaceChildren();
  const topics = flag
    ? subjects
    : [...new Set([...Object.keys(artwork), ...categories, ...subjects])];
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
async function api(path, data, privateCall = false) {
  const headers = { "Content-Type": "application/json" };
  if (privateCall) {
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
  let reader = sessionStorage.getItem(person);
  if (!reader) {
    reader = uuid();
    sessionStorage.setItem(person, reader);
  }
  const { request_id } = await api("request-id", {});
  if (seq !== sequence) return;
  const result = await api("fetch", {
    topic,
    reader_id: reader,
    request_id,
    band: el("band").value,
    safety: el("safety").value,
  });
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
  if (!result.facts.length) {
    heading(
      label,
      result.status === "unknown_topic" ? "No matching topic" : "No unseen facts here",
    );
    node("p", "Try another topic or choose a broader category.");
    return;
  }
  heading(label);
  for (const fact of result.facts) node("h2", fact.sentence, "line");
  node(
    "p",
    result.facts.length +
      (result.facts.length === 1 ? " fact" : " facts") +
      " · Repeats filtered across topics",
    "muted",
  );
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
      if (!r.candidate) {
        heading("NO VERIFIED FACT", run.input);
        node("p", (r.reason || "No supporting evidence").replaceAll("_", " "));
        node("p", "No new facts were published. Try a more specific name.");
        return;
      }
      heading(r.decision.toUpperCase() + "   /   " + run.input, r.candidate.text);
      const tags = node("div", "", "tags");
      for (const [key, value] of Object.entries(r.candidate.states)) {
        const t = node(
          "span",
          (value === "pass" ? "✓ " : "• ") + key,
          value === "pass" ? "" : "bad",
          tags,
        );
        t.title = r.candidate.reasons[key];
      }
      node(
        "p",
        r.version +
          " · $" +
          r.api_usd +
          " provider cost · " +
          r.source_requests +
          " source requests",
        "muted",
      );
      for (const source of r.evidence) {
        const row = node("div", "", "line");
        const link = node("a", new URL(source.url).hostname + " ↗", "", row);
        link.href = source.url;
        link.target = "_blank";
        link.rel = "noreferrer";
        node(
          "p",
          source.excerpt ||
            source.observations.map((x) => x.attribute + " " + x.days + " Earth days").join(" · "),
          "",
          row,
        );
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
el("band").onchange = el("safety").onchange = clearResult;
el("mode").onchange = () => {
  clearResult();
  if (el("mode").value === "fixture") el("topic").value = "Venus";
};
el("surprise").onclick = () => {
  const choices = [...subjects, "Water", "Japan", "Giraffe"].filter((t) => t !== el("topic").value);
  choose(choices[Math.floor(Math.random() * choices.length)]);
};
view(false);
el("person").onchange();
