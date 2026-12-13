document.addEventListener("DOMContentLoaded", () => {
    const dateInput = document.getElementById("booking_date");
    if (dateInput) {
        const now = new Date();
        const offset = now.getTimezoneOffset();
        const local = new Date(now.getTime() - offset * 60000);
        dateInput.setAttribute("min", local.toISOString().split("T")[0]);
    }

    const navToggle = document.querySelector(".nav-toggle");
    const navLinks = document.querySelector(".nav-links");
    if (navToggle && navLinks) {
        navToggle.addEventListener("click", () => {
            const open = navLinks.classList.toggle("open");
            navToggle.setAttribute("aria-expanded", String(open));
        });
    }

    const reservationForm = document.getElementById("reservation-form");
    if (reservationForm) {
        reservationForm.addEventListener("submit", () => {
            const button = reservationForm.querySelector(".primary-button");
            if (button) {
                button.disabled = true;
                button.querySelector(".button-label").hidden = true;
                button.querySelector(".button-loading").hidden = false;
            }
        });
    }

    const sendBtn = document.getElementById("ai-send-btn");
    const questionInput = document.getElementById("ai-question");
    const chatLog = document.getElementById("ai-chat-log");
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;

    async function sendQuestion() {
        const text = questionInput?.value.trim();
        if (!text || !chatLog) return;
        const userDiv = document.createElement("div");
        userDiv.className = "user-msg";
        userDiv.textContent = text;
        chatLog.appendChild(userDiv);
        questionInput.value = "";
        sendBtn.disabled = true;
        try {
            const response = await fetch("/api/concierge", {
                method: "POST",
                headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
                body: JSON.stringify({ question: text })
            });
            const data = await response.json();
            const botDiv = document.createElement("div");
            botDiv.className = "bot-msg";
            botDiv.textContent = data.reply || "Sorry, I could not process that.";
            chatLog.appendChild(botDiv);
        } catch (error) {
            const botDiv = document.createElement("div");
            botDiv.className = "bot-msg";
            botDiv.textContent = "Unable to reach the concierge right now.";
            chatLog.appendChild(botDiv);
        } finally {
            sendBtn.disabled = false;
            chatLog.scrollTop = chatLog.scrollHeight;
        }
    }

    if (sendBtn && questionInput) {
        sendBtn.addEventListener("click", sendQuestion);
        questionInput.addEventListener("keydown", (event) => {
            if (event.key === "Enter") {
                event.preventDefault();
                sendQuestion();
            }
        });
    }
});
