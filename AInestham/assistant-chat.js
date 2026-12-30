(() => {
  const apiBase = "/api/assistant";
  const storageKey = "ainesthamChatSessionToken";

  async function request(path, options) {
    const response = await fetch(`${apiBase}${path}`, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options && options.headers ? options.headers : {}) }
    });
    let data;
    try {
      data = await response.json();
    } catch {
      throw new Error("The chat service returned an invalid response.");
    }
    if (!response.ok) {
      const error = new Error(data.detail || "The chat service is unavailable.");
      error.status = response.status;
      throw error;
    }
    return data;
  }

  function addMessage(container, role, content) {
    const message = document.createElement("article");
    message.className = `api-chat-message ${role}`;
    message.textContent = content;
    container.append(message);
    container.scrollTop = container.scrollHeight;
  }

  async function createSession() {
    const result = await request("/sessions", {
      method: "POST",
      body: JSON.stringify({ channel: "public_url" })
    });
    if (typeof result.session_token !== "string" || !result.session_token) {
      throw new Error("The chat service did not return a session.");
    }
    sessionStorage.setItem(storageKey, result.session_token);
    return { token: result.session_token, welcome: result.chatbot.welcome_message };
  }

  async function initialize(root, options) {
    const messages = root.querySelector(".api-chat-messages");
    const notice = root.querySelector(".api-chat-notice");
    const typing = root.querySelector(".api-chat-typing");
    const form = root.querySelector(".api-chat-form");
    const input = root.querySelector(".api-chat-input");
    const send = root.querySelector(".api-chat-send");

    function showError(error) {
      notice.textContent = error.message || "The chat service is unavailable.";
      notice.hidden = false;
    }

    let token = options && options.newSession ? null : sessionStorage.getItem(storageKey);
    if (options && options.newSession) sessionStorage.removeItem(storageKey);

    const ready = (async () => {
      const metadata = await request("/chatbot");
      if (token) {
        try {
          const history = await request("/history", {
            method: "POST",
            body: JSON.stringify({ session_token: token })
          });
          if (!Array.isArray(history)) throw new Error("The chat history has an invalid format.");
          for (const item of history) addMessage(messages, item.role, item.content);
          if (history.length === 0) addMessage(messages, "assistant", metadata.welcome_message);
          return token;
        } catch (error) {
          if (![401, 404, 410].includes(error.status)) throw error;
          sessionStorage.removeItem(storageKey);
          token = null;
        }
      }

      const session = await createSession();
      addMessage(messages, "assistant", session.welcome || metadata.welcome_message);
      return session.token;
    })();

    ready.catch(showError);

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const message = input.value.trim();
      if (!message || send.disabled) return;
      send.disabled = true;
      typing.hidden = false;
      notice.hidden = true;
      addMessage(messages, "user", message);
      input.value = "";
      try {
        const sessionToken = await ready;
        const result = await request("/messages", {
          method: "POST",
          body: JSON.stringify({ session_token: sessionToken, message })
        });
        addMessage(messages, "assistant", result.reply);
      } catch (error) {
        showError(error);
      } finally {
        send.disabled = false;
        typing.hidden = true;
        input.focus();
      }
    });
  }

  window.AINesthamChat = { initialize };
})();
