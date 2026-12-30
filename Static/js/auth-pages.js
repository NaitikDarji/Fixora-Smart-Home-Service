function showAuthTextMessage(message, type = "danger") {
  const messageBox = document.getElementById("authMessage");
  if (!messageBox) return;

  const alert = document.createElement("div");
  alert.className = `alert alert-${type} auth-message`;
  alert.textContent = message;
  messageBox.replaceChildren(alert);
}

function getCsrfToken() {
  return document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("csrftoken="))
    ?.split("=")
    .slice(1)
    .join("=");
}

function getRequestedDestination() {
  const next = new URLSearchParams(window.location.search).get("next");
  if (next && next.startsWith("/") && !next.startsWith("//")) {
    return next;
  }
  return null;
}

function getPostAuthDestination(fallback) {
  return getRequestedDestination() || localStorage.getItem("redirectAfterLogin") || fallback;
}

async function submitAuthRequest(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": getCsrfToken(),
    },
    body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) {
    throw new Error(result.error || "Unable to complete your request.");
  }
  return result;
}

function toggleAuthPassword(button) {
  const input = document.getElementById(button.dataset.target);
  if (!input) return;

  const visible = input.type === "text";

  input.type = visible ? "password" : "text";
  button.setAttribute("aria-label", visible ? "Show password" : "Hide password");
  button.innerHTML = visible
    ? '<i class="bi bi-eye"></i>'
    : '<i class="bi bi-eye-slash"></i>';
}

function updatePasswordStrength(input) {
  const meter = document.getElementById("registerPasswordStrength")?.parentElement;
  const label = document.getElementById("registerPasswordStrengthLabel");
  if (!meter || !label) return;

  const password = input.value;
  if (!password) {
    meter.dataset.strength = "";
    meter.firstElementChild.style.width = "0";
    label.textContent = "Password strength: not entered";
    return;
  }

  const characterGroups = [
    /[a-z]/.test(password),
    /[A-Z]/.test(password),
    /[0-9]/.test(password),
    /[^A-Za-z0-9]/.test(password),
  ].filter(Boolean).length;
  let score = password.length >= 8 ? 1 : 0;
  if (password.length >= 10) score += 1;
  if (characterGroups >= 3) score += 1;
  if (password.length >= 14) score += 1;

  const strength = score >= 4 ? "strong" : score === 3 ? "good" : score === 2 ? "fair" : "weak";
  const strengthLabel = strength.charAt(0).toUpperCase() + strength.slice(1);
  meter.dataset.strength = strength;
  meter.firstElementChild.style.width = `${Math.max(score, 1) * 25}%`;
  label.textContent = `Password strength: ${strengthLabel}`;
}

function closeAuthNavbar() {
  document.querySelectorAll(".auth-page .navbar-collapse.show").forEach((navbar) => {
    navbar.classList.remove("show");
    const toggler = document.querySelector(`[data-bs-target="#${navbar.id}"]`);

    if (toggler) {
      toggler.setAttribute("aria-expanded", "false");
    }
  });
}

document.querySelectorAll("[data-password-toggle]").forEach((button) => {
  button.addEventListener("click", () => toggleAuthPassword(button));
});

document.querySelectorAll("[data-password-strength]").forEach((input) => {
  input.addEventListener("input", () => updatePasswordStrength(input));
});

closeAuthNavbar();
window.addEventListener("pageshow", closeAuthNavbar);

const loginForm = document.getElementById("loginForm");
if (loginForm) {
  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submitButton = loginForm.querySelector(".auth-submit");
    submitButton.disabled = true;
    submitButton.setAttribute("aria-busy", "true");

    try {
      await submitAuthRequest("/api/auth/login/", {
        email: document.getElementById("loginEmail").value.trim(),
        password: document.getElementById("loginPassword").value,
        accountType: loginForm.dataset.authApi,
      });
      const destination = loginForm.dataset.authApi === "provider"
        ? "/provider/dashboard/"
        : getRequestedDestination() || "/customer/home/";
      localStorage.removeItem("redirectAfterLogin");
      window.location.href = destination;
    } catch (error) {
      showAuthTextMessage(error.message);
    } finally {
      submitButton.disabled = false;
      submitButton.removeAttribute("aria-busy");
    }
  });
}

const registerForm = document.getElementById("registerForm");
if (registerForm) {
  registerForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submitButton = registerForm.querySelector(".auth-submit");
    submitButton.disabled = true;
    submitButton.setAttribute("aria-busy", "true");

    try {
      await submitAuthRequest("/api/auth/register/", {
        name: document.getElementById("registerName").value.trim(),
        email: document.getElementById("registerEmail").value.trim(),
        phone: document.getElementById("registerPhone").value.trim(),
        password: document.getElementById("registerPassword").value,
        accountType: registerForm.dataset.authApi,
      });
      const destination = registerForm.dataset.authApi === "provider"
        ? "/become-provider/"
        : getPostAuthDestination("/customer/home/");
      localStorage.removeItem("redirectAfterLogin");
      window.location.href = destination;
    } catch (error) {
      showAuthTextMessage(error.message);
    } finally {
      submitButton.disabled = false;
      submitButton.removeAttribute("aria-busy");
    }
  });
}
