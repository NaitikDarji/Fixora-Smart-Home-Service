let providerUser = null;
let providerData = null;
let providerBookingCache = [];

function escapeProviderText(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  })[character]);
}

async function providerApi(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.method && options.method !== "GET") {
    headers["X-CSRFToken"] = document.cookie
      .split("; ")
      .find((cookie) => cookie.startsWith("csrftoken="))
      ?.split("=")
      .slice(1)
      .join("=");
  }
  if (options.body) headers["Content-Type"] = "application/json";
  const response = await fetch(url, {
    ...options,
    headers,
    credentials: "same-origin",
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "The request failed.");
  return result;
}

function showProviderError(message) {
  let notice = document.getElementById("providerApiError");
  if (!notice) {
    notice = document.createElement("div");
    notice.id = "providerApiError";
    notice.className = "provider-panel";
    notice.setAttribute("role", "alert");
    const main = document.querySelector(".provider-main");
    const container = main || document.querySelector("[data-provider-shell]");
    container?.prepend(notice);
  }
  if (notice) {
    notice.textContent = message;
    notice.classList.add("provider-error");
  }
}

function setupProviderShell(activePage) {
  const shell = document.querySelector("[data-provider-shell]");
  if (!shell) return;
  const links = [
    ["dashboard", "dashboard", "grid-1x2"],
    ["service-requests", "service-requests", "inbox"],
    ["schedule", "schedule", "calendar3"],
    ["earnings-payouts", "earnings-payouts", "wallet2"],
    ["reviews-ratings", "reviews-ratings", "star"],
    ["profile", "profile", "person"],
    ["verification", "verification", "shield-check"],
  ];
  const pageTitle = document.title.replace("Fixora - ", "");
  const content = shell.innerHTML;
  shell.innerHTML = `
    <aside class="provider-sidebar">
      <a class="provider-brand" href="/provider/dashboard/"><span><i class="bi bi-tools"></i></span>Fixora</a>
      <div class="provider-profile-mini"><i class="bi bi-person-circle"></i><div><strong>${escapeProviderText(providerData.name)}</strong><small>${escapeProviderText(providerData.service || "Service provider")}</small></div></div>
      <nav class="provider-nav">${links.map(([key, path, icon]) => `<a class="${activePage === key ? "active" : ""}" href="/provider/${path}/"><i class="bi bi-${icon}"></i>${key.replace("-", " ").replace(/(^|\s)\S/g, (letter) => letter.toUpperCase())}</a>`).join("")}</nav>
      <a class="provider-back-link" href="/"><i class="bi bi-arrow-left"></i> Back to Fixora</a>
    </aside>
    <main class="provider-main"><header class="provider-topbar"><div><span class="provider-kicker">Provider portal</span><h1>${escapeProviderText(pageTitle)}</h1></div><div class="provider-topbar-actions"><button class="provider-refresh" type="button" id="providerRefresh"><i class="bi bi-arrow-clockwise"></i> Refresh</button><button class="provider-logout" type="button" id="providerLogout"><i class="bi bi-box-arrow-right"></i> Logout</button></div></header><div class="provider-content">${content}</div></main>`;
  document.getElementById("providerRefresh").addEventListener("click", refreshProviderData);
  document.getElementById("providerLogout").addEventListener("click", async () => {
    try {
      await providerApi("/api/auth/logout/", { method: "POST" });
      window.location.href = "/provider-login/?provider=1";
    } catch (error) {
      showProviderError(error.message);
    }
  });
}

