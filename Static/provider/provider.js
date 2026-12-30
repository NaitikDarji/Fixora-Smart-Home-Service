function getProviderCsrfToken() {
  return document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("csrftoken="))
    ?.split("=")
    .slice(1)
    .join("=");
}

function showProviderApplicationMessage(message, type = "danger") {
  const box = document.getElementById("providerMessage");
  if (!box) return;
  const alert = document.createElement("div");
  alert.className = `alert alert-${type} auth-message`;
  alert.textContent = message;
  box.replaceChildren(alert);
}

async function loadProviderApplicant() {
  try {
    const response = await fetch("/api/auth/me/", { credentials: "same-origin" });
    if (response.status === 401) {
      window.location.replace("/provider-register/");
      return;
    }
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Unable to load your account.");
    const user = result.user;
    document.getElementById("providerName").value = user.name || "";
    document.getElementById("providerEmail").value = user.email || "";
    document.getElementById("providerPhone").value = user.phone || "";
    document.getElementById("providerEmail").readOnly = true;
    if (user.service) document.getElementById("providerService").value = user.service;
    if (user.city) document.getElementById("providerCity").value = user.city;
    if (user.experience) document.getElementById("providerExperience").value = user.experience;
    if (user.about) document.getElementById("providerAbout").value = user.about;
  } catch (error) {
    showProviderApplicationMessage(error.message);
  }
}

const providerForm = document.getElementById("providerForm");
if (providerForm) {
  loadProviderApplicant();
  providerForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submitButton = providerForm.querySelector('button[type="submit"]');
    submitButton.disabled = true;
    try {
      const response = await fetch("/api/provider/apply/", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getProviderCsrfToken(),
        },
        body: JSON.stringify({
          service: document.getElementById("providerService").value,
          experience: document.getElementById("providerExperience").value,
          city: document.getElementById("providerCity").value.trim(),
          about: document.getElementById("providerAbout").value.trim(),
          phone: document.getElementById("providerPhone").value.trim(),
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to submit application.");
      showProviderApplicationMessage(
        "Your application was submitted and is awaiting review.",
        "success",
      );
      window.location.href = "/provider/verification/";
    } catch (error) {
      showProviderApplicationMessage(error.message);
    } finally {
      submitButton.disabled = false;
    }
  });
}
