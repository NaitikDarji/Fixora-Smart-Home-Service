/* =========================================================
   FIXORA SERVICES DATA
========================================================= */

let services = [];

/* =========================================================
   DOM ELEMENTS
========================================================= */

const servicesContainer = document.getElementById("servicesContainer");

const serviceInput = document.getElementById("serviceInput");

const locationInput = document.getElementById("locationInput");

const categoryInput = document.getElementById("categoryInput");

const sortSelect = document.getElementById("sortSelect");

const serviceFilterForm = document.getElementById("serviceFilterForm");

const resultText = document.getElementById("resultText");

const noResults = document.getElementById("noResults");

const providerResultsSection = document.getElementById("providerResultsSection");

const providerResults = document.getElementById("providerResults");

const providerResultText = document.getElementById("providerResultText");

let providerSearchController = null;
let providerSearchTimer = null;

/* =========================================================
   DISPLAY SERVICES
========================================================= */

function displayServices(serviceList) {
  servicesContainer.innerHTML = "";

  /* -----------------------------------------
     NO SERVICES FOUND
  ----------------------------------------- */

  if (serviceList.length === 0) {
    noResults.style.display = "block";
    resultText.textContent = "No services found";

    return;
  }

  /* -----------------------------------------
     SERVICES FOUND
  ----------------------------------------- */

  noResults.style.display = "none";

  resultText.textContent = `Showing ${serviceList.length} service${
    serviceList.length > 1 ? "s" : ""
  }`;

  /* -----------------------------------------
     CREATE SERVICE CARDS
  ----------------------------------------- */

  serviceList.forEach((service, index) => {
    const card = document.createElement("div");

    card.className = "col-lg-4 col-md-6";
    card.style.setProperty("--service-card-index", Math.min(index, 5));

    card.innerHTML = `

      <div class="service-card">

        <!-- SERVICE IMAGE -->

        <div class="service-image-wrapper">

          <img
            src="${service.image}"
            alt="${service.name}"
            class="service-image"
            onerror="this.src='images/services/default-service.jpg'"
          >

          <span class="service-category">
            ${service.categoryName}
          </span>

        </div>


        <!-- SERVICE CONTENT -->

        <div class="service-content">

          <h3>
            ${service.name}
          </h3>


          <p class="service-description">
            ${service.description}
          </p>


          <!-- RATING -->

          <div class="service-rating">

            <i class="bi bi-star-fill"></i>
            <i class="bi bi-star-fill"></i>
            <i class="bi bi-star-fill"></i>
            <i class="bi bi-star-fill"></i>
            <i class="bi bi-star-half"></i>

            <span class="rating-number">
              ${service.rating}
            </span>

          </div>


          <!-- PRICE + BOOK BUTTON -->

          <div class="service-bottom">

            <div class="service-price">

              ₹${service.price}

              <small>
                Starting price
              </small>

            </div>


            <button
              class="book-btn"
              onclick="bookService(${service.id})"
            >
              Book Now
            </button>

          </div>

        </div>

      </div>

    `;

    servicesContainer.appendChild(card);
  });
}

function addProviderText(parent, tagName, className, value) {
  const element = document.createElement(tagName);
  if (className) element.className = className;
  element.textContent = value;
  parent.appendChild(element);
}

function displayProviders(providers) {
  providerResults.replaceChildren();

  if (providers.length === 0) {
    providerResultText.textContent = "No approved providers match this location and service yet.";
    return;
  }

  providerResultText.textContent = `${providers.length} approved provider${
    providers.length === 1 ? "" : "s"
  } found`;

  providers.forEach((provider, index) => {
    const column = document.createElement("div");
    column.className = "col-lg-4 col-md-6";
    column.style.setProperty("--service-card-index", Math.min(index, 5));
    const card = document.createElement("article");
    card.className = "provider-card";
    addProviderText(card, "h3", "", provider.name);
    addProviderText(
      card,
      "p",
      "provider-service",
      `${provider.service} · ${provider.city}`,
    );
    const rating = document.createElement("p");
    rating.className = "provider-rating";
    const icon = document.createElement("i");
    icon.className = "bi bi-star-fill";
    icon.setAttribute("aria-hidden", "true");
    rating.append(icon, document.createTextNode(
      provider.rating === null
        ? " New provider"
        : ` ${provider.rating} / 5`,
    ));
    card.appendChild(rating);
    if (provider.experience) {
      addProviderText(card, "p", "provider-about", provider.experience);
    }
    if (provider.about) {
      addProviderText(card, "p", "provider-about", provider.about);
    }
    column.appendChild(card);
    providerResults.appendChild(column);
  });
}