function renderBookingRows(bookings, target, withActions = false) {
  if (!target) return;
  target.innerHTML = bookings.length
    ? bookings.map((booking) => {
      const action = withActions && booking.bookingStatus === "Pending"
        ? `<button class="provider-action-button" data-provider-action="Accepted" data-booking-id="${booking.bookingPk}">Accept</button><button class="provider-action-button muted" data-provider-action="Rejected" data-booking-id="${booking.bookingPk}">Decline</button>`
        : withActions && booking.bookingStatus === "Accepted"
          ? `<button class="provider-action-button success" data-provider-action="Completed" data-booking-id="${booking.bookingPk}">Complete</button>`
          : "";
      return `<div class="provider-row"><div><strong>${escapeProviderText(booking.serviceName)}</strong><small>${escapeProviderText(booking.customerName)} · ${escapeProviderText(booking.date)} · ${escapeProviderText(booking.time)}</small></div><div class="provider-row-meta"><span class="provider-status ${escapeProviderText(booking.bookingStatus.toLowerCase())}">${escapeProviderText(booking.bookingStatus)}</span>${action}</div></div>`;
    }).join("")
    : '<div class="provider-empty"><i class="bi bi-inbox"></i><p>No matching service requests yet.</p></div>';
  attachBookingActions(target);
}

function renderDashboard() {
  const target = document.querySelector("[data-dashboard-stats]");
  if (!target) return;
  const bookings = providerBookingCache;
  const completed = bookings.filter((booking) => booking.bookingStatus === "Completed");
  const value = completed.reduce((total, booking) => {
    return total + Number(String(booking.amount).replace(/[^0-9.]/g, ""));
  }, 0);
  target.innerHTML = `
    <div class="provider-stat"><span><i class="bi bi-inbox"></i></span><small>New requests</small><strong>${bookings.filter((booking) => booking.bookingStatus === "Pending").length}</strong></div>
    <div class="provider-stat"><span><i class="bi bi-calendar-check"></i></span><small>Active bookings</small><strong>${bookings.filter((booking) => booking.bookingStatus === "Accepted").length}</strong></div>
    <div class="provider-stat"><span><i class="bi bi-cash-stack"></i></span><small>Completed service value</small><strong>₹ ${value.toLocaleString("en-IN")}</strong></div>`;
  renderBookingRows(bookings.slice(0, 5), document.querySelector("[data-booking-rows]"), true);
}

function renderRequests() {
  const target = document.querySelector("[data-request-list]");
  if (!target) return;
  target.innerHTML = providerBookingCache.length
    ? providerBookingCache.map((booking, index) => {
      const actions = booking.bookingStatus === "Pending"
        ? `<button class="provider-action-button" data-provider-action="Accepted" data-booking-id="${booking.bookingPk}">Accept</button><button class="provider-action-button muted" data-provider-action="Rejected" data-booking-id="${booking.bookingPk}">Decline</button>`
        : booking.bookingStatus === "Accepted"
          ? `<button class="provider-action-button success" data-provider-action="Completed" data-booking-id="${booking.bookingPk}">Complete service</button>`
          : "";
      return `<article class="provider-request"><div><span class="provider-kicker">Request ${index + 1}</span><h2>${escapeProviderText(booking.serviceName)}</h2><p><i class="bi bi-person"></i> ${escapeProviderText(booking.customerName)} &nbsp; <i class="bi bi-calendar3"></i> ${escapeProviderText(booking.date)} &nbsp; <i class="bi bi-geo-alt"></i> ${escapeProviderText(booking.address)}</p><p>${escapeProviderText(booking.description)}</p></div><div class="provider-request-actions"><span class="provider-status ${escapeProviderText(booking.bookingStatus.toLowerCase())}">${escapeProviderText(booking.bookingStatus)}</span>${actions}</div></article>`;
    }).join("")
    : '<div class="provider-empty"><i class="bi bi-inbox"></i><h2>No matching requests</h2><p>New requests for your registered service will appear here.</p></div>';
  attachBookingActions(target);
}

function attachBookingActions(target) {
  target.querySelectorAll("[data-provider-action]").forEach((button) => {
    button.addEventListener("click", async () => {
      const bookingId = Number(button.dataset.bookingId);
      if (button.dataset.providerAction === "Completed") {
        openProviderOtpModal(bookingId);
        return;
      }

      const label = button.textContent;
      button.disabled = true;
      button.textContent = "Saving...";
      try {
        await updateBookingStatus(bookingId, button.dataset.providerAction);
      } catch (error) {
        showProviderError(error.message);
      } finally {
        button.disabled = false;
        button.textContent = label;
      }
    });
  });
}

