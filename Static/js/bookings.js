/* ==================================================
   FIXORA - BOOKINGS JAVASCRIPT
================================================== */

/* ==================================================
   GET LOGGED-IN USER
================================================== */

let loggedInUser = null;
let bookingsCache = [];

function getCsrfToken() {
  return document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("csrftoken="))
    ?.split("=")
    .slice(1)
    .join("=");
}

async function bookingApi(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.method && options.method !== "GET") {
    headers["X-CSRFToken"] = getCsrfToken();
  }
  if (options.body) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(url, {
    ...options,
    headers,
    credentials: "same-origin",
  });
  const result = response.status === 204 ? {} : await response.json();
  if (!response.ok) {
    const error = new Error(result.error || "The booking request failed.");
    error.status = response.status;
    throw error;
  }
  return result;
}

/* ==================================================
   ELEMENTS
================================================== */

const loginWarning = document.getElementById("loginWarning");

const customerBookingArea = document.getElementById("customerBookingArea");

const bookingForm = document.getElementById("bookingForm");

const serviceName = document.getElementById("serviceName");

const serviceCategory = document.getElementById("serviceCategory");

const serviceAmount = document.getElementById("serviceAmount");

const customerName = document.getElementById("customerName");

const providerName = document.getElementById("providerName");

const bookingDate = document.getElementById("bookingDate");

const bookingTime = document.getElementById("bookingTime");

const contactNumber = document.getElementById("contactNumber");

const address = document.getElementById("address");

const bookingDescription = document.getElementById("bookingDescription");

const paymentMethod = document.getElementById("paymentMethod");

const upiPaymentDetails = document.getElementById("upiPaymentDetails");

const cardPaymentDetails = document.getElementById("cardPaymentDetails");

const netBankingDetails = document.getElementById("netBankingDetails");

const upiApp = document.getElementById("upiApp");

const upiId = document.getElementById("upiId");

const upiQrCode = document.getElementById("upiQrCode");

const cardHolderName = document.getElementById("cardHolderName");

const cardNumber = document.getElementById("cardNumber");

const cardExpiry = document.getElementById("cardExpiry");

const cardCvv = document.getElementById("cardCvv");

const netBankingBank = document.getElementById("netBankingBank");

const ifscCode = document.getElementById("ifscCode");

const walletPaymentDetails = document.getElementById("walletPaymentDetails");

const walletName = document.getElementById("walletName");

const walletNumber = document.getElementById("walletNumber");

const bookingsList = document.getElementById("bookingsList");

const emptyBookings = document.getElementById("emptyBookings");

const bookingCount = document.getElementById("bookingCount");

const bookingSummary = document.getElementById("bookingSummary");

const loginBtn = document.getElementById("loginBtn");

const receiptModal = document.getElementById("receiptModal");
const receiptContent = document.getElementById("receiptContent");
const printReceiptBtn = document.getElementById("printReceiptBtn");
const downloadPdfBtn = document.getElementById("downloadPdfBtn");
const emailReceiptBtn = document.getElementById("emailReceiptBtn");

let activeReceiptBooking = null;

function setPaymentFieldState(field, enabled) {
  field.required = enabled;
  field.disabled = !enabled;
}

function updatePaymentDetails() {
  const method = paymentMethod.value;
  const isUpi = method === "UPI";
  const isCard = method === "Debit Card" || method === "Credit Card";
  const isNetBanking = method === "Net Banking";
  const isWallet = method === "Mobile Wallet";

  upiPaymentDetails.classList.toggle("d-none", !isUpi);
  cardPaymentDetails.classList.toggle("d-none", !isCard);
  netBankingDetails.classList.toggle("d-none", !isNetBanking);
  walletPaymentDetails.classList.toggle("d-none", !isWallet);

  [upiApp, upiId].forEach((field) => setPaymentFieldState(field, isUpi));
  [cardHolderName, cardNumber, cardExpiry, cardCvv].forEach((field) =>
    setPaymentFieldState(field, isCard),
  );
  [netBankingBank, ifscCode].forEach((field) =>
    setPaymentFieldState(field, isNetBanking),
  );
  [walletName, walletNumber].forEach((field) =>
    setPaymentFieldState(field, isWallet),
  );
}