function searchProviders() {
  const city = locationInput.value.trim();
  clearTimeout(providerSearchTimer);
  if (providerSearchController) {
    providerSearchController.abort();
    providerSearchController = null;
  }

  providerResults.replaceChildren();
  if (!city) {
    providerResultsSection.hidden = true;
    return;
  }

  providerResultsSection.hidden = false;
  providerResultText.textContent = "Searching approved providers...";
  providerSearchTimer = setTimeout(async () => {
    const controller = new AbortController();
    providerSearchController = controller;
    const params = new URLSearchParams({ city });
    const serviceQuery = serviceInput.value.trim().toLocaleLowerCase();
    const selectedService = services.find((service) =>
      categoryInput.value !== "all"
        ? service.category === categoryInput.value
        : [
            String(service.id),
            service.name,
            service.categoryName,
            service.category,
          ].some((name) => name.toLocaleLowerCase() === serviceQuery),
    );
    if (selectedService) {
      params.set("service", selectedService.categoryName);
    }

    try {
      const response = await fetch(`/api/providers/?${params}`, {
        credentials: "same-origin",
        signal: controller.signal,
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.error || "Unable to search providers.");
      }
      if (providerSearchController !== controller) return;
      displayProviders(result.providers);
    } catch (error) {
      if (error.name === "AbortError") return;
      providerResultText.textContent = error.message;
      providerResults.replaceChildren();
    } finally {
      if (providerSearchController === controller) {
        providerSearchController = null;
      }
    }
  }, 250);
}

/* =========================================================
   FILTER SERVICES
========================================================= */

function filterServices() {
  const searchValue = serviceInput.value.trim().toLowerCase();

  const selectedCategory = categoryInput.value;

  let filteredServices = services.filter((service) => {
    /* -----------------------------------------
       SEARCH FILTER
    ----------------------------------------- */

    const matchesSearch =
      service.name.toLowerCase().includes(searchValue) ||
      service.description.toLowerCase().includes(searchValue) ||
      service.categoryName.toLowerCase().includes(searchValue);

    /* -----------------------------------------
       CATEGORY FILTER
    ----------------------------------------- */

    const matchesCategory =
      selectedCategory === "all" || service.category === selectedCategory;

    return matchesSearch && matchesCategory;
  });

  /* -----------------------------------------
     APPLY SORT
  ----------------------------------------- */

  filteredServices = sortServices(filteredServices);

  /* -----------------------------------------
     DISPLAY RESULT
  ----------------------------------------- */

  displayServices(filteredServices);
  searchProviders();
}

/* =========================================================
   SORT SERVICES
========================================================= */

function sortServices(serviceList) {
  const sortValue = sortSelect.value;

  const sorted = [...serviceList];

  /* -----------------------------------------
     LOWEST PRICE
  ----------------------------------------- */

  if (sortValue === "priceLow") {
    sorted.sort((a, b) => a.price - b.price);
  } else if (sortValue === "priceHigh") {

  /* -----------------------------------------
     HIGHEST PRICE
  ----------------------------------------- */
    sorted.sort((a, b) => b.price - a.price);
  } else if (sortValue === "rating") {

  /* -----------------------------------------
     HIGHEST RATING
  ----------------------------------------- */
    sorted.sort((a, b) => b.rating - a.rating);
  }

  return sorted;
}

/* =========================================================
   BOOK SERVICE
========================================================= */

function bookService(serviceId) {
  /* -----------------------------------------
     FIND SELECTED SERVICE
  ----------------------------------------- */

  const selectedService = services.find((service) => service.id === serviceId);

  if (!selectedService) {
    return;
  }

  /* -----------------------------------------
     SAVE SELECTED SERVICE
  ----------------------------------------- */

  localStorage.setItem("selectedService", JSON.stringify(selectedService));

  fetch("/api/auth/me/", { credentials: "same-origin" })
    .then((response) => {
      if (response.ok) {
        window.location.href = "/bookings/";
        return;
      }
      if (response.status === 401) {
        localStorage.setItem("redirectAfterLogin", "/bookings/");
        window.location.href = "/login/";
        return;
      }
      throw new Error("Unable to check your sign-in status. Please try again.");
    })
    .catch(() => {
      alert("Unable to check your sign-in status. Please try again.");
    });
}

/* =========================================================
   CLEAR FILTERS
========================================================= */

function clearFilters() {
  serviceInput.value = "";

  locationInput.value = "";

  categoryInput.value = "all";

  sortSelect.value = "default";

  displayServices(services);
  searchProviders();
}

/* =========================================================
   EVENT LISTENERS
========================================================= */

/* -----------------------------------------
   SEARCH FORM
----------------------------------------- */

serviceFilterForm.addEventListener("submit", function (event) {
  event.preventDefault();

  filterServices();
});

/* -----------------------------------------
   SERVICE SEARCH
----------------------------------------- */

serviceInput.addEventListener("input", filterServices);

/* -----------------------------------------
   LOCATION SEARCH
----------------------------------------- */

locationInput.addEventListener("input", filterServices);

/* -----------------------------------------
   CATEGORY FILTER
----------------------------------------- */

categoryInput.addEventListener("change", filterServices);

/* -----------------------------------------
   SORT
----------------------------------------- */

sortSelect.addEventListener("change", filterServices);

/* =========================================================
   INITIAL LOAD
========================================================= */

const searchParams = new URLSearchParams(window.location.search);
serviceInput.value = searchParams.get("service") || "";
locationInput.value = searchParams.get("location") || "";

fetch("/api/services/")
  .then(async (response) => {
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Unable to load services.");
    services = result.services;
    filterServices();
  })
  .catch((error) => {
    servicesContainer.innerHTML = `<div class="alert alert-danger" role="alert">${error.message}</div>`;
  });
