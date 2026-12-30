function resetCsrfToken() {
  return document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("csrftoken="))
    ?.split("=")
    .slice(1)
    .join("=");
}

async function submitPasswordReset(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": resetCsrfToken(),
    },
    body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Unable to reset your password.");
  return result;
}

const resetMessage = document.getElementById("resetMessage");
const requestResetForm = document.getElementById("requestResetForm");
const confirmResetForm = document.getElementById("confirmResetForm");

requestResetForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector('button[type="submit"]');
  submit.disabled = true;
  resetMessage.className = "alert alert-info mt-3";
  resetMessage.textContent = "";
  try {
    const result = await submitPasswordReset("/api/auth/password-reset/request/", {
      email: document.getElementById("resetEmail").value.trim(),
      accountType: document.getElementById("resetAccountType").value,
    });
    resetMessage.textContent = result.message;
    form.reset();
  } catch (error) {
    resetMessage.className = "alert alert-danger mt-3";
    resetMessage.textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});

confirmResetForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector('button[type="submit"]');
  const page = document.body;
  submit.disabled = true;
  resetMessage.className = "";
  resetMessage.textContent = "";
  try {
    const result = await submitPasswordReset("/api/auth/password-reset/confirm/", {
      uid: page.dataset.resetUid,
      token: page.dataset.resetToken,
      newPassword: document.getElementById("resetNewPassword").value,
      confirmPassword: document.getElementById("resetConfirmPassword").value,
    });
    form.reset();
    form.classList.add("d-none");
    resetMessage.className = "alert alert-success mt-3";
    resetMessage.textContent = result.message;
  } catch (error) {
    resetMessage.className = "alert alert-danger mt-3";
    resetMessage.textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});
