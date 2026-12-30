let customerUser = null;
let customerBookingCache = [];

function customerApi(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.method && options.method !== "GET") {
    const token = document.cookie
      .split("; ")
      .find((cookie) => cookie.startsWith("csrftoken="))
      ?.split("=")
      .slice(1)
      .join("=");
    headers["X-CSRFToken"] = token;
  }
  if (options.body) headers["Content-Type"] = "application/json";
  return fetch(url, { ...options, headers, credentials: "same-origin" }).then(
    async (response) => {
      const result = await response.json();
      if (!response.ok) {
        const error = new Error(result.error || "The request failed.");
        error.status = response.status;
        throw error;
      }
      return result;
    },
  );
}

function customerBookings() {
  return customerBookingCache;
}

function getCustomerDisplayName() {
  return customerUser?.name || customerUser?.email || "Customer";
}

function customerStatusClass(status) {
  return String(status || "Pending").toLowerCase().replace(/\s+/g, "-");
}

function escapeCustomer(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  })[character]);
}

function showCustomerError(message) {
  let notice = document.getElementById("customerApiError");
  if (!notice) {
    notice = document.createElement("div");
    notice.id = "customerApiError";
    notice.className = "alert alert-danger";
    notice.setAttribute("role", "alert");
    document.querySelector(".customer-content")?.prepend(notice);
  }
  if (notice) notice.textContent = message;
}

async function customerLogout() {
  try {
    await customerApi("/api/auth/logout/", { method: "POST" });
    window.location.href = "/login/";
  } catch (error) {
    showCustomerError(error.message);
  }
}

function renderCustomerOtpNotice() {
  const otpBox = document.getElementById("customerOtpBox");
  const otpValue = document.getElementById("customerOtpValue");
  const otpStatus = document.getElementById("customerOtpStatus");
  if (!otpBox || !otpValue || !otpStatus) return;

  const activeBooking = customerBookings().find(
    (booking) => booking.bookingStatus === "Accepted" && booking.verificationOtp,
  );
  if (!activeBooking) {
    otpBox.classList.add("d-none");
    return;
  }
  const message =
    "Your provider has accepted the service. Share this verification code only when the service is complete.";
  otpBox.classList.remove("d-none");
  otpValue.textContent = activeBooking.verificationOtp;
  otpStatus.textContent = message;
  const modal = document.getElementById("customerOtpModal");
  if (modal) {
    document.getElementById("customerOtpModalCode").textContent =
      activeBooking.verificationOtp;
    document.getElementById("customerOtpModalStatus").textContent = message;
    modal.classList.remove("d-none");
    modal.setAttribute("aria-hidden", "false");
  }
}

function renderCustomerBookings(container, emptyElement) {
  const bookings = customerBookings();
  container.replaceChildren();
  emptyElement.hidden = bookings.length > 0;
  bookings.forEach((booking) => {
    const status = booking.bookingStatus || "Pending";
    const row = document.createElement("tr");
    const receiptButton = status === "Completed"
      ? `<button class="customer-receipt-button" type="button" data-open-customer-receipt="${booking.bookingPk}">View receipt</button>`
      : "-";
    row.innerHTML = `<td>${escapeCustomer(booking.id)}</td><td>${escapeCustomer(booking.serviceName)}</td><td>${escapeCustomer(booking.date || "-")}</td><td>${escapeCustomer(booking.amount || "-")}</td><td><span class="customer-status ${customerStatusClass(status)}">${escapeCustomer(status)}</span></td><td>${receiptButton}</td>`;
    container.appendChild(row);
  });

  container.querySelectorAll("[data-open-customer-receipt]").forEach((button) => {
    button.addEventListener("click", () =>
      openCustomerReceipt(Number(button.dataset.openCustomerReceipt)),
    );
  });
}

function openCustomerReceipt(bookingId) {
  const booking = customerBookings().find((item) => item.bookingPk === bookingId);
  const modal = document.getElementById("customerReceiptModal");
  const content = document.getElementById("customerReceiptContent");
  if (!booking || booking.bookingStatus !== "Completed" || !modal || !content) {
    showCustomerError("A receipt is available only for completed bookings.");
    return;
  }

  const fields = [
    ["Receipt ID", booking.id],
    ["Service", booking.serviceName],
    ["Customer", booking.customerName],
    ["Provider", booking.providerName],
    ["Booking date", booking.date],
    ["Booking time", booking.time],
    ["Address", booking.address],
    ["Payment method", booking.paymentMethod],
    ["Payment status", booking.paymentStatus],
    ["Total amount", booking.amount],
  ];
  content.replaceChildren();
  fields.forEach(([label, value]) => {
    const row = document.createElement("div");
    row.className = "customer-receipt-row";
    const name = document.createElement("span");
    name.textContent = label;
    const detail = document.createElement("strong");
    detail.textContent = value || "-";
    row.append(name, detail);
    content.appendChild(row);
  });

  modal.dataset.bookingId = String(bookingId);
  document.getElementById("customerReceiptMessage").textContent = "";
  modal.classList.remove("d-none");
  modal.setAttribute("aria-hidden", "false");
  document.body.classList.add("customer-receipt-open");
  document.getElementById("downloadCustomerReceipt").focus();
}