function updateUpiQrCode() {
  if (
    !upiQrCode ||
    paymentMethod.value !== "UPI" ||
    typeof QRCode === "undefined"
  ) {
    return;
  }

  const amount = serviceAmount.value.replace(/[^0-9.]/g, "");
  const upiUrl = `upi://pay?pa=fixora@upi&pn=Fixora&am=${amount}&cu=INR`;

  upiQrCode.innerHTML = "";
  new QRCode(upiQrCode, {
    text: upiUrl,
    width: 160,
    height: 160,
    colorDark: "#17212b",
    colorLight: "#ffffff",
  });
}

paymentMethod.addEventListener("change", updatePaymentDetails);
paymentMethod.addEventListener("change", updateUpiQrCode);
upiId.addEventListener("input", updateUpiQrCode);
updatePaymentDetails();
updateUpiQrCode();

/* ==================================================
   CHECK LOGIN
================================================== */

async function checkCustomerLogin() {
  try {
    const result = await bookingApi("/api/auth/me/");
    loggedInUser = result.user;
  } catch (error) {
    if (error.status !== 401) throw error;
    if (!window.location.pathname.endsWith("/bookings/")) throw error;
    loginWarning.classList.remove("d-none");
    customerBookingArea.classList.add("d-none");
    return false;
  }

  loginWarning.classList.add("d-none");
  customerBookingArea.classList.remove("d-none");
  fillCustomerData();
  return true;
}

/* ==================================================
   CUSTOMER DATA
================================================== */

function fillCustomerData() {
  customerName.value = loggedInUser.name || loggedInUser.email || "";

  if (loggedInUser.phone) {
    contactNumber.value = loggedInUser.phone;
  }

  if (loginBtn) {
    loginBtn.textContent = "Bookings";
    loginBtn.href = "/bookings/";
  }
}

/* ==================================================
   LOAD SELECTED SERVICE
================================================== */

function loadSelectedService() {
  const selectedService = JSON.parse(localStorage.getItem("selectedService"));

  if (!selectedService) {
    return;
  }

  serviceName.value = selectedService.name || selectedService.serviceName || "";

  serviceCategory.value =
    selectedService.categoryName ||
    selectedService.category ||
    selectedService.serviceCategory ||
    "";

  serviceAmount.value = selectedService.price
    ? `₹ ${Number(selectedService.price).toLocaleString("en-IN")}`
    : "Price will be confirmed";
}

/* ==================================================
   GET ALL BOOKINGS
================================================== */

function getBookings() {
  return bookingsCache;
}

/* ==================================================
   CREATE BOOKING
================================================== */

bookingForm.addEventListener("submit", async function (event) {
  event.preventDefault();

  if (!loggedInUser) {
    window.location.href = "/login/?next=/bookings/";
    return;
  }

  const selectedService = JSON.parse(localStorage.getItem("selectedService") || "null");
  if (!selectedService?.id || !serviceName.value) {
    alert("Please select a service first.");
    window.location.href = "/services/";
    return;
  }

  if (paymentMethod.value !== "Cash Payment") {
    alert("Online payment is not processed in this demo. The booking will remain unpaid.");
  }

  const submitButton = bookingForm.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  try {
    const result = await bookingApi("/api/bookings/", {
      method: "POST",
      body: JSON.stringify({
        serviceId: selectedService.id,
        date: bookingDate.value,
        time: bookingTime.value,
        contactNumber: contactNumber.value.trim(),
        address: address.value.trim(),
        description: bookingDescription.value.trim(),
        paymentMethod: paymentMethod.value,
      }),
    });
    bookingsCache.unshift(result.booking);
    alert(`Booking submitted successfully!\n\nBooking ID: ${result.booking.id}\nStatus: Pending`);
    bookingForm.reset();
    fillCustomerData();
    loadSelectedService();
    displayBookings();
  } catch (error) {
    alert(error.message);
  } finally {
    submitButton.disabled = false;
  }
});

