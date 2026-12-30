function updateNavbarUser(result) {
  const authActions = document.getElementById("navAuthActions");
  const accountLinks = document.querySelector("[data-site-account-links]");

  if (!authActions) {
    return;
  }

  const user = result?.user;
  if (!user) {
    authActions.innerHTML = `
      <a href="/login/" class="btn btn-outline-primary">Customer Login</a>
      <a href="/register/" class="btn btn-primary">Create Account</a>
    `;
    if (accountLinks) {
      accountLinks.innerHTML = `
        <h5>Customer Account</h5>
        <a href="/login/">Customer Login</a>
        <a href="/register/">Customer Register</a>
        <h5 class="footer-subheading">Service Providers</h5>
        <a href="/provider-login/?provider=1">Provider Login</a>
        <a href="/provider-register/?provider=1">Provider Register</a>
      `;
    }
    return;
  }

  const name = user.name || user.fullName || user.username || user.email || "User";
  const isProvider = result.accountType === "provider";
  const dashboardUrl = isProvider ? "/provider/dashboard/" : "/customer/dashboard/";
  const portalLabel = isProvider ? "Provider dashboard" : "Customer dashboard";

  if (!isProvider) {
    document.querySelectorAll("[data-customer-home-link]").forEach((link) => {
      link.href = "/customer/home/";
    });
    document.querySelectorAll("[data-customer-services-link]").forEach((link) => {
      link.href = "/customer/services/";
    });
    document.querySelectorAll("[data-customer-bookings-link]").forEach((link) => {
      link.href = "/customer/my-bookings/";
    });
  }

  if (accountLinks) {
    accountLinks.innerHTML = isProvider
      ? `
        <h5>Provider Account</h5>
        <a href="/provider/dashboard/">Provider Dashboard</a>
        <a href="/provider/service-requests/">Service Requests</a>
        <a href="/provider/profile/">Provider Profile</a>
        <h5 class="footer-subheading">For Customers</h5>
        <a href="/services/">Browse Services</a>
      `
      : `
        <h5>Customer Account</h5>
        <a href="/customer/dashboard/">Customer Dashboard</a>
        <a href="/customer/my-bookings/">My Bookings</a>
        <a href="/customer/profile/">My Profile</a>
        <a href="/services/">Book a Service</a>
      `;
  }

  authActions.innerHTML = `
    <a href="${dashboardUrl}" class="nav-user-name btn btn-outline-primary" title="${portalLabel}: ${escapeNavbarText(name)}">
      <i class="bi bi-person-circle"></i>
      <span>Hi, ${escapeNavbarText(name)}</span>
    </a>
    <button type="button" class="btn btn-outline-primary" id="navbarLogoutButton">
      <i class="bi bi-box-arrow-right"></i> Logout
    </button>
  `;

  document.getElementById("navbarLogoutButton").addEventListener("click", async () => {
    const logoutButton = document.getElementById("navbarLogoutButton");
    logoutButton.disabled = true;
    const csrfToken = document.cookie
      .split("; ")
      .find((cookie) => cookie.startsWith("csrftoken="))
      ?.split("=")
      .slice(1)
      .join("=");
    try {
      const response = await fetch("/api/auth/logout/", {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrfToken },
      });
      if (!response.ok) throw new Error("Unable to log out.");
      window.location.href = isProvider ? "/provider-login/?provider=1" : "/login/";
    } catch (error) {
      alert("Unable to log out. Please try again.");
      logoutButton.disabled = false;
    }
  });
}

function escapeNavbarText(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

fetch("/api/auth/me/", { credentials: "same-origin" })
  .then((response) => {
    if (response.status === 401) return null;
    if (!response.ok) throw new Error("Unable to load account details.");
    return response.json();
  })
  .then((result) => updateNavbarUser(result))
  .catch(() => {
    const authActions = document.getElementById("navAuthActions");
    if (authActions) {
      authActions.innerHTML = `
        <a href="/login/" class="btn btn-outline-primary">Customer Login</a>
        <a href="/register/" class="btn btn-primary">Create Account</a>
        <span class="navbar-auth-error" role="status">Account status unavailable</span>
      `;
    }
  });