function renderSchedule() {
  const target = document.querySelector("[data-schedule-list]");
  if (!target) return;
  renderBookingRows(
    providerBookingCache.filter((booking) =>
      ["Accepted", "Completed"].includes(booking.bookingStatus),
    ),
    target,
    true,
  );
}

function renderEarnings() {
  const target = document.querySelector("[data-earnings-summary]");
  if (!target) return;
  const completed = providerBookingCache.filter((booking) => booking.bookingStatus === "Completed");
  const total = completed.reduce((sum, booking) =>
    sum + Number(String(booking.amount).replace(/[^0-9.]/g, "")), 0);
  target.innerHTML = `<section class="provider-panel"><h2>Completed service value</h2><strong>₹ ${total.toLocaleString("en-IN")}</strong><p>Estimate based on completed bookings. No payments or payouts are processed by this demo.</p><div data-earnings-rows></div></section>`;
  renderBookingRows(completed, target.querySelector("[data-earnings-rows]"));
}

function renderReviews() {
  const target = document.querySelector("[data-provider-reviews]");
  if (!target) return;
  target.innerHTML = providerReviews.length
    ? providerReviews.map((review) => `<article class="provider-panel"><strong>${escapeProviderText(review.serviceName)} · ${escapeProviderText(review.customerName)}</strong><p>${"★".repeat(review.rating)}${"☆".repeat(5 - review.rating)}</p><p>${escapeProviderText(review.text)}</p></article>`).join("")
    : '<div class="provider-empty"><i class="bi bi-star"></i><p>Reviews will appear here after completed services.</p></div>';
}

let providerReviews = [];

function initializeProviderProfile() {
  const form = document.querySelector("[data-provider-profile]");
  if (!form) return;
  const fields = Object.fromEntries(
    [...form.elements].filter((field) => field.name).map((field) => [field.name, field]),
  );
  ["name", "email", "phone", "service", "city", "experience", "about"].forEach((key) => {
    fields[key].value = providerData[key] || "";
    if (key === "name" || key === "email") fields[key].readOnly = true;
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const result = await providerApi("/api/provider/", {
        method: "PATCH",
        body: JSON.stringify({
          phone: fields.phone.value.trim(),
          service: fields.service.value.trim(),
          city: fields.city.value.trim(),
          experience: fields.experience.value.trim(),
          about: fields.about.value.trim(),
        }),
      });
      providerData = result.provider;
      form.querySelector("[data-profile-message]").textContent =
        "Profile saved.";
    } catch (error) {
      form.querySelector("[data-profile-message]").textContent = error.message;
    }
  });
}

function ensureProviderOtpModal() {
  const shell = document.querySelector("[data-provider-shell]");
  if (!shell || shell.querySelector("#providerOtpModal")) return;
  shell.insertAdjacentHTML("beforeend", `
    <div class="provider-otp-modal d-none" id="providerOtpModal" aria-hidden="true">
      <div class="provider-otp-backdrop" data-close-provider-otp="true"></div>
      <div class="provider-otp-dialog" role="dialog" aria-modal="true" aria-labelledby="providerOtpTitle">
        <div class="provider-otp-header"><div><p class="provider-kicker">OTP verification</p><h3 id="providerOtpTitle">Complete service</h3></div><button type="button" class="provider-otp-close" data-close-provider-otp="true" aria-label="Close verification modal"><i class="bi bi-x-lg"></i></button></div>
        <div class="provider-otp-body"><p class="provider-otp-info">Ask the customer for their verification code after the service is complete.</p><label class="provider-otp-label" for="providerOtpInput">Customer OTP</label><input id="providerOtpInput" type="text" maxlength="6" inputmode="numeric" autocomplete="one-time-code" placeholder="Enter 6-digit OTP" /></div>
        <div class="provider-otp-actions"><button type="button" class="provider-action-button muted" data-close-provider-otp="true">Cancel</button><button type="button" class="provider-action-button success" id="providerOtpConfirmBtn">Verify & Complete</button></div>
      </div>
    </div>`);
  shell.querySelectorAll("[data-close-provider-otp]").forEach((button) =>
    button.addEventListener("click", closeProviderOtpModal),
  );
  document.getElementById("providerOtpConfirmBtn").addEventListener("click", async () => {
    const modal = document.getElementById("providerOtpModal");
    const bookingId = Number(modal.dataset.bookingId);
    const otp = document.getElementById("providerOtpInput").value.trim();
    try {
      await updateBookingStatus(bookingId, "Completed", otp);
      closeProviderOtpModal();
    } catch (error) {
      showProviderError(error.message);
    }
  });
}