/* ==================================================
   DISPLAY BOOKINGS
================================================== */

function formatCurrency(value) {
  const numericValue = Number(String(value).replace(/[^\d.]/g, "")) || 0;
  return `₹ ${numericValue.toLocaleString("en-IN")}`;
}

function createBookingSummary(myBookings) {
  const pending = myBookings.filter(
    (booking) => (booking.bookingStatus || "Pending") === "Pending",
  ).length;
  const accepted = myBookings.filter(
    (booking) => (booking.bookingStatus || "Pending") === "Accepted",
  ).length;
  const totalSpent = myBookings.reduce((sum, booking) => {
    const amount =
      Number(String(booking.amount || "0").replace(/[^\d.]/g, "")) || 0;
    return sum + amount;
  }, 0);
  const upcoming = myBookings.filter((booking) => booking.date).length;

  const summaryCards = [
    {
      label: "Total bookings",
      value: myBookings.length,
      note: "All submitted requests",
    },
    {
      label: "Pending",
      value: pending,
      note: "Awaiting approval",
    },
    {
      label: "Accepted",
      value: accepted,
      note: "Scheduled or active",
    },
    {
      label: "Spent",
      value: formatCurrency(totalSpent),
      note: `${upcoming} upcoming/active`,
    },
  ];

  return summaryCards
    .map(
      (card) => `
        <div class="booking-summary-card">
          <span class="summary-label">${escapeHTML(card.label)}</span>
          <span class="summary-value">${escapeHTML(card.value)}</span>
          <span class="summary-note">${escapeHTML(card.note)}</span>
        </div>
      `,
    )
    .join("");
}

function formatCurrency(value) {
  const numericValue = Number(String(value).replace(/[^0-9.]/g, "")) || 0;

  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(numericValue);
}

function openReceipt(bookingId) {
  const bookings = getBookings();
  const booking = bookings.find((item) => item.id === bookingId);

  if (!booking || !receiptContent) {
    return;
  }

  activeReceiptBooking = booking;

  const dateText = booking.date ? booking.date : "Not available";
  const timeText = booking.time ? booking.time : "Not available";
  const amountDisplay = booking.amount || "₹0";
  const receiptDate = new Date().toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

  receiptContent.innerHTML = `
    <div class="receipt-box">
      <div class="receipt-top">
        <div class="receipt-brand">
          <span class="logo-icon"><i class="bi bi-tools"></i></span>
          Fixora
        </div>
        <div class="receipt-meta">
          <div><strong>Receipt ID:</strong> ${escapeHTML(booking.id)}</div>
          <div><strong>Issued:</strong> ${escapeHTML(receiptDate)}</div>
        </div>
      </div>

      <div class="receipt-grid">
        <div class="receipt-row">
          <small>Customer</small>
          <strong>${escapeHTML(booking.customerName || "Customer")}</strong>
        </div>
        <div class="receipt-row">
          <small>Service</small>
          <strong>${escapeHTML(booking.serviceName || "Home Service")}</strong>
        </div>
        <div class="receipt-row">
          <small>Booking Date</small>
          <strong>${escapeHTML(dateText)}</strong>
        </div>
        <div class="receipt-row">
          <small>Booking Time</small>
          <strong>${escapeHTML(timeText)}</strong>
        </div>
        <div class="receipt-row">
          <small>Payment Method</small>
          <strong>${escapeHTML(booking.paymentMethod || "Not selected")}</strong>
        </div>
        <div class="receipt-row">
          <small>Payment Status</small>
          <strong>${escapeHTML(booking.paymentStatus || "Pending")}</strong>
        </div>
        <div class="receipt-row">
          <small>Provider</small>
          <strong>${escapeHTML(booking.providerName || "Provider will be assigned")}</strong>
        </div>
        <div class="receipt-row">
          <small>Address</small>
          <strong>${escapeHTML(booking.address || "Address not provided")}</strong>
        </div>
      </div>

      <div class="receipt-summary">
        <div class="receipt-total">
          <span>Total Amount</span>
          <span>${escapeHTML(amountDisplay)}</span>
        </div>
        <span class="receipt-note">Thank you for choosing Fixora for your home service needs.</span>
      </div>
    </div>
  `;

  if (receiptModal) {
    receiptModal.classList.remove("d-none");
    receiptModal.setAttribute("aria-hidden", "false");
  }
}