function closeCustomerReceipt() {
  const modal = document.getElementById("customerReceiptModal");
  if (!modal) return;
  modal.classList.add("d-none");
  modal.setAttribute("aria-hidden", "true");
  modal.dataset.bookingId = "";
  document.body.classList.remove("customer-receipt-open");
}

let customerJsPdfPromise = null;
function loadCustomerJsPdf() {
  if (window.jspdf?.jsPDF) return Promise.resolve(window.jspdf.jsPDF);
  if (customerJsPdfPromise) return customerJsPdfPromise;

  customerJsPdfPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js";
    script.onload = () => {
      if (window.jspdf?.jsPDF) {
        resolve(window.jspdf.jsPDF);
      } else {
        customerJsPdfPromise = null;
        reject(new Error("The receipt PDF library did not initialize."));
      }
    };
    script.onerror = () => {
      customerJsPdfPromise = null;
      script.remove();
      reject(new Error("Could not load the receipt PDF library. Please try again."));
    };
    document.head.appendChild(script);
  });
  return customerJsPdfPromise;
}

async function downloadCustomerReceipt() {
  const modal = document.getElementById("customerReceiptModal");
  const bookingId = Number(modal?.dataset.bookingId);
  const booking = customerBookings().find((item) => item.bookingPk === bookingId);
  if (!booking || booking.bookingStatus !== "Completed") {
    throw new Error("A receipt is available only for completed bookings. Close and reopen the receipt.");
  }

  const JsPDF = await loadCustomerJsPdf();
  const doc = new JsPDF({ unit: "pt", format: "a4" });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const left = 48;
  const valueLeft = 160;
  const valueWidth = pageWidth - valueLeft - left;
  const amount = String(booking.amount || "").replace(/[^0-9.]/g, "");
  let y = 116;

  doc.setFillColor(18, 48, 74);
  doc.rect(0, 0, pageWidth, 78, "F");
  doc.setTextColor(255, 255, 255);
  doc.setFont("helvetica", "bold");
  doc.setFontSize(22);
  doc.text("Fixora Service Receipt", left, 49);

  doc.setTextColor(23, 33, 43);
  doc.setFontSize(11);
  const rows = [
    ["Receipt ID", booking.id],
    ["Service", booking.serviceName],
    ["Status", booking.bookingStatus],
    ["Customer", booking.customerName],
    ["Provider", booking.providerName],
    ["Booking date", booking.date],
    ["Booking time", booking.time],
    ["Address", booking.address],
    ["Payment method", booking.paymentMethod],
    ["Payment status", booking.paymentStatus],
    ["Total amount", `INR ${Number(amount) || 0}`],
  ];

  rows.forEach(([label, value]) => {
    const lines = doc.splitTextToSize(String(value || "-"), valueWidth);
    if (y + lines.length * 15 > pageHeight - 64) {
      doc.addPage();
      y = 56;
    }
    doc.setFont("helvetica", "bold");
    doc.text(`${label}:`, left, y);
    doc.setFont("helvetica", "normal");
    doc.text(lines, valueLeft, y);
    y += Math.max(lines.length, 1) * 15 + 12;
  });

  doc.setFontSize(9);
  doc.setTextColor(113, 128, 143);
  doc.text("Generated by Fixora", left, pageHeight - 36);
  doc.save(`fixora-receipt-${booking.id || bookingId}.pdf`);
}

