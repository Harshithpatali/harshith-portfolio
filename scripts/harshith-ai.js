(() => {
  const API_BASE = (window.HARSHITH_AI_API_URL || "https://harshith-ai-career-assistant.onrender.com").replace(/\/$/, "");
  const history = [];
  const root = document.createElement("div");
  root.innerHTML = `
    <button class="hai-launcher" type="button" aria-expanded="false" aria-controls="haiPanel"><span class="hai-dot"></span> Ask Harshith AI</button>
    <section class="hai-panel" id="haiPanel" role="dialog" aria-label="Harshith AI career assistant" aria-modal="false" data-open="false">
      <header class="hai-header">
        <div class="hai-heading"><div class="hai-avatar" aria-hidden="true">HD</div><div><p class="hai-title">Harshith AI</p><p class="hai-subtitle">PERSONAL CAREER ASSISTANT</p></div></div>
        <button class="hai-close" type="button" aria-label="Close chat">×</button>
      </header>
      <div class="hai-disclosure">AI assistant · Answers are grounded in the published résumé, portfolio and public GitHub projects.</div>
      <div class="hai-messages" aria-live="polite">
        <div class="hai-message assistant">Hello! I can help with questions about Harshith’s experience, skills, projects, methods and published work. What would you like to know?</div>
      </div>
      <div class="hai-suggestions">
        <button class="hai-suggestion" type="button">Tell me about his experience</button>
        <button class="hai-suggestion" type="button">Show his strongest projects</button>
        <button class="hai-suggestion" type="button">What is his technical stack?</button>
      </div>
      <form class="hai-composer">
        <textarea class="hai-input" rows="1" maxlength="1600" placeholder="Ask about Harshith…" aria-label="Your question"></textarea>
        <button class="hai-send" type="submit">SEND</button>
      </form>
      <div class="hai-status">Responses may take a moment while the free API service wakes up.</div>
    </section>`;
  document.body.appendChild(root);

  const launcher = root.querySelector(".hai-launcher");
  const panel = root.querySelector(".hai-panel");
  const close = root.querySelector(".hai-close");
  const form = root.querySelector(".hai-composer");
  const input = root.querySelector(".hai-input");
  const send = root.querySelector(".hai-send");
  const messages = root.querySelector(".hai-messages");
  const suggestions = root.querySelector(".hai-suggestions");
  const status = root.querySelector(".hai-status");

  function openPanel(open) {
    panel.dataset.open = String(open);
    launcher.setAttribute("aria-expanded", String(open));
    if (open) input.focus();
    else launcher.focus();
  }
  launcher.addEventListener("click", () => openPanel(panel.dataset.open !== "true"));
  close.addEventListener("click", () => openPanel(false));

  function appendMessage(text, role, sources = []) {
    const item = document.createElement("div");
    item.className = "hai-message " + role;
    item.textContent = text;
    if (sources.length) {
      const links = document.createElement("div");
      links.className = "hai-sources";
      sources.forEach(source => {
        const a = document.createElement("a");
        a.className = "hai-source";
        a.href = source.url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = source.title;
        links.appendChild(a);
      });
      item.appendChild(links);
    }
    messages.appendChild(item);
    messages.scrollTop = messages.scrollHeight;
    return item;
  }

  async function ask(question) {
    const value = question.trim();
    if (!value || send.disabled) return;
    appendMessage(value, "user");
    input.value = "";
    suggestions.hidden = true;
    send.disabled = true;
    status.textContent = "Searching verified portfolio sources…";
    const pending = appendMessage("Thinking…", "assistant");
    try {
      const response = await fetch(API_BASE + "/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: value, history: history.slice(-8) })
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "The assistant is temporarily unavailable.");
      pending.textContent = data.answer || "I couldn't find a verified answer.";
      if (data.sources && data.sources.length) {
        const links = document.createElement("div");
        links.className = "hai-sources";
        data.sources.forEach(source => {
          const a = document.createElement("a");
          a.className = "hai-source";
          a.href = source.url;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.textContent = source.title;
          links.appendChild(a);
        });
        pending.appendChild(links);
      }
      history.push({ role: "user", content: value }, { role: "assistant", content: data.answer || "" });
      if (history.length > 8) history.splice(0, history.length - 8);
      status.textContent = "Grounded in published CV, portfolio and GitHub sources.";
    } catch (error) {
      pending.classList.add("error");
      pending.textContent = error.message || "Something went wrong. Please try again.";
      status.textContent = "The API may be starting up. Please retry in a few seconds.";
    } finally {
      send.disabled = false;
      input.focus();
      messages.scrollTop = messages.scrollHeight;
    }
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    ask(input.value);
  });
  suggestions.querySelectorAll("button").forEach(button => {
    button.addEventListener("click", () => ask(button.textContent));
  });
  input.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
})();