function closeReceipt() {
  if (receiptModal) {
    receiptModal.classList.add("d-none");
    receiptModal.setAttribute("aria-hidden", "true");
  }
}

function printReceipt() {
  if (receiptModal) {
    window.print();
  }
}

function ensureJsPdf() {
  return new Promise((resolve, reject) => {
    if (window.jspdf && window.jspdf.jsPDF) {
      resolve(window.jspdf.jsPDF);
      return;
    }

    const existingScript = document.querySelector('script[data-fixora-jspdf="true"]');
    if (existingScript) {
      existingScript.addEventListener("load", () => {
        if (window.jspdf && window.jspdf.jsPDF) {
          resolve(window.jspdf.jsPDF);
        } else {
          reject(new Error("jsPDF did not initialize."));
        }
      }, { once: true });

      existingScript.addEventListener("error", () => reject(new Error("jsPDF failed to load.")), { once: true });
      return;
    }

    const script = document.createElement("script");
    script.src = "https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js";
    script.async = true;
    script.dataset.fixoraJspdf = "true";

    script.onload = () => {
      if (window.jspdf && window.jspdf.jsPDF) {
        resolve(window.jspdf.jsPDF);
      } else {
        reject(new Error("jsPDF did not initialize."));
      }
    };

    script.onerror = () => reject(new Error("jsPDF could not be loaded."));
    document.head.appendChild(script);
  });
}