function openProviderOtpModal(bookingId) {
  ensureProviderOtpModal();
  const modal = document.getElementById("providerOtpModal");
  modal.dataset.bookingId = bookingId;
  document.getElementById("providerOtpInput").value = "";
  modal.classList.remove("d-none");
  modal.setAttribute("aria-hidden", "false");
}

function closeProviderOtpModal() {
  const modal = document.getElementById("providerOtpModal");
  if (!modal) return;
  modal.classList.add("d-none");
  modal.setAttribute("aria-hidden", "true");
  modal.dataset.bookingId = "";
}

async function updateBookingStatus(bookingId, action, otp = "") {
  const result = await providerApi(`/api/provider/bookings/${bookingId}/`, {
    method: "POST",
    body: JSON.stringify({ action, otp }),
  });
  providerBookingCache = providerBookingCache.map((booking) =>
    booking.bookingPk === bookingId ? result.booking : booking,
  );
  document.getElementById("providerApiError")?.remove();
  refreshProviderPage();
}

function refreshProviderPage() {
  renderDashboard();
  renderRequests();
  renderSchedule();
  renderEarnings();
  renderReviews();
}

async function refreshProviderData(event) {
  const button = event.currentTarget;
  const originalContent = button.innerHTML;
  button.disabled = true;
  button.innerHTML = '<i class="bi bi-arrow-clockwise"></i> Refreshing...';
  try {
    const result = await providerApi("/api/provider/");
    providerData = result.provider;
    providerBookingCache = result.bookings;
    providerReviews = result.reviews;
    refreshProviderPage();
    const notice = document.getElementById("providerApiError");
    if (notice) notice.remove();
  } catch (error) {
    showProviderError(error.message);
  } finally {
    button.disabled = false;
    button.innerHTML = originalContent;
  }
}

async function initProviderPage() {
  try {
    const session = await providerApi("/api/auth/me/");
    if (session.accountType !== "provider") {
      window.location.replace("/provider-login/?provider=1");
      return;
    }
    const result = await providerApi("/api/provider/");
    providerUser = session.user;
    providerData = result.provider;
    const activePage = document.body.dataset.providerPage || "dashboard";
    if (providerData.status !== "Approved" && activePage !== "verification") {
      window.location.replace("/provider/verification/");
      return;
    }
    setupProviderShell(activePage);
    providerBookingCache = result.bookings;
    providerReviews = result.reviews;
    if (providerData.status !== "Approved") {
      const panel = document.querySelector(".provider-panel");
      if (panel) {
        panel.querySelector(".provider-status").textContent = providerData.status;
        panel.querySelector("p").textContent =
          providerData.status === "Rejected"
            ? "Your application was not approved. Update your profile and resubmit it for review."
            : "Your application is under review. Provider requests and earnings are available after approval.";
      }
      return;
    }
    const verificationMessage = document.querySelector(
      "[data-provider-verification-message]",
    );
    const verificationStatus = document.querySelector(
      "[data-provider-verification-status]",
    );
    if (verificationMessage) {
      verificationMessage.textContent =
        "Your provider profile is approved. You can now accept matching service requests.";
    }
    if (verificationStatus) {
      verificationStatus.textContent = providerData.status;
      verificationStatus.classList.add("accepted");
    }
    initializeProviderProfile();
    refreshProviderPage();
  } catch (error) {
    if (error.message === "Authentication required." || error.message.includes("sign in")) {
      window.location.replace("/provider-login/?provider=1");
      return;
    }
    showProviderError(error.message);
  }
}

initProviderPage();