document.addEventListener("click", (event) => {
  if (event.target.closest("[data-close-customer-receipt]")) {
    closeCustomerReceipt();
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeCustomerReceipt();
});

document.getElementById("downloadCustomerReceipt")?.addEventListener("click", async (event) => {
  const button = event.currentTarget;
  const message = document.getElementById("customerReceiptMessage");
  button.disabled = true;
  message.textContent = "";
  try {
    await downloadCustomerReceipt();
  } catch (error) {
    message.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

function initializePayments() {
  return customerApi("/api/customer/payments/").then(({ payments, onlineCount, cashCount, walletBalance }) => {
    document.querySelector(".customer-grid .customer-card:first-child .customer-number").textContent = walletBalance;
    document.getElementById("onlineCount").textContent = onlineCount;
    document.getElementById("cashCount").textContent = cashCount;
    const rows = document.getElementById("paymentRows");
    rows.replaceChildren();
    payments.forEach((payment) => {
      const row = document.createElement("tr");
      row.innerHTML = `<td>${escapeCustomer(payment.bookingId)}</td><td>${escapeCustomer(payment.amount)}</td><td>${escapeCustomer(payment.paymentMethod)}</td><td>${escapeCustomer(payment.paymentStatus)}</td>`;
      rows.appendChild(row);
    });
    document.getElementById("paymentEmpty").hidden = payments.length > 0;
  });
}

function initializeProfile() {
  const form = document.getElementById("profileForm");
  const name = document.getElementById("profileName");
  const email = document.getElementById("profileEmail");
  const phone = document.getElementById("profilePhone");
  const alternatePhone = document.getElementById("profileAlternatePhone");
  const address = document.getElementById("profileAddress");
  const savedAddresses = document.getElementById("profileSavedAddresses");
  name.value = customerUser.name || "";
  email.value = customerUser.email || "";
  phone.value = customerUser.phone || "";
  alternatePhone.value = customerUser.alternatePhone || "";
  address.value = customerUser.address || "";
  savedAddresses.value = (customerUser.savedAddresses || []).join("\n");
  document.querySelectorAll("[data-service-preference]").forEach((input) => {
    input.checked = (customerUser.servicePreferences || []).includes(input.value);
  });
  document.querySelectorAll("[data-notification-preference]").forEach((input) => {
    input.checked = Boolean(
      customerUser.notificationPreferences?.[input.dataset.notificationPreference],
    );
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector('button[type="submit"]');
    submit.disabled = true;
    try {
      const result = await customerApi("/api/customer/profile/", {
        method: "PATCH",
        body: JSON.stringify({
          name: name.value.trim(),
          phone: phone.value.trim(),
          alternatePhone: alternatePhone.value.trim(),
          address: address.value.trim(),
          savedAddresses: savedAddresses.value
            .split("\n")
            .map((item) => item.trim())
            .filter(Boolean),
          servicePreferences: [...document.querySelectorAll("[data-service-preference]:checked")]
            .map((input) => input.value),
          notificationPreferences: Object.fromEntries(
            [...document.querySelectorAll("[data-notification-preference]")].map((input) => [
              input.dataset.notificationPreference,
              input.checked,
            ]),
          ),
        }),
      });
      customerUser = result.user;
      document.getElementById("profileMessage").textContent = "Profile saved.";
    } catch (error) {
      document.getElementById("profileMessage").textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  });

  const passwordForm = document.getElementById("changePasswordForm");
  passwordForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = passwordForm.querySelector('button[type="submit"]');
    const message = document.getElementById("passwordMessage");
    submit.disabled = true;
    message.textContent = "";
    try {
      await customerApi("/api/customer/change-password/", {
        method: "POST",
        body: JSON.stringify({
          currentPassword: document.getElementById("currentPassword").value,
          newPassword: document.getElementById("newPassword").value,
          confirmPassword: document.getElementById("confirmPassword").value,
        }),
      });
      passwordForm.reset();
      message.textContent = "Password updated successfully.";
    } catch (error) {
      message.textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  });
}

async function initializeReviews() {
  const bookings = customerBookings().filter(
    (booking) => booking.bookingStatus === "Completed" && !booking.reviewId,
  );
  const select = document.getElementById("reviewBooking");
  select.replaceChildren(new Option("Choose a completed booking", ""));
  bookings.forEach((booking) =>
    select.add(new Option(`${booking.serviceName} - ${booking.id}`, booking.bookingPk)),
  );
  const { reviews } = await customerApi("/api/customer/reviews/");
  const list = document.getElementById("reviewList");
  list.innerHTML = reviews.length
    ? reviews.map((review) =>
        `<div class="customer-card mb-3"><strong>${escapeCustomer(review.bookingId)} · ${escapeCustomer(review.serviceName)}</strong><div class="customer-review">${"★".repeat(review.rating)}${"☆".repeat(5 - review.rating)}</div><p>${escapeCustomer(review.text)}</p></div>`,
      ).join("")
    : "No reviews submitted yet.";
  document.getElementById("reviewForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = document.getElementById("reviewMessage");
    try {
      await customerApi("/api/customer/reviews/", {
        method: "POST",
        body: JSON.stringify({
          bookingPk: select.value,
          rating: document.getElementById("reviewRating").value,
          text: document.getElementById("reviewText").value.trim(),
        }),
      });
      message.textContent = "Review submitted.";
      event.target.reset();
      await initializeReviews();
    } catch (error) {
      message.textContent = error.message;
    }
  });
}

function initializeTracking() {
  const bookings = customerBookings();
  const select = document.getElementById("trackingBooking");
  select.replaceChildren(new Option("Choose a booking", ""));
  bookings.forEach((booking) =>
    select.add(new Option(`${booking.serviceName} - ${booking.id}`, booking.bookingPk)),
  );
  const labels = ["Booked", "Confirmed", "In progress", "Completed"];
  const render = () => {
    const booking = bookings.find((item) => String(item.bookingPk) === select.value);
    const status = booking?.bookingStatus || "Pending";
    const stepIndex = status === "Completed" ? 3 : status === "Accepted" ? 2 : status === "Cancelled" || status === "Rejected" ? 0 : 1;
    const provider = booking?.providerName || "Provider will be assigned";
    document.getElementById("trackingStatusTitle").textContent = booking ? `${status} - ${provider}` : "No booking selected";
    document.getElementById("trackingService").textContent = booking?.serviceName || "-";
    document.getElementById("trackingProvider").textContent = provider;
    document.getElementById("trackingDate").textContent = booking?.date || "-";
    document.getElementById("trackingAmount").textContent = booking?.amount || "-";
    const badge = document.getElementById("trackingBadge");
    badge.textContent = status;
    badge.className = `tracking-badge ${status === "Completed" ? "success" : status === "Accepted" ? "active" : status === "Pending" ? "waiting" : "neutral"}`;
    document.getElementById("trackingProgress").style.width = booking ? `${(stepIndex / 3) * 100}%` : "0%";
    document.getElementById("trackingSteps").innerHTML = labels.map((label, index) =>
      `<div class="tracking-step ${booking && index <= stepIndex ? "active" : ""} ${booking && index === stepIndex ? "current" : ""}"><span class="tracking-step-dot">${index + 1}</span><small>${label}</small></div>`,
    ).join("");
    document.getElementById("trackingMessage").textContent = !booking
      ? "Select a booking to see the service progress."
      : status === "Completed"
        ? "Your service is complete. You can now leave a review."
        : status === "Accepted"
          ? "Your provider has confirmed this request and is preparing to assist you."
          : status === "Cancelled" || status === "Rejected"
            ? "This booking is closed. You can create a new booking anytime."
            : "Your booking is waiting for a provider.";
  };
  select.addEventListener("change", render);
  render();
}

async function initCustomerPage(activePage) {
  try {
    const session = await customerApi("/api/auth/me/");
    if (session.accountType !== "customer") {
      window.location.replace("/login/");
      return false;
    }
    customerUser = session.user;
    const result = await customerApi("/api/bookings/");
    customerBookingCache = result.bookings;
    document.querySelectorAll("[data-customer-name]").forEach((element) => {
      element.textContent = getCustomerDisplayName();
    });
    document.querySelectorAll("[data-customer-count]").forEach((element) => {
      element.textContent = customerBookings().length;
    });
    const dashboardCount = document.getElementById("dashboardBookingCount");
    if (dashboardCount) dashboardCount.textContent = customerBookings().length;
    const pendingCount = document.getElementById("dashboardPendingCount");
    if (pendingCount) {
      pendingCount.textContent = customerBookings().filter(
        (booking) => booking.bookingStatus === "Pending",
      ).length;
    }
    document.querySelectorAll("[data-customer-logout]").forEach((button) => {
      button.addEventListener("click", customerLogout);
    });
    document.querySelectorAll("[data-customer-nav]").forEach((link) => {
      if (link.dataset.customerNav === activePage) link.classList.add("active");
    });
    renderCustomerOtpNotice();

    if (activePage === "bookings") {
      renderCustomerBookings(
        document.getElementById("bookingRows"),
        document.getElementById("bookingEmpty"),
      );
    } else if (activePage === "payments") {
      await initializePayments();
    } else if (activePage === "profile") {
      initializeProfile();
    } else if (activePage === "reviews") {
      await initializeReviews();
    } else if (activePage === "tracking") {
      initializeTracking();
    }
    return true;
  } catch (error) {
    if (error.status === 401) {
      window.location.replace("/login/");
      return false;
    }
    showCustomerError(error.message);
    return false;
  }
}

document.addEventListener("click", (event) => {
  if (event.target.closest("[data-close-customer-otp]")) {
    const modal = document.getElementById("customerOtpModal");
    modal?.classList.add("d-none");
    modal?.setAttribute("aria-hidden", "true");
  }
});