async function downloadReceiptPdf() {
  if (!activeReceiptBooking) {
    window.alert("No receipt is available to download.");
    return;
  }

  try {
    const JsPDF = await ensureJsPdf();
    const doc = new JsPDF({ unit: "pt", format: "a4" });
    const pageWidth = doc.internal.pageSize.getWidth();
    const pageHeight = doc.internal.pageSize.getHeight();
    const booking = activeReceiptBooking;
    const totalAmount = formatCurrency(booking.amount || 0);
    const customerName = booking.customerName || "Customer";
    const serviceNameValue = booking.serviceName || "Home Service";
    const providerNameValue = booking.providerName || "Provider will be assigned";
    const dateValue = booking.date || "Not available";
    const emailAddress =
      booking.customerEmail || loggedInUser?.email || "support@fixora.com";

    doc.setFillColor(15, 23, 42);
    doc.rect(0, 0, pageWidth, 100, "F");

    doc.setTextColor(255, 255, 255);
    doc.setFontSize(24);
    doc.setFont("helvetica", "bold");
    doc.text("Fixora Invoice", 40, 58);

    doc.setFontSize(11);
    doc.setFont("helvetica", "normal");
    doc.text("Receipt ID: " + (booking.id || "N/A"), pageWidth - 170, 58);

    doc.setTextColor(30, 41, 59);
    doc.setFontSize(12);
    doc.text("Customer", 40, 140);
    doc.setFont("helvetica", "bold");
    doc.text(customerName, 160, 140);

    doc.setFont("helvetica", "normal");
    doc.text("Service", 40, 170);
    doc.setFont("helvetica", "bold");
    doc.text(serviceNameValue, 160, 170, { maxWidth: 200 });

    doc.setFont("helvetica", "normal");
    doc.text("Provider", 40, 200);
    doc.setFont("helvetica", "bold");
    doc.text(providerNameValue, 160, 200, { maxWidth: 200 });

    doc.setFont("helvetica", "normal");
    doc.text("Date", 40, 230);
    doc.setFont("helvetica", "bold");
    doc.text(dateValue, 160, 230);

    doc.setFont("helvetica", "normal");
    doc.text("Email", 40, 260);
    doc.setFont("helvetica", "bold");
    doc.text(emailAddress, 160, 260, { maxWidth: 260 });

    doc.setDrawColor(215, 224, 236);
    doc.line(40, 290, pageWidth - 40, 290);

    doc.setFontSize(14);
    doc.setTextColor(30, 41, 59);
    doc.text("Payment Summary", 40, 328);

    doc.setFillColor(246, 249, 255);
    doc.roundedRect(40, 340, pageWidth - 80, 90, 8, 8, "F");

    doc.setFontSize(11);
    doc.setTextColor(88, 102, 120);
    doc.text("Payment Method", 60, 376);
    doc.text("Status", 60, 404);
    doc.text("Amount", 60, 432);

    doc.setTextColor(30, 41, 59);
    doc.setFont("helvetica", "bold");
    doc.text(booking.paymentMethod || "Not selected", 200, 376);
    doc.text(booking.paymentStatus || "Pending", 200, 404);
    doc.text(totalAmount, 200, 432);

    doc.setDrawColor(215, 224, 236);
    doc.line(40, 465, pageWidth - 40, 465);

    doc.setFontSize(18);
    doc.setTextColor(13, 30, 55);
    doc.text("TOTAL", 40, 510);
    doc.text(totalAmount, pageWidth - 120, 510, { align: "right" });

    doc.setFontSize(10);
    doc.setTextColor(87, 102, 126);
    doc.text("Thank you for choosing Fixora.", 40, pageHeight - 60);
    doc.text(
      "Generated on " + new Date().toLocaleDateString("en-IN"),
      pageWidth - 140,
      pageHeight - 60,
      { align: "right" },
    );

    doc.save("fixora-receipt-" + (booking.id || "invoice") + ".pdf");
  } catch (error) {
    console.error("PDF receipt failed:", error);
    window.alert("PDF library could not load. Please try again or use Print Receipt.");
  }
}

function sendReceiptEmail() {
  if (!activeReceiptBooking) {
    window.alert("No receipt is open to email.");
    return;
  }

  const customerEmail =
    activeReceiptBooking.customerEmail || loggedInUser?.email;

  if (!customerEmail) {
    window.alert("Customer email is not available for this booking.");
    return;
  }

  const service = activeReceiptBooking.serviceName || "home service";
  const amount = activeReceiptBooking.amount || "Price will be confirmed";
  const subject = encodeURIComponent("Your Fixora receipt for " + service);
  const body = encodeURIComponent(
    "Hello,\n\nThank you for booking with Fixora.\n\nService: " +
      service +
      "\nBooking ID: " +
      (activeReceiptBooking.id || "N/A") +
      "\nAmount: " +
      amount +
      "\n\nYou can view or print your invoice from the Fixora booking portal.",
  );

  window.location.href =
    "mailto:" + customerEmail + "?subject=" + subject + "&body=" + body;
}

function displayBookings() {
  if (!loggedInUser) {
    return;
  }

  const allBookings = getBookings();

  const customerEmail = loggedInUser.email || "";

  const customerNameValue =
    loggedInUser.name || loggedInUser.fullName || loggedInUser.username || "";

  /* ONLY CURRENT CUSTOMER BOOKINGS */

  const myBookings = allBookings.filter(function (booking) {
    return (
      booking.customerEmail === customerEmail ||
      (!booking.customerEmail && booking.customerName === customerNameValue)
    );
  });

  bookingsList.innerHTML = "";

  bookingCount.textContent =
    myBookings.length + (myBookings.length === 1 ? " Booking" : " Bookings");

  if (bookingSummary) {
    bookingSummary.innerHTML = createBookingSummary(myBookings);
  }

  /* EMPTY */

  if (myBookings.length === 0) {
    emptyBookings.style.display = "block";

    return;
  }

  emptyBookings.style.display = "none";

  /* SHOW NEWEST FIRST */

  myBookings
    .slice()
    .sort((first, second) => new Date(second.createdAt) - new Date(first.createdAt))
    .forEach(function (booking) {
      bookingsList.innerHTML += createBookingCard(booking);
    });
}

/* ==================================================
   CREATE BOOKING CARD
================================================== */

function createBookingCard(booking) {
  const bookingStatus = booking.bookingStatus || "Pending";
  const statusClass =
    "status-" + bookingStatus.toLowerCase().replace(/\s+/g, "-");

  let cancelButton = "";

  /* CANCEL ONLY PENDING */

  if (bookingStatus === "Pending") {
    cancelButton = `

      <button
        type="button"
        class="btn btn-outline-danger btn-sm"
        onclick="cancelBooking(${booking.bookingPk})"
      >

        <i class="bi bi-x-circle"></i>

        Cancel Booking

      </button>

    `;
  }

  const deleteButton = `

    <button
      type="button"
      class="btn btn-outline-danger btn-sm"
      onclick="deleteBooking(${booking.bookingPk})"
    >

      <i class="bi bi-trash"></i>

      Delete Booking

    </button>

  `;

  const statusText =
    bookingStatus === "Pending"
      ? "Awaiting approval"
      : bookingStatus === "Accepted"
        ? "Scheduled"
        : bookingStatus === "Completed"
          ? "Completed"
          : bookingStatus === "Cancelled"
            ? "Cancelled"
            : "Updated";

  const receiptButton = `
    <button
      type="button"
      class="btn btn-outline-primary btn-sm"
      onclick="openReceipt('${booking.id}')"
    >
      <i class="bi bi-receipt"></i>
      Receipt
    </button>
  `;

  return `

    <div class="booking-card">

      <div class="booking-card-header">

        <div>

          <h4>
            ${escapeHTML(booking.serviceName)}
          </h4>

          <div class="booking-category">
            ${escapeHTML(booking.category || "Home Service")}
          </div>

        </div>

        <div class="d-flex align-items-center gap-2">
          <span class="booking-status ${statusClass}">
            ${escapeHTML(bookingStatus)}
          </span>
        </div>

      </div>

      <div class="mb-3 small text-muted fw-semibold">
        <i class="bi bi-clock-history me-1"></i>
        ${escapeHTML(statusText)} • ${escapeHTML(booking.date || "Date pending")} at ${escapeHTML(booking.time || "Time pending")}
      </div>



      <!-- DETAILS -->

      <div class="booking-details">


        <div class="booking-detail">

          <small>
            Booking ID
          </small>

          <strong>
            ${escapeHTML(booking.id)}
          </strong>

        </div>


        <div class="booking-detail">

          <small>
            Provider
          </small>

          <strong>
            ${escapeHTML(booking.providerName)}
          </strong>

        </div>

        <div class="booking-detail">

          <small>
            Provider Mobile
          </small>

          <strong>
            ${escapeHTML(booking.providerPhone || "Not available")}
          </strong>

        </div>

        <div class="booking-detail">

          <small>
            Provider Rating
          </small>

          <strong>
            <i class="bi bi-star-fill text-warning"></i>
            ${escapeHTML(booking.providerRating || "Not rated")}
          </strong>

        </div>

        <div class="booking-detail">

          <small>
            Amount
          </small>

          <strong>
            ${escapeHTML(booking.amount || "Price will be confirmed")}
          </strong>

        </div>


        <div class="booking-detail">

          <small>
            Customer Name
          </small>

          <strong>
            ${escapeHTML(booking.customerName)}
          </strong>

        </div>


        <div class="booking-detail">

          <small>
            Booking Date
          </small>

          <strong>
            ${escapeHTML(booking.date)}
          </strong>

        </div>


        <div class="booking-detail">

          <small>
            Booking Time
          </small>

          <strong>
            ${escapeHTML(booking.time)}
          </strong>

        </div>


        <div class="booking-detail">

          <small>
            Contact Number
          </small>

          <strong>
            ${escapeHTML(booking.contactNumber)}
          </strong>

        </div>


        <div class="booking-detail">

          <small>
            Address
          </small>

          <strong>
            ${escapeHTML(booking.address)}
          </strong>

        </div>

        <div class="booking-detail">

          <small>
            Requirement Description
          </small>

          <strong>
            ${escapeHTML(booking.description || "Not provided")}
          </strong>

        </div>


      </div>



      <!-- FOOTER -->

      <div class="booking-card-footer">


        <div class="payment-status">

          <i class="bi bi-credit-card"></i>

          Payment Status:

          <strong>
            ${escapeHTML(booking.paymentStatus)}
          </strong>

          <span class="ms-2">
            (${escapeHTML(booking.paymentMethod || "Not selected")})
          </span>

        </div>


        <div>

          <div class="booking-actions">
            ${receiptButton}
            ${cancelButton}
            ${deleteButton}
          </div>

        </div>


      </div>


    </div>

  `;
}

/* ==================================================
   CANCEL BOOKING
================================================== */

async function cancelBooking(bookingId) {
  const confirmCancel = confirm(
    "Are you sure you want to cancel this booking?",
  );

  if (!confirmCancel) {
    return;
  }

  try {
    const result = await bookingApi(`/api/bookings/${bookingId}/cancel/`, {
      method: "POST",
    });
    bookingsCache = bookingsCache.map((booking) =>
      booking.bookingPk === bookingId ? result.booking : booking,
    );
    displayBookings();
    alert("Booking cancelled successfully.");
  } catch (error) {
    alert(error.message);
  }
}

/* ==================================================
   DELETE BOOKING
================================================== */

async function deleteBooking(bookingId) {
  const confirmDelete = confirm(
    "Are you sure you want to permanently delete this booking?",
  );

  if (!confirmDelete) {
    return;
  }

  try {
    await bookingApi(`/api/bookings/${bookingId}/`, { method: "DELETE" });
    bookingsCache = bookingsCache.filter((booking) => booking.bookingPk !== bookingId);
    displayBookings();
  } catch (error) {
    alert(error.message);
  }
}

/* ==================================================
   ESCAPE HTML
================================================== */

function escapeHTML(value) {
  if (value === undefined || value === null) {
    return "";
  }

  return String(value)
    .replace(/&/g, "&amp;")

    .replace(/</g, "&lt;")

    .replace(/>/g, "&gt;")

    .replace(/"/g, "&quot;")

    .replace(/'/g, "&#039;");
}

/* ==================================================
   MINIMUM BOOKING DATE
================================================== */

function setMinimumDate() {
  const today = new Date();
  const month = String(today.getMonth() + 1).padStart(2, "0");
  const day = String(today.getDate()).padStart(2, "0");
  bookingDate.min = `${today.getFullYear()}-${month}-${day}`;
}

/* ==================================================
   INITIALIZE
================================================== */

document.addEventListener("click", (event) => {
  const closeTarget = event.target.closest("[data-close-receipt]");
  if (closeTarget) {
    closeReceipt();
  }
});

if (printReceiptBtn) {
  printReceiptBtn.addEventListener("click", printReceipt);
}

if (downloadPdfBtn) {
  downloadPdfBtn.addEventListener("click", downloadReceiptPdf);
}

if (emailReceiptBtn) {
  emailReceiptBtn.addEventListener("click", sendReceiptEmail);
}

loadSelectedService();

setMinimumDate();

async function initializeBookingsPage() {
  try {
    if (!(await checkCustomerLogin())) return;
    const result = await bookingApi("/api/bookings/");
    bookingsCache = result.bookings;
    displayBookings();
  } catch (error) {
    alert(error.message);
  }
}

initializeBookingsPage();
